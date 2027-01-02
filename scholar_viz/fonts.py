"""Registro em processo das fontes oficiais embutidas (DM Sans e Plus Jakarta Sans).

Funciona em Linux (fontconfig), Windows (GDI private font), macOS (CoreText)
e também registra os arquivos no Matplotlib, inclusive dentro de bundles PyInstaller.
"""
import ctypes
import ctypes.util
import os
import sys

_REGISTERED = False


def _fonts_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", "fonts")


def _register_linux(path: str) -> bool:
    try:
        libname = ctypes.util.find_library("fontconfig") or "libfontconfig.so.1"
        fc = ctypes.CDLL(libname)
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fc.FcConfigAppFontAddFile.restype = ctypes.c_int
        return bool(fc.FcConfigAppFontAddFile(None, os.fsencode(path)))
    except Exception:
        return False


def _register_windows(path: str) -> bool:
    try:
        FR_PRIVATE = 0x10
        gdi32 = ctypes.windll.gdi32
        gdi32.AddFontResourceExW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        gdi32.AddFontResourceExW.restype = ctypes.c_int
        return bool(gdi32.AddFontResourceExW(path, FR_PRIVATE, 0))
    except Exception:
        return False


def _register_macos(path: str) -> bool:
    try:
        ct = ctypes.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool
        ]
        cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
        ct.CTFontManagerRegisterFontsForURL.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        ct.CTFontManagerRegisterFontsForURL.restype = ctypes.c_bool
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        raw = os.fsencode(path)
        url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), False)
        if not url:
            return False
        ok = bool(ct.CTFontManagerRegisterFontsForURL(url, 1, None))  # kCTFontManagerScopeProcess
        cf.CFRelease(url)
        return ok
    except Exception:
        return False


def register_bundled_fonts() -> list[str]:
    """Registra todas as fontes .ttf em assets/fonts/ no processo atual e no Matplotlib."""
    global _REGISTERED
    folder = _fonts_dir()
    if not os.path.isdir(folder):
        return []
    files = sorted(
        os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".ttf")
    )
    if _REGISTERED or not files:
        return files

    for path in files:
        if sys.platform == "win32":
            _register_windows(path)
        elif sys.platform == "darwin":
            _register_macos(path)
        else:
            _register_linux(path)

    try:
        from matplotlib import font_manager
        for path in files:
            try:
                font_manager.fontManager.addfont(path)
            except Exception:
                pass
    except Exception:
        pass

    _REGISTERED = True
    return files


def resolve_font_families(root=None) -> dict[str, str]:
    """Retorna as famílias efetivamente disponíveis para UI e títulos."""
    fallback = "Segoe UI" if sys.platform == "win32" else ("Helvetica Neue" if sys.platform == "darwin" else "DejaVu Sans")
    avail = set()
    if root is not None:
        try:
            import tkinter.font as tkfont
            avail = set(tkfont.families(root))
        except Exception:
            avail = set()

    def _pick(preferred: str, alt: str) -> str:
        if preferred in avail:
            return preferred
        if alt in avail:
            return alt
        return fallback

    ui = _pick("DM Sans", fallback)
    title = _pick("Plus Jakarta Sans", ui)
    return {
        "ui": ui,
        "ui_medium": _pick("DM Sans Medium", ui),
        "title": title,
        "title_semi": _pick("Plus Jakarta Sans SemiBold", title),
    }
