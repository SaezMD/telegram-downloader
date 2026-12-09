import os
import shutil
import time
import uuid

from pyrogram import enums
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from env import Env
from library_manager import SERIES_DIR, PELICULAS_DIR, DOWNLOADS_DIR
from logger_config import logger

PAGE_SIZE = 8
MAX_SESIONES = 50
SIN_FORMATO = enums.ParseMode.DISABLED
TODAS_LAS_RAICES = [SERIES_DIR, PELICULAS_DIR, DOWNLOADS_DIR]
RAICES = {"serie": [SERIES_DIR], "pelicula": [PELICULAS_DIR, DOWNLOADS_DIR]}

# Selecciones en curso: token -> {"tipo", "items": [(nombre, ruta)], "elegido"}
_sesiones = {}


def menu_inicio():
    texto = "¿Qué quieres borrar?"
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("📺 Serie", callback_data="del:t:serie"),
         InlineKeyboardButton("🎬 Película", callback_data="del:t:pelicula")],
        [InlineKeyboardButton("✖️ Cancelar", callback_data="del:x")],
    ])
    return texto, markup


def _fmt(b: int) -> str:
    for unidad in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {unidad}"
        b /= 1024
    return f"{b:.1f} TB"


def _ruta_valida(ruta: str) -> bool:
    """Solo acepta elementos que estén justo dentro de una de las raíces y no sean enlaces."""
    ruta = os.path.abspath(ruta)
    if os.path.islink(ruta):
        return False
    padre = os.path.dirname(ruta)
    return any(padre == os.path.abspath(r) for r in TODAS_LAS_RAICES)


def _listar(tipo: str):
    items = []
    for raiz in RAICES[tipo]:
        if not os.path.isdir(raiz):
            continue
        for entrada in os.scandir(raiz):
            if entrada.name.startswith("."):
                continue
            if tipo == "serie":
                if not entrada.is_dir():
                    continue
                etiqueta = entrada.name
            else:
                etiqueta = f"{entrada.name} ({os.path.basename(raiz)})"
            items.append((etiqueta, entrada.path))
    items.sort(key=lambda x: x[0].lower())
    return items


def _tamano(ruta: str):
    if os.path.isfile(ruta):
        return os.path.getsize(ruta), 1
    total, n = 0, 0
    for dirpath, _, files in os.walk(ruta):
        for f in files:
            p = os.path.join(dirpath, f)
            if not os.path.islink(p):
                total += os.path.getsize(p)
                n += 1
    return total, n


def _descarga_en_curso() -> bool:
    """Heurística: hay algún archivo modificado en los últimos 2 minutos en la carpeta de descargas incompletas."""
    carpeta = Env().DOWNLOAD_INCOMPLETED_PATH
    if not os.path.isdir(carpeta):
        return False
    ahora = time.time()
    for dirpath, _, files in os.walk(carpeta):
        for f in files:
            if ahora - os.path.getmtime(os.path.join(dirpath, f)) < 120:
                return True
    return False


def _nueva_sesion(tipo, items) -> str:
    if len(_sesiones) >= MAX_SESIONES:
        _sesiones.clear()
    tok = uuid.uuid4().hex[:8]
    _sesiones[tok] = {"tipo": tipo, "items": items, "elegido": None}
    return tok


def _texto_lista(tipo: str) -> str:
    return "Elige la serie a borrar:" if tipo == "serie" else "Elige la película o carpeta a borrar:"


def _teclado_lista(tok: str, pagina: int):
    sesion = _sesiones[tok]
    items = sesion["items"]
    total = max(1, -(-len(items) // PAGE_SIZE))
    pagina = max(0, min(pagina, total - 1))

    filas = []
    for i in range(pagina * PAGE_SIZE, min((pagina + 1) * PAGE_SIZE, len(items))):
        filas.append([InlineKeyboardButton(items[i][0][:60], callback_data=f"del:pick:{tok}:{i}")])

    nav = []
    if pagina > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"del:ls:{tok}:{pagina - 1}"))
    nav.append(InlineKeyboardButton(f"{pagina + 1}/{total}", callback_data="del:nop"))
    if pagina < total - 1:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"del:ls:{tok}:{pagina + 1}"))
    filas.append(nav)
    filas.append([InlineKeyboardButton("✖️ Cancelar", callback_data=f"del:no:{tok}")])
    return InlineKeyboardMarkup(filas)


async def manejar_callback(cq):
    if str(cq.from_user.id) not in Env().AUTHORIZED_USER_ID:
        await cq.answer("Not authorized", show_alert=True)
        return

    partes = cq.data.split(":")
    accion = partes[1]

    if accion == "nop":
        await cq.answer()
        return

    if accion == "x":
        await cq.message.edit_text("Cancelado.", parse_mode=SIN_FORMATO)
        await cq.answer()
        return

    if accion == "t":
        tipo = partes[2]
        items = _listar(tipo)
        if not items:
            await cq.answer("No hay nada que borrar aquí", show_alert=True)
            return
        tok = _nueva_sesion(tipo, items)
        await cq.message.edit_text(_texto_lista(tipo), reply_markup=_teclado_lista(tok, 0),
                                   parse_mode=SIN_FORMATO)
        await cq.answer()
        return

    tok = partes[2]
    sesion = _sesiones.get(tok)
    if not sesion:
        await cq.answer("Esta selección ya no es válida. Empieza de nuevo con /borrar", show_alert=True)
        return

    if accion == "ls":
        pagina = int(partes[3])
        await cq.message.edit_text(_texto_lista(sesion["tipo"]),
                                   reply_markup=_teclado_lista(tok, pagina), parse_mode=SIN_FORMATO)
        await cq.answer()
        return

    if accion == "pick":
        idx = int(partes[3])
        if idx >= len(sesion["items"]):
            await cq.answer("Opción no válida", show_alert=True)
            return
        nombre, ruta = sesion["items"][idx]
        if not _ruta_valida(ruta):
            await cq.answer("Ruta no permitida", show_alert=True)
            return
        sesion["elegido"] = idx
        tamano, n = _tamano(ruta)
        texto = (f"¿Borrar definitivamente?\n\n{nombre}\n"
                 f"Tamaño: {_fmt(tamano)}\nArchivos: {n}\n\n"
                 "No se puede deshacer.")
        markup = InlineKeyboardMarkup([
            [InlineKeyboardButton("🗑 Sí, borrar", callback_data=f"del:ok:{tok}")],
            [InlineKeyboardButton("⬅️ Volver", callback_data=f"del:ls:{tok}:{idx // PAGE_SIZE}")],
            [InlineKeyboardButton("✖️ Cancelar", callback_data=f"del:no:{tok}")],
        ])
        await cq.message.edit_text(texto, reply_markup=markup, parse_mode=SIN_FORMATO)
        await cq.answer()
        return

    if accion == "ok":
        idx = sesion.get("elegido")
        if idx is None:
            await cq.answer("Primero elige qué borrar", show_alert=True)
            return
        nombre, ruta = sesion["items"][idx]
        if not _ruta_valida(ruta):
            await cq.answer("Ruta no permitida", show_alert=True)
            return
        if _descarga_en_curso():
            await cq.answer("Hay una descarga en curso. Prueba más tarde.", show_alert=True)
            return
        try:
            if os.path.isdir(ruta):
                shutil.rmtree(ruta)
            else:
                os.remove(ruta)
        except OSError as e:
            logger.error(f"borrar: error al eliminar {ruta}: {e}")
            await cq.answer(f"Error al borrar: {e}"[:190], show_alert=True)
            return
        _sesiones.pop(tok, None)
        logger.info(f"borrar: eliminado {ruta}")
        await cq.message.edit_text(f"🗑 Borrado: {nombre}", parse_mode=SIN_FORMATO)
        await cq.answer()
        return

    if accion == "no":
        _sesiones.pop(tok, None)
        await cq.message.edit_text("Cancelado.", parse_mode=SIN_FORMATO)
        await cq.answer()
        return

    await cq.answer()