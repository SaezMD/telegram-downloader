import os
import re
import shutil
import unicodedata
from pathlib import Path
from guessit import guessit

DRY_RUN = os.getenv("ORGANIZER_DRY_RUN", "false").lower() == "true"

BASE = Path(os.getenv("LIBRARY_DIR", "/mnt/plexmedia"))
DEST_LIBROS = BASE / "Books"
DEST_PELIS = BASE / "Peliculas"
DEST_SERIES = BASE / "Series"
SRC_DESDE = os.getenv("ORGANIZER_SRC_FROM", "/download")
SRC_HASTA = os.getenv("ORGANIZER_SRC_TO", "/watch/telegrambot2")


def a_ruta_biblioteca(ruta):
    texto = str(ruta)
    if texto.startswith(SRC_DESDE + "/"):
        return Path(SRC_HASTA + texto[len(SRC_DESDE):])
    return Path(texto)


EXT_LIBROS = {".epub", ".pdf", ".mobi", ".azw3", ".cbz", ".cbr"}
EXT_VIDEO = {".mkv", ".mp4", ".avi", ".mov", ".m4v"}

ETIQUETAS = {"libro": "📚 Libro", "pelicula": "🎬 Película", "serie": "📺 Serie"}


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9]+", " ", texto.lower())
    return texto.strip()


def carpeta_serie(titulo, temporada):
    nombre = f"{titulo} S{temporada:02d}"
    objetivo = normalizar(nombre)
    if DEST_SERIES.exists():
        for c in DEST_SERIES.iterdir():
            if c.is_dir() and normalizar(c.name) == objetivo:
                return c
    return DEST_SERIES / nombre


def clasificar(ruta):
    ext = ruta.suffix.lower()
    if ext in EXT_LIBROS:
        return "libro", None
    if ext in EXT_VIDEO:
        info = guessit(ruta.name)
        if info.get("type") == "episode":
            return "serie", info
        return "pelicula", info
    return "ignorar", None


def calcular_destino(ruta, tipo, info):
    if tipo == "libro":
        return DEST_LIBROS / ruta.name
    if tipo == "pelicula":
        return DEST_PELIS / ruta.name
    if tipo == "serie":
        titulo = info.get("title")
        temporada = info.get("season")
        if not titulo or not temporada:
            return None
        return carpeta_serie(titulo, temporada) / ruta.name
    return None


def organizar(ruta):
    """Mueve el archivo a su carpeta y devuelve el texto para el mensaje."""
    ruta = a_ruta_biblioteca(ruta)
    if not ruta.exists():
        return f"NOT MOVED: no encuentro el archivo ({ruta})"
    tipo, info = clasificar(ruta)

    if tipo == "ignorar":
        return f"NOT MOVED: tipo de archivo no reconocido ({ruta.suffix or 'sin extensión'})"

    destino = calcular_destino(ruta, tipo, info)
    if destino is None:
        return "NOT MOVED: no he podido detectar el título o la temporada de la serie"
    if destino.exists():
        return f"NOT MOVED: ya existe en destino ({destino.parent})"

    if DRY_RUN:
        return f"DRY RUN: {ETIQUETAS[tipo]} iría a {destino.parent}"

    carpeta_nueva = not destino.parent.exists()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(ruta), str(destino))
    except Exception as e:
        return f"NOT MOVED: error al mover ({e})"

    texto = f"{ETIQUETAS[tipo]} → {destino.parent}"
    if tipo == "serie":
        texto += " (carpeta NUEVA)" if carpeta_nueva else " (carpeta ya existía)"
    return texto