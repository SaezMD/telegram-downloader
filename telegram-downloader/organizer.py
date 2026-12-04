import os
import re
import shutil
import unicodedata
import json
import uuid
from pathlib import Path
from guessit import guessit

DRY_RUN = os.getenv("ORGANIZER_DRY_RUN", "false").lower() == "true"

BASE = Path(os.getenv("LIBRARY_DIR", "/mnt/plexmedia"))
DEST_LIBROS = BASE / "Books"
DEST_PELIS = BASE / "Peliculas"
DEST_SERIES = BASE / "Series"
PENDING_FILE = Path(os.getenv("ORGANIZER_PENDING_FILE", "/config/pending_series.json"))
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

def serie_conocida(titulo):
    """True si el título coincide con alguna carpeta de Series (sin el sufijo S01)."""
    objetivo = normalizar(titulo)
    if DEST_SERIES.exists():
        for c in DEST_SERIES.iterdir():
            if c.is_dir() and normalizar(re.sub(r"\s+S\d+$", "", c.name)) == objetivo:
                return True
    return False


def _leer_pendientes():
    try:
        return json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _guardar_pendientes(datos):
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PENDING_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PENDING_FILE)


def crear_pendiente(ruta, titulo, temporada):
    datos = _leer_pendientes()
    for token, p in datos.items():
        if p["ruta"] == str(ruta):
            return token
    token = uuid.uuid4().hex[:8]
    datos[token] = {"ruta": str(ruta), "titulo": titulo, "temporada": temporada}
    _guardar_pendientes(datos)
    return token


def buscar_pendiente(ruta):
    ruta = str(a_ruta_biblioteca(ruta))
    for token, p in _leer_pendientes().items():
        if p["ruta"] == ruta:
            return token
    return None

def listar_series_temporada(temporada):
    """Carpetas de Series de esa temporada, p. ej. todas las '... S01'."""
    if not DEST_SERIES.exists():
        return []
    sufijo = f" S{int(temporada):02d}"
    return sorted(
        (c.name for c in DEST_SERIES.iterdir() if c.is_dir() and c.name.endswith(sufijo)),
        key=str.lower,
    )


def obtener_pendiente(token):
    return _leer_pendientes().get(token)


def guardar_opciones(token, opciones):
    datos = _leer_pendientes()
    if token in datos:
        datos[token]["opciones"] = opciones
        _guardar_pendientes(datos)


def descartar_pendiente(token):
    datos = _leer_pendientes()
    if datos.pop(token, None) is not None:
        _guardar_pendientes(datos)


def guardar_pregunta(token, ask_id, msg_id, chat_id):
    datos = _leer_pendientes()
    if token in datos:
        datos[token].update({"ask_id": ask_id, "msg_id": msg_id, "chat_id": chat_id})
        _guardar_pendientes(datos)


def buscar_por_pregunta(ask_id):
    for token, p in _leer_pendientes().items():
        if p.get("ask_id") == ask_id:
            return token
    return None


def resolver_pendiente(token, carpeta_nombre=None, titulo=None):
    """Mueve el archivo pendiente y devuelve el texto del resultado."""
    datos = _leer_pendientes()
    p = datos.get(token)
    if not p:
        return "NOT MOVED: esa pregunta ya no existe"

    ruta = Path(p["ruta"])
    if not ruta.exists():
        datos.pop(token)
        _guardar_pendientes(datos)
        return "NOT MOVED: el archivo ya no está en completed"

    if carpeta_nombre:
        carpeta = DEST_SERIES / carpeta_nombre
    else:
        carpeta = carpeta_serie(titulo or p["titulo"], p["temporada"])

    destino = carpeta / ruta.name
    if destino.exists():
        return f"NOT MOVED: ya existe en destino ({carpeta})"

    carpeta_nueva = not carpeta.exists()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        shutil.move(str(ruta), str(destino))
    except Exception as e:
        return f"NOT MOVED: error al mover ({e})"

    datos.pop(token)
    _guardar_pendientes(datos)
    texto = f"📺 Serie → {carpeta}"
    texto += " (carpeta NUEVA)" if carpeta_nueva else " (carpeta ya existía)"
    return texto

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

    if tipo == "serie":
        titulo = info.get("title")
        temporada = info.get("season")
        if titulo and temporada and not serie_conocida(titulo):
            if DRY_RUN:
                return f"DRY RUN: preguntaría por la serie «{titulo}» T{temporada}"
            crear_pendiente(ruta, titulo, temporada)
            return f"NOT MOVED: ¿serie nueva? «{titulo}» T{temporada}, pendiente de confirmar"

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