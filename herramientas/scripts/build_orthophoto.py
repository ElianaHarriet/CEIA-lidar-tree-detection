#!/usr/bin/env python3
"""Generar una pseudo-orthoimage RGB desde la nube de puntos con color de camara.

El proyecto no tiene ortomosaico fotogrametrico, asi que la imagen de fondo
sale de los canales RGB de la nube cruda (point format 3, con red/green/blue de
16 bits). Para cada celda del raster gana el punto de mayor Z, que es
aproximadamente lo que veria una camara cenital mirando el dosel: los puntos
altos tapan a los de abajo, igual que el dosel tapa al suelo.

No es un ortomosaico: no corrige geometria de camara ni rellena huecos de
copa. Las celdas sin retornos quedan como nodata. Para estructura fina de
arboles conviene superponer Copa.shp encima.
"""
import argparse
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:  # --help tiene que andar en un interprete pelado
    np = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REPO_ROOT, TARGET_EPSG  # noqa: E402

DEFAULT_INPUT = REPO_ROOT / "forest_lidar_pipeline" / "data" / "01_raw" / "IA_LIDAR_Data_001.las"
DEFAULT_OUTPUT = REPO_ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto_ortho.tif"

DEFAULT_CHUNK = 4_000_000


def grid_shape(x0, ymax, xmax, ymin, res):
    """Devuelve (width, height) en celdas para el bbox indicado a esa resolucion.

    Se usan floor y no ceil a proposito: el alto y el ancho deben caer dentro
    del bbox de la nube, asi el raster no se pasa del extent que usan las
    capas vectoriales del proyecto QGIS.
    """
    width = int((xmax - x0) / res)
    height = int((ymax - ymin) / res)
    return width, height


def cell_indices(x, y, x0, ymax, res, width, height):
    """Devuelve (ix, iy, dentro) para cada punto.

    iy crece hacia abajo desde ymax, que es la convencion de los rasters
    (origen arriba a la izquierda) y la que espera rasterio al escribir.
    `dentro` marca los puntos que caen en el grid; el resto se descarta.

    A partir de aca hace falta numpy: main() lo verifica antes de llegar.
    """
    ix = ((np.asarray(x, dtype=np.float64) - x0) / res).astype(np.int64)
    iy = ((ymax - np.asarray(y, dtype=np.float64)) / res).astype(np.int64)
    dentro = (ix >= 0) & (ix < width) & (iy >= 0) & (iy < height)
    return ix, iy, dentro


def topmost_per_cell(ix, iy, z, width):
    """Devuelve los indices de los puntos que ganan su celda.

    Gana el de mayor Z. Se ordenan las celdas y, dentro de cada una, los puntos
    de mayor a menor Z; el primero de cada celda es el ganador.
    """
    cell = iy * width + ix
    order = np.lexsort((-z, cell))
    cs = cell[order]
    primero = np.ones(len(cs), dtype=bool)
    primero[1:] = cs[1:] != cs[:-1]
    return order[primero]


class OrthoBuilder:
    """Acumula el punto mas alto por celda a lo largo de varios chunks.

    La nube tiene 131M puntos, asi que no entra en memoria: se lee por partes.
    Como cada chunk trae puntos de la zona que sea, el ganador de una celda
    puede cambiar entre chunks, asi que se guarda el Z ganador y solo se
    sobreescribe la celda si el punto nuevo esta mas alto.
    """

    def __init__(self, x0, ymax, res, width, height):
        self.x0 = x0
        self.ymax = ymax
        self.res = res
        self.width = width
        self.height = height
        self._rgb = np.zeros(width * height * 3, dtype=np.uint8)
        self._best_z = np.full(width * height, -np.inf, dtype=np.float64)

    def add(self, x, y, z, r, g, b):
        """Agrega un chunk de puntos. r/g/b en 0..65535 (o 0..255)."""
        ix, iy, dentro = cell_indices(x, y, self.x0, self.ymax, self.res,
                                      self.width, self.height)
        if not dentro.any():
            return 0
        ix, iy, z = ix[dentro], iy[dentro], np.asarray(z, dtype=np.float64)[dentro]
        r, g, b = (np.asarray(r)[dentro] for r in (r, g, b))
        cell = iy * self.width + ix
        # Ganador dentro de este chunk
        keep = topmost_per_cell(ix, iy, z, self.width)
        cell, ix, iy = cell[keep], ix[keep], iy[keep]
        z, r, g, b = z[keep], r[keep], g[keep], b[keep]
        # Y solo si le gana al ganador global de la celda
        gana = z > self._best_z[cell]
        if not gana.any():
            return 0
        cell, z = cell[gana], z[gana]
        self._best_z[cell] = z
        self._rgb.reshape(-1, 3)[cell] = np.column_stack(
            [self._a8(r[gana]), self._a8(g[gana]), self._a8(b[gana])]
        )
        return int(gana.sum())

    @staticmethod
    def _a8(v):
        """Baja un canal RGB a 0..255. La nube viene en 16 bits."""
        v = np.asarray(v)
        return (v >> 8).astype(np.uint8) if v.dtype == np.uint16 else v.astype(np.uint8)

    @property
    def n_celdas(self):
        return self.width * self.height

    @property
    def n_pixeles(self):
        return int((self._best_z > -np.inf).sum())

    def to_array(self):
        """Devuelve el raster (height, width, 3) uint8."""
        return self._rgb.reshape(self.height, self.width, 3)

    def save(self, path):
        """Escribe el GeoTIFF. Importa rasterio aca para que las pruebas no lo necesiten."""
        try:
            import rasterio
            from rasterio.enums import Resampling
            from rasterio.transform import from_origin
        except ImportError:
            sys.exit("error: falta rasterio (uv run --with rasterio ...)")
        transform = from_origin(self.x0, self.ymax, self.res, self.res)
        with rasterio.open(
            path, "w", driver="GTiff", height=self.height, width=self.width,
            count=3, dtype="uint8", nodata=0, crs=f"EPSG:{TARGET_EPSG}",
            transform=transform, compress="deflate", tiled=True, blockxsize=256,
            blocksize=256, photometric="RGB",
        ) as dst:
            dst.write(self.to_array().transpose(2, 0, 1))
            dst.build_overviews([2, 4, 8], Resampling.average)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", default=str(DEFAULT_INPUT),
                    help="nube LAS/LAZ con canales RGB")
    ap.add_argument("--output", default=str(DEFAULT_OUTPUT),
                    help="GeoTIFF RGB de salida")
    ap.add_argument("--resolution", type=float, default=1.0,
                    help="lado de la celda en metros (default: 1.0)")
    ap.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK,
                    help=f"puntos por lectura (default: {DEFAULT_CHUNK})")
    args = ap.parse_args()

    try:
        import laspy
    except ImportError:
        sys.exit("error: falta laspy (uv run --with laspy ...)")
    if np is None:
        sys.exit("error: falta numpy (uv run --with numpy ...)")

    src = Path(args.input)
    if not src.exists():
        sys.exit(f"error: no existe {src}")
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    las = laspy.open(src)
    dims = set(las.header.point_format.dimension_names)
    faltan = [d for d in ("red", "green", "blue") if d not in dims]
    if faltan:
        las.close()
        sys.exit(f"error: la nube no tiene color, faltan {faltan}. "
                 "Hace falta point format 3 o superior con RGB.")
    h = las.header
    x0, ymax, xmax, ymin = h.mins[0], h.maxs[1], h.maxs[0], h.mins[1]
    width, height = grid_shape(x0, ymax, xmax, ymin, args.resolution)
    total = h.point_count
    print(f"entrada: {src.name}  puntos: {total:,}")
    print(f"bbox: X {x0:.0f}..{xmax:.0f}  Y {ymin:.0f}..{ymax:.0f}")
    print(f"raster: {width}x{height} celdas a {args.resolution} m "
          f"({args.resolution * 100:.0f} cm)")

    builder = OrthoBuilder(x0, ymax, args.resolution, width, height)
    leidos = 0
    for puntos in las.chunk_iterator(args.chunk_size):
        x = np.asarray(puntos.x)
        y = np.asarray(puntos.y)
        z = np.asarray(puntos.z)
        builder.add(x, y, z,
                    np.asarray(puntos.red), np.asarray(puntos.green),
                    np.asarray(puntos.blue))
        leidos += len(x)
        pct = 100.0 * leidos / total
        print(f"  {leidos:>12,} / {total:,}  ({pct:5.1f}%)  "
              f"pintas: {builder.n_pixeles:,}")
    las.close()

    builder.save(out)
    lleno = 100.0 * builder.n_pixeles / builder.n_celdas
    kb = out.stat().st_size / 1024
    print(f"escrito: {out}  ({kb:,.0f} KB)")
    print(f"celdas con color: {lleno:.1f}%  (el resto queda como nodata)")


if __name__ == "__main__":
    main()
