"""Componentes visuais antialiased (Pillow + ttk 9-slice) para o tema Editorial Clean.

Mantém 100% de compatibilidade nativa com Tkinter/ttk, Matplotlib e PyInstaller
em Linux, Windows e macOS, sem dependências externas além de Pillow (já incluído).
"""
import io
import math
import tkinter as tk

try:
    from PIL import Image, ImageDraw
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

try:
    from PIL import ImageTk
    _HAS_IMAGETK = True
except ImportError:
    _HAS_IMAGETK = False


def _hex_rgba(h: str, alpha: int = 255):
    s = (h or "#000000").lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), alpha)


def _blend(c1: str, c2: str, t: float) -> str:
    r1, g1, b1, _ = _hex_rgba(c1)
    r2, g2, b2, _ = _hex_rgba(c2)
    r = int(round(r1 + (r2 - r1) * t))
    g = int(round(g1 + (g2 - g1) * t))
    b = int(round(b1 + (b2 - b1) * t))
    return f"#{r:02X}{g:02X}{b:02X}"


def pil_to_tk(img):
    if _HAS_IMAGETK:
        return ImageTk.PhotoImage(img)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return tk.PhotoImage(data=buf.getvalue())


def rounded_surface(width: int, height: int, radius: int, fill: str,
                    border: str | None = None, border_w: float = 1.0,
                    outer_bg: str | None = None, scale: int = 4):
    """Cria uma imagem RGBA/RGB de retângulo arredondado com antialiasing 4x."""
    if not _HAS_PIL:
        return None
    w, h = max(width, 4), max(height, 4)
    sw, sh = w * scale, h * scale
    sr = max(0, min(radius * scale, min(sw, sh) // 2))
    base_rgba = _hex_rgba(outer_bg, 255) if outer_bg else (0, 0, 0, 0)
    img = Image.new("RGBA", (sw, sh), base_rgba)
    d = ImageDraw.Draw(img)
    pad = max(1, int(round(border_w * scale * 0.5)))
    rect = (pad, pad, sw - 1 - pad, sh - 1 - pad)
    fill_rgba = _hex_rgba(fill, 255)
    if border:
        d.rounded_rectangle(rect, radius=sr, fill=fill_rgba,
                            outline=_hex_rgba(border, 255),
                            width=max(1, int(round(border_w * scale))))
    else:
        d.rounded_rectangle((0, 0, sw - 1, sh - 1), radius=sr, fill=fill_rgba)
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    return pil_to_tk(img)


def rounded_tab_surface(width: int, height: int, fill: str,
                        underline: str | None = None, underline_h: int = 3,
                        border_bottom: str | None = None, scale: int = 4):
    """Cria superfície de aba moderna (estilo underline, sem bordas laterais pesadas)."""
    if not _HAS_PIL:
        return None
    w, h = max(width, 8), max(height, 8)
    sw, sh = w * scale, h * scale
    img = Image.new("RGBA", (sw, sh), _hex_rgba(fill, 255))
    d = ImageDraw.Draw(img)
    if border_bottom:
        bh = max(1, scale)
        d.rectangle((0, sh - bh, sw, sh), fill=_hex_rgba(border_bottom, 255))
    if underline:
        uh = underline_h * scale
        pad_x = 10 * scale
        d.rounded_rectangle(
            (pad_x, sh - uh - scale, sw - pad_x, sh),
            radius=max(1, uh // 2),
            fill=_hex_rgba(underline, 255),
        )
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    return pil_to_tk(img)


def rounded_scrollbar_thumb(width: int, height: int, fill: str,
                            trough: str, vertical: bool = True, scale: int = 4):
    """Thumb fino em formato de cápsula para scrollbars discretas."""
    if not _HAS_PIL:
        return None
    w, h = max(width, 4), max(height, 4)
    sw, sh = w * scale, h * scale
    img = Image.new("RGBA", (sw, sh), _hex_rgba(trough, 255))
    d = ImageDraw.Draw(img)
    if vertical:
        mx = max(2, int(sw * 0.22))
        my = max(2, int(scale * 1.5))
        r = max(2, (sw - 2 * mx) // 2)
        d.rounded_rectangle((mx, my, sw - mx - 1, sh - my - 1), radius=r, fill=_hex_rgba(fill, 255))
    else:
        mx = max(2, int(scale * 1.5))
        my = max(2, int(sh * 0.22))
        r = max(2, (sh - 2 * my) // 2)
        d.rounded_rectangle((mx, my, sw - mx - 1, sh - my - 1), radius=r, fill=_hex_rgba(fill, 255))
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    return pil_to_tk(img)


def make_kpi_icon(kind: str, accent: str, card_bg: str, size: int = 34, dark: bool = False):
    """Gera ícone minimalista em badge arredondado suave para cada KPI principal."""
    if not _HAS_PIL:
        return None
    s = 4
    S = size * s
    tint = _blend(card_bg, accent, 0.16 if dark else 0.11)
    img = Image.new("RGBA", (S, S), _hex_rgba(card_bg, 255))
    d = ImageDraw.Draw(img)
    r_box = int(S * 0.28)
    d.rounded_rectangle((0, 0, S - 1, S - 1), radius=r_box, fill=_hex_rgba(tint, 255))
    fg = _hex_rgba(accent, 255)
    lw = max(2, int(S * 0.068))

    if kind == "total":
        # Documento / folha acadêmica com linhas
        d.rounded_rectangle((S * 0.30, S * 0.22, S * 0.70, S * 0.78),
                            radius=int(S * 0.07), outline=fg, width=lw)
        for fy in (0.39, 0.51, 0.63):
            x2 = 0.60 if fy < 0.6 else 0.52
            d.line((S * 0.40, S * fy, S * x2, S * fy), fill=fg, width=lw)
    elif kind == "autores":
        # Pessoa / pesquisador
        d.ellipse((S * 0.38, S * 0.23, S * 0.62, S * 0.47), outline=fg, width=lw)
        d.arc((S * 0.24, S * 0.50, S * 0.76, S * 0.94), start=195, end=345, fill=fg, width=lw)
    elif kind == "periodo":
        # Calendário minimalista
        d.rounded_rectangle((S * 0.24, S * 0.30, S * 0.76, S * 0.76),
                            radius=int(S * 0.08), outline=fg, width=lw)
        d.line((S * 0.24, S * 0.45, S * 0.76, S * 0.45), fill=fg, width=lw)
        d.line((S * 0.38, S * 0.21, S * 0.38, S * 0.34), fill=fg, width=lw)
        d.line((S * 0.62, S * 0.21, S * 0.62, S * 0.34), fill=fg, width=lw)
    elif kind == "citacoes":
        # Aspas geométricas (citação)
        for ox in (0.31, 0.55):
            d.ellipse((S * ox, S * 0.32, S * (ox + 0.14), S * 0.48), fill=fg)
            d.arc((S * (ox - 0.02), S * 0.36, S * (ox + 0.14), S * 0.66),
                  start=-10, end=105, fill=fg, width=lw)
    else:
        # Gráfico de barras ascendentes (média)
        bars = [(0.27, 0.58), (0.44, 0.43), (0.61, 0.28)]
        bw = S * 0.11
        for bx, top in bars:
            d.rounded_rectangle((S * bx, S * top, S * bx + bw, S * 0.75),
                                radius=int(S * 0.03), fill=fg)

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return pil_to_tk(img)


def make_theme_icon_modern(dark_mode: bool, size: int = 20):
    """Ícone circular limpo de sol (modo escuro) ou lua crescente (modo claro)."""
    if not _HAS_PIL:
        return None
    s = 4
    S = size * s
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = cy = S / 2.0
    if dark_mode:
        fg = (253, 224, 71, 255)
        r = S * 0.21
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fg)
        lw = max(2, int(S * 0.075))
        for i in range(8):
            ang = i * (math.pi / 4.0)
            x1 = cx + math.cos(ang) * S * 0.32
            y1 = cy + math.sin(ang) * S * 0.32
            x2 = cx + math.cos(ang) * S * 0.44
            y2 = cy + math.sin(ang) * S * 0.44
            d.line((x1, y1, x2, y2), fill=fg, width=lw)
            cap = lw / 2.0
            d.ellipse((x1 - cap, y1 - cap, x1 + cap, y1 + cap), fill=fg)
            d.ellipse((x2 - cap, y2 - cap, x2 + cap, y2 + cap), fill=fg)
    else:
        fg = (248, 250, 252, 255)
        mask = Image.new("L", (S, S), 0)
        md = ImageDraw.Draw(mask)
        re = S * 0.35
        md.ellipse((cx - re, cy - re, cx + re, cy + re), fill=255)
        rc = S * 0.30
        md.ellipse((cx + S * 0.16 - rc, cy - S * 0.12 - rc,
                    cx + S * 0.16 + rc, cy - S * 0.12 + rc), fill=0)
        img.paste(Image.new("RGBA", (S, S), fg), (0, 0), mask)
    return pil_to_tk(img.resize((size, size), Image.Resampling.LANCZOS))


def make_badge_pill(text_color: str, bg_color: str, width: int, height: int, radius: int | None = None):
    return rounded_surface(width, height, radius if radius is not None else height // 2, fill=bg_color)


class ThemeAssetCache:
    """Mantém referências vivas de PhotoImage criadas para os estilos ttk."""
    def __init__(self):
        self._items = []

    def clear(self):
        self._items.clear()

    def keep(self, img):
        if img is not None:
            self._items.append(img)
        return img


def configure_modern_ttk(style, palette: dict, dark: bool, fonts: dict, cache: ThemeAssetCache):
    """Aplica o visual Editorial Clean (9-slice arredondado, abas underline, scrollbars finas)."""
    cache.clear()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    painel = palette["painel"]
    card = palette["card"]
    texto = palette["texto"]
    suave = palette["texto_suave"]
    primaria = palette["primaria"]
    primaria_esc = palette["primaria_escuro"]
    grade = palette["grade"]
    ui = fonts["ui"]
    ui_med = fonts["ui_medium"]

    hover_neutral = _blend(card, primaria, 0.10 if dark else 0.06)
    press_neutral = _blend(card, primaria, 0.18 if dark else 0.12)
    input_bg = _blend(painel, card, 0.35) if dark else "#F8FAFC"
    border_soft = grade
    tab_hover = _blend(painel, primaria, 0.10 if dark else 0.06)
    danger_bg = "#DC2626"
    danger_hover = "#B91C1C"
    danger_press = "#991B1B"
    sec_hover = _blend(card, primaria, 0.16 if dark else 0.08)
    sec_press = _blend(card, primaria, 0.24 if dark else 0.14)
    mini_bg = _blend(card, primaria, 0.12 if dark else 0.07)
    mini_hover = _blend(card, primaria, 0.22 if dark else 0.14)

    # Helper para criar elementos 9-slice sem colidir com re-chamadas (troca de tema)
    def _ensure_img_element(elem_name: str, spec, **kwargs):
        # Como Tkinter não permite sobrescrever element_create no mesmo tema,
        # recriamos via tema derivado ou nome versionado.
        style.element_create(elem_name, "image", *spec, **kwargs)

    # Cria um tema filho único por versão para permitir troca de claro/escuro com 9-slice real
    seq = getattr(cache, "_seq", 0) + 1
    cache._seq = seq
    tname = f"sv_clean_{seq}"
    try:
        style.theme_create(tname, parent="clam")
        style.theme_use(tname)
    except Exception:
        style.theme_use("clam")
        return

    # Botão neutro (arredondado, borda fina)
    bn = cache.keep(rounded_surface(32, 30, 8, card, border_soft, 1.0, card))
    bh = cache.keep(rounded_surface(32, 30, 8, hover_neutral, _blend(border_soft, primaria, 0.45), 1.0, card))
    bp = cache.keep(rounded_surface(32, 30, 8, press_neutral, primaria, 1.0, card))
    bd = cache.keep(rounded_surface(32, 30, 8, painel, border_soft, 1.0, card))
    _ensure_img_element(
        f"sv{seq}.btn",
        (bn, ("disabled", bd), ("pressed", bp), ("active", bh)),
        border=10, padding=(10, 5), sticky="nsew",
    )
    style.layout("TButton", [(f"sv{seq}.btn", {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Botão primário (azul vibrante arredondado)
    pn = cache.keep(rounded_surface(32, 34, 8, primaria, None, 0, card))
    ph = cache.keep(rounded_surface(32, 34, 8, primaria_esc, None, 0, card))
    pp = cache.keep(rounded_surface(32, 34, 8, _blend(primaria_esc, "#000000", 0.14), None, 0, card))
    pd = cache.keep(rounded_surface(32, 34, 8, _blend(card, grade, 0.7), None, 0, card))
    _ensure_img_element(
        f"sv{seq}.btnp",
        (pn, ("disabled", pd), ("pressed", pp), ("active", ph)),
        border=10, padding=(12, 7), sticky="nsew",
    )
    style.layout("Primary.TButton", [(f"sv{seq}.btnp", {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Botão secundário (outline azul suave arredondado)
    sn = cache.keep(rounded_surface(32, 32, 8, card, primaria, 1.2, card))
    sh = cache.keep(rounded_surface(32, 32, 8, sec_hover, primaria, 1.2, card))
    sp = cache.keep(rounded_surface(32, 32, 8, sec_press, primaria_esc, 1.2, card))
    _ensure_img_element(
        f"sv{seq}.btns",
        (sn, ("disabled", bd), ("pressed", sp), ("active", sh)),
        border=10, padding=(10, 6), sticky="nsew",
    )
    style.layout("Secondary.TButton", [(f"sv{seq}.btns", {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Botão perigo (Excluir selecionadas)
    dn = cache.keep(rounded_surface(32, 30, 8, danger_bg, None, 0, painel))
    dh = cache.keep(rounded_surface(32, 30, 8, danger_hover, None, 0, painel))
    dp = cache.keep(rounded_surface(32, 30, 8, danger_press, None, 0, painel))
    dd = cache.keep(rounded_surface(32, 30, 8, _blend(painel, grade, 0.55), border_soft, 1.0, painel))
    _ensure_img_element(
        f"sv{seq}.btnd",
        (dn, ("disabled", dd), ("pressed", dp), ("active", dh)),
        border=10, padding=(11, 5), sticky="nsew",
    )
    style.layout("Danger.TButton", [(f"sv{seq}.btnd", {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Mini botão discreto (Editar em cada campo da aba Referências)
    mn = cache.keep(rounded_surface(24, 22, 6, mini_bg, None, 0, input_bg))
    mh = cache.keep(rounded_surface(24, 22, 6, mini_hover, _blend(primaria, card, 0.35), 0.9, input_bg))
    md = cache.keep(rounded_surface(24, 22, 6, input_bg, border_soft, 0.8, input_bg))
    _ensure_img_element(
        f"sv{seq}.btnm",
        (mn, ("disabled", md), ("active", mh), ("pressed", mh)),
        border=7, padding=(7, 2), sticky="nsew",
    )
    style.layout("Mini.TButton", [(f"sv{seq}.btnm", {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Botão de barra de ferramentas sobre fundo painel
    tn = cache.keep(rounded_surface(32, 30, 8, card, border_soft, 1.0, painel))
    th = cache.keep(rounded_surface(32, 30, 8, hover_neutral, _blend(border_soft, primaria, 0.45), 1.0, painel))
    tp = cache.keep(rounded_surface(32, 30, 8, press_neutral, primaria, 1.0, painel))
    _ensure_img_element(
        f"sv{seq}.btntb",
        (tn, ("disabled", dd), ("pressed", tp), ("active", th)),
        border=10, padding=(10, 5), sticky="nsew",
    )
    style.layout("Toolbar.TButton", [(f"sv{seq}.btntb", {"sticky": "nsew", "children": [
        ("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Abas modernas em estilo underline
    tab_norm = cache.keep(rounded_tab_surface(40, 36, painel, underline=None, border_bottom=border_soft))
    tab_hov = cache.keep(rounded_tab_surface(40, 36, tab_hover, underline=None, border_bottom=border_soft))
    tab_sel = cache.keep(rounded_tab_surface(40, 36, card, underline=primaria, underline_h=3, border_bottom=border_soft))
    _ensure_img_element(
        f"sv{seq}.tab",
        (tab_norm, ("selected", tab_sel), ("active", tab_hov)),
        border=(8, 4, 8, 8), padding=(14, 7, 14, 8), sticky="nsew",
    )
    style.layout("TNotebook.Tab", [(f"sv{seq}.tab", {"sticky": "nsew", "children": [
        ("Notebook.padding", {"sticky": "nsew", "children": [
            ("Notebook.label", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Entry arredondado limpo
    en = cache.keep(rounded_surface(32, 30, 7, input_bg, border_soft, 1.0, card))
    ef = cache.keep(rounded_surface(32, 30, 7, card, primaria, 1.4, card))
    ed = cache.keep(rounded_surface(32, 30, 7, painel, border_soft, 1.0, card))
    _ensure_img_element(
        f"sv{seq}.entry",
        (en, ("disabled", ed), ("focus", ef)),
        border=8, padding=(8, 4), sticky="nsew",
    )
    style.layout("TEntry", [(f"sv{seq}.entry", {"sticky": "nsew", "children": [
        ("Entry.padding", {"sticky": "nsew", "children": [
            ("Entry.textarea", {"sticky": "nsew"}),
        ]}),
    ]})])

    # Scrollbars finas em cápsula (sem trilho pesado nem setas antigas)
    thumb_c = _blend(grade, suave, 0.35 if dark else 0.42)
    thumb_h = _blend(primaria, suave, 0.35)
    v_norm = cache.keep(rounded_scrollbar_thumb(10, 26, thumb_c, painel, vertical=True))
    v_hov = cache.keep(rounded_scrollbar_thumb(10, 26, thumb_h, painel, vertical=True))
    _ensure_img_element(
        f"sv{seq}.vthumb",
        (v_norm, ("active", v_hov), ("pressed", v_hov)),
        border=(0, 8, 0, 8), sticky="ns",
    )
    style.layout("Vertical.TScrollbar", [
        ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            (f"sv{seq}.vthumb", {"expand": "1", "sticky": "ns"}),
        ]}),
    ])

    h_norm = cache.keep(rounded_scrollbar_thumb(26, 10, thumb_c, painel, vertical=False))
    h_hov = cache.keep(rounded_scrollbar_thumb(26, 10, thumb_h, painel, vertical=False))
    _ensure_img_element(
        f"sv{seq}.hthumb",
        (h_norm, ("active", h_hov), ("pressed", h_hov)),
        border=(8, 0, 8, 0), sticky="ew",
    )
    style.layout("Horizontal.TScrollbar", [
        ("Horizontal.Scrollbar.trough", {"sticky": "ew", "children": [
            (f"sv{seq}.hthumb", {"expand": "1", "sticky": "ew"}),
        ]}),
    ])

    # Configurações tipográficas e cromáticas
    style.configure("TFrame", background=painel)
    style.configure("Card.TFrame", background=card)
    style.configure("TLabel", background=painel, foreground=texto, font=(ui, 9))
    style.configure("Card.TLabel", background=card, foreground=texto, font=(ui, 9))
    style.configure("CardMuted.TLabel", background=card, foreground=suave, font=(ui, 8))
    style.configure("Secao.TLabel", background=card, foreground=texto, font=(fonts["title_semi"], 10))
    style.configure("Status.TLabel", background=painel, foreground=suave, font=(ui, 8))

    style.configure("TCheckbutton", background=card, foreground=texto, font=(ui, 9))
    style.map("TCheckbutton",
              background=[("active", card)],
              foreground=[("disabled", suave), ("active", texto)])

    style.configure("TCombobox", font=(ui, 9), fieldbackground=input_bg,
                    background=card, foreground=texto, arrowcolor=suave,
                    bordercolor=border_soft, padding=(6, 4))
    style.map("TCombobox",
              fieldbackground=[("readonly", input_bg), ("disabled", painel)],
              foreground=[("readonly", texto), ("disabled", suave)],
              bordercolor=[("focus", primaria)],
              selectbackground=[("readonly", input_bg)],
              selectforeground=[("readonly", texto)])

    style.configure("TButton", font=(ui_med, 9), foreground=texto, background=card)
    style.map("TButton", foreground=[("disabled", suave), ("active", texto)])

    style.configure("Toolbar.TButton", font=(ui_med, 9), foreground=texto, background=painel)
    style.map("Toolbar.TButton", foreground=[("disabled", suave), ("active", texto)])

    style.configure("Secondary.TButton", font=(ui_med, 9), foreground=primaria, background=card)
    style.map("Secondary.TButton", foreground=[("disabled", suave), ("active", primaria_esc)])

    style.configure("Primary.TButton", font=(ui_med, 9), foreground="#FFFFFF", background=primaria)
    style.map("Primary.TButton", foreground=[("disabled", suave), ("active", "#FFFFFF")])

    style.configure("Danger.TButton", font=(ui_med, 9), foreground="#FFFFFF", background=danger_bg)
    style.map("Danger.TButton", foreground=[("disabled", suave), ("active", "#FFFFFF")])

    style.configure("Mini.TButton", font=(ui_med, 8), foreground=primaria, background=input_bg)
    style.map("Mini.TButton", foreground=[("disabled", suave), ("active", primaria_esc)])

    style.configure("TNotebook", background=painel, borderwidth=0, tabmargins=(2, 0, 2, 0))
    style.configure("TNotebook.Tab", font=(ui_med, 9), foreground=suave, background=painel)
    style.map("TNotebook.Tab",
              foreground=[("selected", primaria), ("active", texto)])

    style.configure("Treeview", font=(ui, 9), rowheight=32,
                    background=card, fieldbackground=card,
                    foreground=texto, bordercolor=border_soft, borderwidth=0)
    style.configure("Treeview.Heading", font=(ui_med, 9),
                    background=input_bg, foreground=suave,
                    bordercolor=border_soft, relief="flat", padding=(8, 8))
    style.map("Treeview.Heading",
              background=[("active", hover_neutral)],
              foreground=[("active", texto)])
    style.map("Treeview",
              background=[("selected", _blend(card, primaria, 0.22 if dark else 0.14))],
              foreground=[("selected", texto)])

    style.configure("Vertical.TScrollbar", background=painel, troughcolor=painel,
                    bordercolor=painel, relief="flat", borderwidth=0, width=10)
    style.configure("Horizontal.TScrollbar", background=painel, troughcolor=painel,
                    bordercolor=painel, relief="flat", borderwidth=0, width=10)
    style.configure("TPanedwindow", background=painel)
    style.configure("Sash", sashthickness=5, gripcount=0, background=painel)
