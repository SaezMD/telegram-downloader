import os

LIBRARY_DIR = os.getenv("LIBRARY_DIR", "/mnt/plexmedia")
SERIES_DIR = os.path.join(LIBRARY_DIR, "Series")
PELICULAS_DIR = os.path.join(LIBRARY_DIR, "Peliculas")
DOWNLOADS_DIR = os.path.join(LIBRARY_DIR, "downloads")


def validar_nombre(nombre: str) -> str | None:
    """Devuelve un mensaje de error, o None si el nombre vale."""
    if not nombre:
        return "Falta el nombre de la serie. Uso: /nueva Nombre de la serie"
    if len(nombre) > 200:
        return "El nombre es demasiado largo (máximo 200 caracteres)"
    if "/" in nombre or "\\" in nombre:
        return "El nombre no puede contener / ni \\"
    if nombre.startswith("."):
        return "El nombre no puede empezar por punto"
    return None


def crear_serie(nombre: str) -> str:
    """Crea la carpeta de una serie en Series/ y devuelve el texto de respuesta."""
    nombre = nombre.strip()

    error = validar_nombre(nombre)
    if error:
        return f"❌ {error}"

    if not os.path.isdir(SERIES_DIR):
        return f"❌ No encuentro la carpeta {SERIES_DIR}. ¿Está montada la biblioteca?"

    ruta = os.path.join(SERIES_DIR, nombre)
    if os.path.exists(ruta):
        return f"⚠️ Ya existe: {nombre}"

    os.makedirs(ruta)
    return f"✅ Carpeta creada: {nombre}"