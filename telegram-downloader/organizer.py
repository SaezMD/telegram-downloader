import os
import re
import shutil
import unicodedata
import json
import time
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
DIAS_DESCARTADO = 2

# Lo fija app.py justo antes de crear el resumen de cada archivo (sin awaits entre medias).
_contexto = {"grupo": None, "mensaje_id": None, "chat_id": None}


def fijar_contexto(grupo=None, mensaje_id=None, chat_id=None):
    _contexto.update(grupo=grupo, mensaje_id=mensaje_id, chat_id=chat_id)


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
        datos = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    for p in datos.values():
        if "ruta" in p and "archivos" not in p:  # formato antiguo: una pregunta por archivo
            p["archivos"] = [{"ruta": p.pop("ruta"), "temporada": p.get("temporada"),
                              "mensaje_id": p.get("msg_id"), "chat_id": p.get("chat_id")}]
            p.setdefault("grupo", None)
            p.setdefault("creado", time.time())
    return datos


def _guardar_pendientes(datos):
    limite = time.time() - DIAS_DESCARTADO * 86400
    datos = {t: p for t, p in datos.items()
             if not (p.get("descartado") and p.get("creado", 0) < limite)}
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PENDING_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PENDING_FILE)


def _archivo(ruta, temporada):
    return {"ruta": str(ruta), "temporada": temporada,
            "mensaje_id": _contexto["mensaje_id"], "chat_id": _contexto["chat_id"]}


def crear_pendiente(ruta, titulo, temporada):
    """Devuelve 'nuevo', 'agrupado' o 'descartado'. Un álbum comparte una sola pregunta."""
    datos = _leer_pendientes()
    ruta = str(ruta)
    grupo = _contexto["grupo"]

    for p in datos.values():
        if any(a["ruta"] == ruta for a in p["archivos"]):
            return "agrupado"

    if grupo:
        for p in datos.values():
            if p.get("grupo") == grupo and normalizar(p["titulo"]) == normalizar(titulo):
                if p.get("descartado"):
                    return "descartado"
                p["archivos"].append(_archivo(ruta, temporada))
                _guardar_pendientes(datos)
                return "agrupado"

    token = uuid.uuid4().hex[:8]
    datos[token] = {
        "titulo": titulo,
        "temporada": temporada,
        "grupo": grupo,
        "creado": time.time(),
        "msg_id": _contexto["mensaje_id"],
        "chat_id": _contexto["chat_id"],
        "archivos": [_archivo(ruta, temporada)],
    }
    _guardar_pendientes(datos)
    return "nuevo"


def buscar_pendiente(ruta):
    ruta = str(a_ruta_biblioteca(ruta))
    for token, p in _leer_pendientes().items():
        if any(a["ruta"] == ruta for a in p["archivos"]):
            return token
    return None

def guardar_texto(ruta, texto):
    """Guarda el resumen completo del archivo para poder reeditarlo al resolver la pregunta."""
    datos = _leer_pendientes()
    ruta = str(a_ruta_biblioteca(ruta))
    cambio = False
    for p in datos.values():
        for a in p["archivos"]:
            if a["ruta"] == ruta:
                a["texto"] = texto
                cambio = True
    if cambio:
        _guardar_pendientes(datos)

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
    """Cierra la pregunta sin mover. Devuelve sus archivos para actualizar los mensajes."""
    datos = _leer_pendientes()
    p = datos.pop(token, None)
    if p is None:
        return []
    if p.get("grupo"):
        # Recordamos el descarte para que los archivos del mismo álbum que lleguen después tampoco pregunten
        datos[uuid.uuid4().hex[:8]] = {"titulo": p["titulo"], "grupo": p["grupo"], "descartado": True,
                                       "creado": time.time(), "archivos": []}
    _guardar_pendientes(datos)
    return p["archivos"]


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


def _mover_archivo(archivo, nombre_serie):
    ruta = Path(archivo["ruta"])
    if not ruta.exists():
        return "NOT MOVED: el archivo ya no está en completed"

    carpeta = carpeta_serie(nombre_serie, archivo["temporada"])
    destino = carpeta / ruta.name
    if destino.exists():
        return f"NOT MOVED: ya existe en destino ({carpeta})"

    carpeta_nueva = not carpeta.exists()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        shutil.move(str(ruta), str(destino))
    except Exception as e:
        return f"NOT MOVED: error al mover ({e})"

    texto = f"📺 Serie → {carpeta}"
    return texto + (" (carpeta NUEVA)" if carpeta_nueva else " (carpeta ya existía)")


def resolver_pendiente(token, carpeta_nombre=None, titulo=None):
    """Mueve todos los archivos de la pregunta. Devuelve [(archivo, texto)] y cierra la pregunta."""
    datos = _leer_pendientes()
    p = datos.pop(token, None)
    if p is None:
        return []

    if carpeta_nombre:
        nombre = re.sub(r"\s+S\d+$", "", carpeta_nombre)  # "Celeste S01" -> "Celeste"
    else:
        nombre = titulo or p["titulo"]

    resultados = [(a, _mover_archivo(a, nombre)) for a in p["archivos"]]
    _guardar_pendientes(datos)
    return resultados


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
            estado = crear_pendiente(ruta, titulo, temporada)
            if estado == "descartado":
                return "NOT MOVED: lo has dejado sin mover (mismo álbum)"
            if estado == "agrupado":
                return f"NOT MOVED: ¿serie nueva? «{titulo}» T{temporada}, la pregunta está en otro archivo del álbum"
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