#!/usr/bin/env python3
"""Instrumented full-pipeline run.

Orders the DVC stages of `forest_lidar_pipeline/dvc.yaml` topologically and
runs each one (except frozen stages) under `/usr/bin/time`, recording wall
time and peak memory.

Outputs (in forest_lidar_pipeline/data/06_reporting/):
  instrumented_run.csv  one row per stage: stage, seconds, maxrss_mb, exit, note
  instrumented_run.log  full log of the run

Usage:
  cd forest_lidar_pipeline && python3 ../instrumentar_run.py

Environment knobs:
  INSTRUMENT_STAGES       comma-separated whitelist (run only these stages)
  INSTRUMENT_SKIP         comma-separated stages to skip
  INSTRUMENT_OMIT         comma-separated stages to record WITHOUT running
                          (row gets fake exit, empty timings, note 'omitida')
  INSTRUMENT_START_STAGE  skip every stage before this one (resume support)
  INSTRUMENT_TIMEOUT_S    per-stage timeout in seconds (default 12h)

Stages already present in instrumented_run.csv are skipped, so an interrupted
run can be resumed by just re-invoking the script.
"""

from __future__ import annotations

import csv
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    import yaml
except ImportError:
    os.execvp("uv", ["uv", "run", "python", os.path.abspath(__file__)] + sys.argv[1:])

REPO = Path(__file__).resolve().parent
PIPE = REPO / "forest_lidar_pipeline"
OUT = PIPE / "data" / "06_reporting"
VENV_BIN = PIPE / ".venv" / "bin"

CSV_PATH = OUT / "instrumented_run.csv"
LOG_PATH = OUT / "instrumented_run.log"

STAGE_TIMEOUT_S = int(os.environ.get("INSTRUMENT_TIMEOUT_S", str(12 * 3600)))
STAGES_ONLY = [s for s in os.environ.get("INSTRUMENT_STAGES", "").split(",") if s]
STAGES_SKIP = [s for s in os.environ.get("INSTRUMENT_SKIP", "").split(",") if s]
STAGES_OMIT = [s for s in os.environ.get("INSTRUMENT_OMIT", "").split(",") if s]
START_STAGE = os.environ.get("INSTRUMENT_START_STAGE")

TIME_RE = re.compile(r"^\s*([\d.]+) real")
RSS_RE = re.compile(r"^\s*(\d+)\s+maximum resident set size")


def env_with_venv() -> dict[str, str]:
    return dict(os.environ, PATH=str(VENV_BIN) + os.pathsep + os.environ.get("PATH", ""))


def venv_python() -> str:
    out = subprocess.check_output(
        ["uv", "run", "python", "-c", "import sys; print(sys.executable)"],
        cwd=str(PIPE),
        env=env_with_venv(),
    )
    return out.decode().strip()


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")


def load_stages() -> dict:
    with open(PIPE / "dvc.yaml") as f:
        return yaml.safe_load(f)["stages"]


def _names(items) -> list[str]:
    names = []
    for item in items or []:
        if isinstance(item, str):
            names.append(item)
        else:
            names.append(next(iter(item)))
    return names


def out_names(stage: dict) -> list[str]:
    return _names(stage.get("outs"))


def dep_names(stage: dict) -> list[str]:
    return _names(stage.get("deps"))


def _is_inside(path: str, parent: str) -> bool:
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def topo_order(stages: dict) -> list[str]:
    parents: dict[str, set] = {s: set() for s in stages}
    for s in stages:
        for o in out_names(stages[s]):
            for t in stages:
                if t != s:
                    for d in dep_names(stages[t]):
                        if d == o or _is_inside(d, o):
                            parents[t].add(s)
    indeg = {s: len(parents[s]) for s in stages}
    ready = sorted(s for s, d in indeg.items() if d == 0)
    order = []
    while ready:
        s = ready.pop(0)
        order.append(s)
        for child in stages:
            if s in parents[child]:
                indeg[child] -= 1
                if indeg[child] == 0:
                    ready.append(child)
                    ready.sort()
    if len(order) != len(stages):
        order += sorted(set(stages) - set(order))
    return order


def resolved_cmd(stage: str) -> str | None:
    sp = subprocess.run(
        ["uv", "run", "dvc", "repro", "--dry", "-f", "-s", "--no-run-cache", stage],
        capture_output=True,
        text=True,
        cwd=str(PIPE),
        env=env_with_venv(),
    )
    for stream in (sp.stdout, sp.stderr):
        for line in stream.splitlines():
            if line.startswith("> "):
                return line[2:].strip()
    return None


def parse_time_summary(raw: str) -> tuple[float | None, int | None]:
    secs, rss = None, None
    for line in raw.splitlines():
        m = TIME_RE.match(line)
        if m:
            secs = float(m.group(1))
        m = RSS_RE.match(line)
        if m:
            rss = int(m.group(1))
    return secs, rss


def run_stage(stage: str, cmd: str) -> tuple[float, int | None, int | None, str]:
    beat = cmd
    vp = VENV_PY
    for prefix in ("uv run python ", "uv run python3 "):
        if beat.startswith(prefix):
            beat = beat[len(prefix):]
            break
    full = ["/usr/bin/time", "-l", vp] + shlex.split(beat)
    log(f"> /usr/bin/time -l {vp} {beat}")
    t0 = time.monotonic()
    with tempfile.NamedTemporaryFile("w+b", suffix=".out", delete=False) as tf:
        tmp = Path(tf.name)
        try:
            r = subprocess.run(
                full, cwd=str(PIPE), env=env_with_venv(),
                stdout=tf, stderr=subprocess.STDOUT, timeout=STAGE_TIMEOUT_S,
            )
            exit_code, note = r.returncode, ""
        except subprocess.TimeoutExpired:
            exit_code, note = 124, "timeout"
        tf.flush()
        raw = tmp.read_text(errors="replace")
    tmp.unlink(missing_ok=True)
    wall = time.monotonic() - t0
    with open(LOG_PATH, "a") as f:
        f.write(raw if raw.endswith("\n") else raw + "\n")
    secs, rss = parse_time_summary(raw)
    if secs is None:
        secs = round(wall, 2)
    log(f"------ {stage}: exit={exit_code} real={secs}s maxrss={rss // 1048576 if rss else None}MB {note}")
    return wall, secs, (rss // 1048576 if rss else None), (note if note else ("ok" if exit_code == 0 else "failed"))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    stages = load_stages()
    order = topo_order(stages)
    global VENV_PY
    VENV_PY = venv_python()
    log(f"Pipeline: {len(stages)} stages in dvc.yaml")
    log(f"Topological order: {', '.join(order)}")
    log(f"venv python: {VENV_PY}")
    if STAGES_ONLY:
        order = [s for s in order if s in STAGES_ONLY]
    if START_STAGE and START_STAGE in order:
        order = order[order.index(START_STAGE):]
    done = set()
    if CSV_PATH.exists():
        with open(CSV_PATH) as f:
            for row in csv.DictReader(f):
                done.add(row["stage"])
    fresh_csv = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    for s in order:
        if s in done or s in STAGES_SKIP:
            log(f"-- {s} skipped (already run or in INSTRUMENT_SKIP)")
            continue
        if s in STAGES_OMIT:
            log(f"-- {s}: OMITIDA (no ejecutada para evitar corrida completa)")
            secs, rss, note = None, None, "omitida (no corrida)"
            exit_code = ""
        else:
            log(f"===== STAGE {s} =====")
            cmd = resolved_cmd(s)
            if cmd is None:
                log(f"-- {s}: frozen (no ejecutada)")
                secs, rss, note = None, None, "frozen (no ejecutada)"
                exit_code = 0
            else:
                _, secs, rss, note = run_stage(s, cmd)
                exit_code = 124 if note == "timeout" else (0 if note == "ok" else 1)
        with open(CSV_PATH, "a", newline="") as f:
            new = fresh_csv and f.tell() == 0
            w = csv.writer(f)
            if new:
                w.writerow(["stage", "seconds", "maxrss_mb", "exit", "note"])
            w.writerow([
                s,
                f"{secs:.2f}" if secs is not None else "",
                rss if rss is not None else "",
                exit_code,
                note,
            ])
    log("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())