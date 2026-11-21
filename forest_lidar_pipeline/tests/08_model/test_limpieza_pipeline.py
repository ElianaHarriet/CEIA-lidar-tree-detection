"""Tests de las reglas que mantienen el pipeline limpio y consistente.

La guia de este modulo:

* la configuracion de cada modelo vive en UNA tabla (params.yaml,
  train.baselines) y la usan todas las etapas que entrenan ese modelo;
* ninguna etapa del pipeline deja artefactos que dependen del reloj o del
  orden de iteracion, porque eso hace que el hash cambie en cada corrida y
  el repo nunca quede al dia;
* ninguna etapa queda congelada con artefactos que solo existen en el
  almacenamiento de alguien, porque eso impide que otra persona pueda
  correr el pipeline desde cero.

Cada test falla con un mensaje que dice que se rompio y por que importa.
"""
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
STEPS = ROOT / "steps"
sys.path.insert(0, str(STEPS / "08_model"))

from model_config import config_de_modelo, leer_params, leer_train  # noqa: E402


@pytest.fixture(scope="module")
def params():
    return leer_params(ROOT / "params.yaml")


@pytest.fixture(scope="module")
def train_cfg():
    return leer_train(ROOT / "params.yaml")


@pytest.fixture(scope="module")
def dvc_texto():
    return (ROOT / "dvc.yaml").read_text()


# --- una sola definicion de la configuracion ---------------------------------

class TestConfiguracionUnica:
    def test_la_tabla_cubre_todos_los_niveles_y_modelos(self, params):
        """Cada combinacion que el pipeline entrena tiene que estar en la tabla.

        Si falta una, el script cae al default y el artefacto produced no
        coincide con lo que dice la tabla.
        """
        for nivel in ("grupo", "especie"):
            for modelo in ("rf", "xgb", "lgbm"):
                assert modelo in (params.get(nivel) or {}), (
                    f"params.yaml no define {nivel}.{modelo}")

    def test_no_hay_configuraciones_por_afuera_de_la_tabla(self, train_cfg):
        """La tabla vieja (final_eval) dejo de existir: duplicaba los numeros."""
        assert "final_eval" not in train_cfg, (
            "train.final_eval duplica la configuracion: usar train.baselines")
        assert "baselines" in train_cfg

    def test_los_tres_scripts_usan_el_modulo_compartido(self):
        """train_baselines, evaluate_holdout y evaluate_train_all leen la tabla.

        Antes cada uno leia una parte distinta de params.yaml y por eso el
        comando de una etapa no coincidia con el artefacto que producia.
        """
        for script in ("train_baselines.py", "evaluate_holdout.py",
                       "evaluate_train_all.py"):
            texto = (STEPS / "08_model" / script).read_text()
            assert "config_de_modelo" in texto, (
                f"{script} no resuelve la configuracion con model_config")
            assert "leer_params" in texto or "leer_train" in texto, (
                f"{script} no lee params.yaml")

    def test_la_semilla_es_una_sola(self, params):
        assert params.get("random_state") == 42


# --- los artefactos no dependen del reloj ni del orden de iteracion ----------

class TestArtefactosDeterministas:
    @pytest.mark.parametrize("script", [
        "07_features/extract_features.py",
        "07_features/rgb_integration.py",
        "08_model/generate_consolidated_report.py",
        "08_model/compare_models.py",
    ])
    def test_no_se_escriben_tiempos_en_los_artefactos(self, script):
        """Los tiempos de corrida no van a un archivo versionado.

        Si van, el hash del artefacto cambia en cada ejecucion y la etapa
        nunca queda al dia: el repo se ensucia solo. Lo que se busca es que
        un tiempo no se guarde como clave de un diccionario que despues se
        escribe, no que se mentione en el codigo.
        """
        texto = (STEPS / script).read_text()
        for clave in ("per_tile_timing", "total_seconds", "mean_seconds",
                      "median_seconds", "min_seconds", "max_seconds"):
            assert f'"{clave}"' not in texto, (
                f"{script}: '{clave}' se escribe en un diccionario que acaba "
                f"en el artefacto: el hash cambia en cada corrida")
            assert f'["{clave}"]' not in texto, (
                f"{script}: '{clave}' se agrega al diccionario del artefacto")

    def test_los_reportes_qc_no_tienen_tiempos(self):
        """El reporte QC que hay en disco no debe traer tiempos."""
        reporte = ROOT / "data" / "06_reporting" / "features_qc_report.json"
        if not reporte.exists():
            pytest.skip("sin datos del pipeline (correr dvc repro primero)")
        import json
        datos = json.loads(reporte.read_text())
        assert "per_tile_timing" not in datos, (
            "el reporte de QC trae tiempos de corrida: cambian en cada "
            "corrida y la etapa nunca queda al dia")

    def test_ningun_artefacto_guarda_el_reloj_ni_la_ruta(self):
        """Nada que varies entre corridas puede estar en un archivo de salida.

        Un timestamp, una duracion o el directorio de trabajo cambian el hash
        del artefacto en cada ejecucion: la etapa queda siempre desactualizada
        y el repositorio nunca esta limpio. Pasó con el reporte de EDA, que
        guardaba el directorio de trabajo como si fuera una marca de tiempo.
        """
        import json
        volatiles = {"timestamp", "generated_at", "created_at", "elapsed",
                     "total_seconds", "per_tile_timing", "working_dir",
                     "cwd", "hostname", "user", "run_date"}
        patron = re.compile(rf'"({"|".join(sorted(volatiles))})"')
        for reporte in sorted((ROOT / "data" / "06_reporting").glob("*.json")):
            try:
                datos = json.loads(reporte.read_text())
            except Exception:
                continue
            encontrado = patron.findall(reporte.read_text())
            assert not encontrado, (
                f"{reporte.name} guarda {encontrado}: cambia en cada corrida")

    def test_el_codigo_no_mete_el_reloj_en_un_artefacto(self):
        """En el codigo: el reloj no puede ser el valor de un diccionario.

        Es el patron exacto del bug: una clave del JSON que se armaba con la
        hora o con el directorio de trabajo. Que la fecha aparezca en un
        log esta bien: ahi no se escribe nada que se versione.
        """
        reloj = (r"(?:date\.today\(\)|datetime\.now\(\)|datetime\.utcnow\(\)"
                 r"|str\(Path\.cwd\(\)\)|os\.getcwd\(\))")
        patron = re.compile(rf'"[^"]*"\s*:\s*[^,{{\n]*{reloj}')
        for script in sorted(STEPS.rglob("*.py")):
            if "__pycache__" in script.parts:
                continue
            texto = script.read_text()
            m = patron.search(texto)
            assert not m, (
                f"{script.relative_to(ROOT)} arma una clave del artefacto con "
                f"el reloj o la ruta: {m.group(0)[:60] if m else ''}")

    def test_los_reportes_consolidados_no_llevan_fecha(self):
        """La fecha del dia no va al reporte: cambia el hash cada dia."""
        for script in ("08_model/generate_consolidated_report.py",
                       "08_model/compare_models.py"):
            texto = (STEPS / script).read_text()
            assert '"created": str(date.today())' not in texto, (
                f"{script} escribe la fecha de hoy en el artefacto")
            assert '"created": None' not in texto, (
                f"{script} deja el campo created vacio: sacarlo del todo")

    def test_los_globs_se_ordenan_antes_de_elegir(self):
        """Elegir el primer archivo de un glob sin ordenar es azar.

        pathlib no garantiza el orden del sistema de archivos, asi que el
        reporte consolidated podia tomar un holdout distinto en cada corrida.
        """
        texto = (STEPS / "08_model" / "generate_consolidated_report.py").read_text()
        for m in re.finditer(r"list\((\w+)\.glob\(", texto):
            var = m.group(1)
            assert f"sorted({var}.glob(" in texto, (
                f"el glob sobre {var} no esta ordenado: "
                f"el archivo elegido puede cambiar entre corridas")

    def test_las_filas_se_ordenan_por_id(self):
        """En paralelo las teselas terminan en orden distinto cada vez."""
        for script in ("07_features/extract_features.py",
                       "07_features/rgb_integration.py"):
            texto = (STEPS / script).read_text()
            assert "list(tree_points.keys())" not in texto
            assert "list(tree_rgb.keys())" not in texto
            assert "sorted(tree_points.keys())" in texto or "sorted(tree_rgb.keys())" in texto


# --- el pipeline se puede correr desde cero ----------------------------------

class TestPipelineSinCiclos:
    def test_los_scripts_importan_lo_que_usan(self):
        """Un helper usado sin importar es un NameError en runtime.

        Pasó con ordenar_clases en evaluate_holdout.py: la rama lo usaba sin
        importarlo y la etapa se caia al ejecutarse. Los tests no lo veian
        porque no llegaban a esa linea.
        """
        helpers = ("ordenar_clases", "config_de_modelo", "leer_params",
                   "leer_train", "load_taxonomy", "GRUPO_ORDEN")
        for script in sorted(STEPS.rglob("*.py")):
            if "__pycache__" in script.parts:
                continue
            texto = script.read_text()
            for helper in helpers:
                if not re.search(rf"\b{helper}\b", texto):
                    continue
                # el archivo que lo define no lo importa
                if re.search(rf"^(def|class) {helper}\b", texto, re.M):
                    continue
                if re.search(rf"^{helper}\s*[:=]", texto, re.M):
                    continue
                # se usa como funcion o como atributo
                usado = re.search(rf"(?<![\w.]){helper}\s*\(", texto) or \
                    re.search(rf"(?<![\w.]){helper}\b(?!\s*\()", texto)
                if not usado:
                    continue
                importado = re.search(
                    rf"^\s*(?:from\s+\w+\s+)?import\s+.*\b{helper}\b",
                    texto, re.M) or re.search(
                    rf"^\s*from\s+\w+\s+import\s+.*\b{helper}\b", texto, re.M)
                assert importado, (
                    f"{script.relative_to(ROOT)} usa {helper} pero no lo importa")

    def test_las_etapas_declaran_el_yaml_de_taxonomia(self, dvc_texto):
        """La taxonomia es un insumo del pipeline: tiene que estar declarada.

        spatial_split arma la columna Grupo a partir del yaml. Sin declararlo
        como dependencia, cambiar la taxonomia no invalida la etapa y sus
        salidas quedan con los nombres viejos.
        """
        for etapa in ("spatial_split",):
            m = re.search(rf"^  {etapa}:\n(?:.*\n)*?(?=^  [a-z_0-9]+:\n|\Z)",
                          dvc_texto, re.M)
            assert m, f"no encuentro la etapa {etapa}"
            assert "config/taxonomy.yaml" in m.group(0), (
                f"{etapa} no declara config/taxonomy.yaml entre sus deps")

    def test_las_etapas_que_usan_el_modulo_lo_declaran(self, dvc_texto):
        """El modulo steps/08_model/taxonomy.py es codigo: dep de quien lo usa.

        Sin esto, un cambio en el orden canonico de las clases no invalida las
        etapas que lo importan y sus artefactos quedan desactualizados.
        """
        importadores = set()
        for script in sorted((STEPS / "08_model").glob("*.py")):
            if re.search(r"^\s*from taxonomy import", script.read_text(), re.M):
                importadores.add(script.name)
        etapas_por_script = {}
        for m in re.finditer(r"^  ([a-z_0-9]+):\n((?:.*\n)*?)(?=^  [a-z_0-9]+:\n|\Z)",
                             dvc_texto, re.M):
            nombre, bloque = m.group(1), m.group(2)
            cmd = re.search(r"^\s*cmd: (.*)$", bloque, re.M)
            if not cmd:
                continue
            sm = re.search(r"steps/08_model/([\w_]+\.py)", cmd.group(1))
            if sm and sm.group(1) in importadores:
                etapas_por_script[nombre] = sm.group(1)
        assert etapas_por_script, "ninguna etapa importa el modulo de taxonomia"
        for etapa in etapas_por_script:
            m = re.search(rf"^  {etapa}:\n(?:.*\n)*?(?=^  [a-z_0-9]+:\n|\Z)",
                          dvc_texto, re.M)
            assert "steps/08_model/taxonomy.py" in m.group(0), (
                f"{etapa} importa el modulo de taxonomia pero no lo declara "
                f"entre sus deps")

    def test_ninguna_etapa_congelada_tiene_salidas_versionadas(self, dvc_texto):
        """Una etapa congelada con salidas versionadas no se puede rehacer.

        Sus resultados viven solo en el almacenamiento de quien la dejo
        congelada, y una persona nueva no puede correr el pipeline desde
        cero: se frena con "missing data".

        La excepcion son las etapas que no se pueden reproducir en esta
        maquina: los resultados del modelo 3D vienen de la corrida con GPU
        en el cluster. Si se re-ejecutaran en CPU, un marcador de posicion
        pisaria el numero real.
        """
        permitidas = {
            "train_pointnet": "el modelo 3D se entrena con GPU en Mendieta",
            "train_pointnet_especie": "el modelo 3D se entrena con GPU en Mendieta",
            "param_sweep": "etapa manual, sus salidas no se versionan",
        }
        etapas = re.split(r"\n(?=  [a-z_0-9]+:\n)", dvc_texto)
        congeladas_con_salidas = []
        for etapa in etapas:
            if not re.match(r"^  [a-z_0-9]+:\n", etapa):
                continue
            if "frozen: true" in etapa:
                if re.search(r"^\s*outs:\n(?:\s*-\s*\S+\n?)+", etapa, re.M):
                    congeladas_con_salidas.append(etapa.splitlines()[0].strip())
        for nombre in congeladas_con_salidas:
            clave = nombre.rstrip(":")
            assert clave in permitidas, (
                f"la etapa {clave} esta congelada con salidas versionadas y no "
                f"esta en la lista de excepciones justificadas")
        # las excepciones que ya no aplican se limpian solas
        for clave in list(permitidas):
            if clave not in [n.rstrip(":") for n in congeladas_con_salidas]:
                del permitidas[clave]

    def test_el_ajuste_de_hiperparametros_no_es_una_etapa(self, dvc_texto):
        """El ajuste propone valores; no es una etapa que deje artefactos."""
        assert "tune_baselines:" not in dvc_texto
        assert "tune_baselines_especie:" not in dvc_texto

    def test_los_comandos_no_llevan_hiperparametros_hardcodeados(self, dvc_texto):
        """La config se lee de params.yaml, no del comando.

        Referenciar un valor con ${train....} esta bien: es la misma tabla.
        Lo que no puede aparecer es un numero literal, porque ese numero
        queda escondido del que edita la tabla.
        """
        literales = re.compile(
            r"--(?:n-estimators|max-depth|min-samples-leaf|learning-rate|"
            r"class-weight)\s+(?!\$\{)(\S+)")
        for m in re.finditer(r"^\s*cmd: (.*)$", dvc_texto, re.M):
            cmd = m.group(1)
            for flag in literales.findall(cmd):
                assert not re.match(r"^\d", flag), (
                    f"el comando lleva un valor literal ({flag}): "
                    f"la configuracion tiene que salir de params.yaml")

    def test_las_etapas_de_modelo_declaran_su_seccion_de_params(self, dvc_texto):
        """Cada etapa que entrena declara la tabla que usa."""
        for etapa in ("train_baselines", "train_baselines_especie",
                      "evaluate_holdout_grupo_rf", "evaluate_train_all_grupo_rf"):
            m = re.search(rf"^  {etapa}:\n(?:.*\n)*?(?=^  [a-z_0-9]+:\n|\Z)",
                          dvc_texto, re.M)
            assert m, f"no encuentro la etapa {etapa}"
            bloque = m.group(0)
            assert "train.baselines" in bloque, (
                f"{etapa} no declara train.baselines entre sus params")
