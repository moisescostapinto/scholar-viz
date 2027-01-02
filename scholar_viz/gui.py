"""Interface gráfica moderna do Scholar Viz (Tkinter + ttk).

Todo o resultado aparece dentro da própria janela: cartões KPI, gráficos em
alta nitidez, rede de coautoria interativa e tabela ordenável de referências.
O navegador não é utilizado (exceto ao abrir o manual no menu Ajuda).

Recursos:
- Cabeçalho com gradiente oficial Scholar Viz, símbolo vetorial e alternância
  de tema claro/escuro sem perder a aba ativa nem a rolagem
- Barra lateral agrupada em 3 cartões (Fonte, Saída e Filtros) com rolagem
  global pelo mouse e contador de filtros ativos
- 5 cartões KPI com destaque âmbar para Citações
- Aba Rede interativa com destaque de vizinhos no hover, anel de foco nos
  clusters expandidos, legenda e botão Recolher todos
- Tabela de referências com ordenação clicável por coluna
- Exportação de referências formatadas (ABNT, APA, Chicago, IEEE)
"""
import io
import math
import os
import subprocess
import sys
import tempfile
import threading
import unicodedata
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .citations import NOMES_FORMATOS, formatar_referencias
from .filters import aplicar_filtros, anos_disponiveis, venues_disponiveis
from .network_view import NetworkCanvas
from .parsers import load_references
from .report import generate_report
from .visualize import (CHART_BUILDERS, compute_stats, cor,
                        export_charts_png, set_dark_mode)

import matplotlib.pyplot as plt  # backend Agg já definido pelo visualize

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

FONTE_TITULO = "Plus Jakarta Sans" if sys.platform != "win32" else "Segoe UI"
FONTE = "DM Sans" if sys.platform != "win32" else "Segoe UI"


def _asset_path(*parts: str) -> str:
    """Resolve caminhos de assets tanto em desenvolvimento quanto no PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", *parts)


def _norm_sort(texto: str) -> str:
    decomposed = unicodedata.normalize("NFKD", texto or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def _pil_to_photoimage(img):
    """Converte PIL.Image em PhotoImage sem depender obrigatoriamente de ImageTk."""
    if _HAS_IMAGETK:
        return ImageTk.PhotoImage(img)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return tk.PhotoImage(data=buf.getvalue())


def _hex_to_rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


class ScholarVizApp(tk.Tk):
    def __init__(self):
        # className/appname corrigem o WM_CLASS do Tkinter no Linux.
        super().__init__(className="Scholarviz")
        self.tk.call("tk", "appname", "Scholar Viz")
        self.title(f"Scholar Viz v{__version__} (Beta)")
        self.geometry("1240x820")
        self.minsize(1100, 640)

        self.escuro = False
        self._window_icon_ref = None
        self._header_logo_ref = None
        self._empty_logo_ref = None
        self._header_bg_ref = None
        self._tema_icon_light = None
        self._tema_icon_dark = None
        self._tema_tooltip = None

        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.png_dir = tk.StringVar()
        self.export_png = tk.BooleanVar(value=False)

        # Filtros
        self.f_titulo = tk.StringVar()
        self.f_autor = tk.StringVar()
        self.f_instituicao = tk.StringVar()
        self.f_ano = tk.StringVar(value="Todos")
        self.f_venue = tk.StringVar(value="Todos")

        self._refs = []              # biblioteca carregada (completa)
        self._filtradas_atuais = []  # subconjunto exibido na janela
        self._filtro_seq = 0         # controle de resultados obsoletos
        self._filtro_job = None      # debounce da digitação
        self._info_export = ""

        # Estado de ordenação da tabela
        self._sort_col = "ano"
        self._sort_rev = True

        self._chart_images = []  # mantém as PhotoImage vivas
        self._temp_dir = tempfile.mkdtemp(prefix="scholar-viz-")
        self._stats_labels = {}
        self._kpi_cards = []
        self._sidebar_cards = []
        self._tk_labels = []
        self._chart_cards = []
        self._format_chips = []
        self._col_titles = {
            "titulo": "Título",
            "autores": "Autores",
            "ano": "Ano",
            "local": "Local",
            "citacoes": "Citações",
        }

        self._definir_icone_janela()
        self._configurar_estilo()
        self._construir_interface()
        self._mostrar_estado_inicial()

    # ------------------------------------------------------------ ícone janela
    def _definir_icone_janela(self):
        try:
            if sys.platform == "win32":
                ico = _asset_path("icons", "scholar-viz.ico")
                if os.path.exists(ico):
                    self.iconbitmap(ico)
                    return
            png = _asset_path("icons", "scholar-viz.png")
            if os.path.exists(png):
                self._window_icon_ref = tk.PhotoImage(file=png)
                self.iconphoto(True, self._window_icon_ref)
        except tk.TclError:
            pass

    def _carregar_png_redimensionado(self, path: str, size: int):
        if not os.path.exists(path):
            return None
        try:
            if _HAS_PIL:
                im = Image.open(path).convert("RGBA")
                im = im.resize((size, size), Image.Resampling.LANCZOS)
                return _pil_to_photoimage(im)
            photo = tk.PhotoImage(file=path)
            if photo.width() > size * 1.5:
                fator = max(1, round(photo.width() / size))
                photo = photo.subsample(fator, fator)
            return photo
        except (tk.TclError, OSError):
            return None

    # ------------------------------------------------------------------ estilo
    def _configurar_estilo(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        painel = cor("painel")
        card = cor("card")
        texto = cor("texto")
        suave = cor("texto_suave")
        primaria = cor("primaria")
        primaria_esc = cor("primaria_escuro")
        grade = cor("grade")

        self.configure(bg=painel)
        # Lista suspensa do Combobox acompanha o tema ativo
        self.option_add("*TCombobox*Listbox.background", card)
        self.option_add("*TCombobox*Listbox.foreground", texto)
        self.option_add("*TCombobox*Listbox.selectBackground", primaria)
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

        style.configure("TFrame", background=painel)
        style.configure("Card.TFrame", background=card)
        style.configure("TLabel", background=painel, foreground=texto, font=(FONTE, 10))
        style.configure("Card.TLabel", background=card, foreground=texto, font=(FONTE, 10))
        style.configure("CardMuted.TLabel", background=card, foreground=suave, font=(FONTE, 8))
        style.configure("Secao.TLabel", background=card, foreground=texto, font=(FONTE, 10, "bold"))
        style.configure("Status.TLabel", background=painel, foreground=suave, font=(FONTE, 9))

        style.configure("TCheckbutton", background=card, foreground=texto, font=(FONTE, 9))
        style.map("TCheckbutton",
                  background=[("active", card)],
                  foreground=[("disabled", suave), ("active", texto)])

        style.configure("TEntry", font=(FONTE, 10), fieldbackground=painel,
                        foreground=texto, bordercolor=grade, lightcolor=grade,
                        darkcolor=grade, insertcolor=texto, padding=4)
        style.map("TEntry",
                  fieldbackground=[("disabled", card)],
                  foreground=[("disabled", suave)],
                  bordercolor=[("focus", primaria)])

        style.configure("TCombobox", font=(FONTE, 10), fieldbackground=painel,
                        background=grade, foreground=texto, arrowcolor=texto,
                        bordercolor=grade, padding=4)
        style.map("TCombobox",
                  fieldbackground=[("readonly", painel), ("disabled", card)],
                  foreground=[("readonly", texto), ("disabled", suave)],
                  selectbackground=[("readonly", painel)],
                  selectforeground=[("readonly", texto)])

        style.configure("TButton", font=(FONTE, 9), background=painel,
                        foreground=texto, bordercolor=grade, padding=(10, 6))
        style.map("TButton",
                  background=[("active", grade), ("disabled", card)],
                  foreground=[("disabled", suave)])

        style.configure("Secondary.TButton", font=(FONTE, 9, "bold"),
                        background=card, foreground=primaria, bordercolor=primaria,
                        padding=(10, 8))
        style.map("Secondary.TButton",
                  background=[("active", grade), ("pressed", grade)],
                  foreground=[("active", primaria_esc)])

        style.configure("Primary.TButton", background=primaria, foreground="#FFFFFF",
                        bordercolor=primaria, font=(FONTE, 10, "bold"), padding=(12, 9))
        style.map("Primary.TButton",
                  background=[("active", primaria_esc), ("pressed", primaria_esc)],
                  foreground=[("active", "#FFFFFF")])

        style.configure("TNotebook", background=painel, borderwidth=0)
        style.configure("TNotebook.Tab", font=(FONTE, 10, "bold"),
                        background=painel, foreground=suave, padding=[16, 9],
                        bordercolor=grade)
        style.map("TNotebook.Tab",
                  background=[("selected", card), ("active", grade)],
                  foreground=[("selected", primaria), ("active", texto)])

        style.configure("Treeview", font=(FONTE, 9), rowheight=29,
                        background=card, fieldbackground=card,
                        foreground=texto, bordercolor=grade)
        style.configure("Treeview.Heading", font=(FONTE, 9, "bold"),
                        background=painel, foreground=texto,
                        bordercolor=grade, relief="flat", padding=(8, 7))
        style.map("Treeview.Heading",
                  background=[("active", grade)])
        style.map("Treeview",
                  background=[("selected", primaria)],
                  foreground=[("selected", "#FFFFFF")])

        style.configure("Vertical.TScrollbar", background=grade, troughcolor=painel,
                        bordercolor=painel, arrowcolor=suave)
        style.configure("Horizontal.TScrollbar", background=grade, troughcolor=painel,
                        bordercolor=painel, arrowcolor=suave)

    # -------------------------------------------------------------- interface
    def _construir_interface(self):
        self._construir_header()

        body = ttk.Frame(self)
        body.pack(side="top", fill="both", expand=True)
        self._construir_sidebar(body)

        main = ttk.Frame(body)
        main.pack(side="left", fill="both", expand=True, padx=(10, 14), pady=12)
        self._construir_area_principal(main)
        self._construir_menu()
        self.bind("<Control-n>", lambda e: self._nova_janela())

    def _criar_icone_tema(self, modo_escuro: bool, size: int = 22):
        """Gera ícones vetoriais nítidos (lua/sol) via PIL com supersampling."""
        if not _HAS_PIL:
            return None
        scale = 4
        s = size * scale
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        cx = cy = s / 2.0

        if modo_escuro:
            # Sol (quando em modo escuro, clicar volta ao modo claro)
            cor_sol = (253, 224, 71, 255)  # âmbar claro #FDE047
            r = s * 0.22
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=cor_sol)
            r_in = s * 0.31
            r_out = s * 0.44
            esp = max(2, int(s * 0.068))
            for i in range(8):
                ang = i * (math.pi / 4.0)
                x1 = cx + math.cos(ang) * r_in
                y1 = cy + math.sin(ang) * r_in
                x2 = cx + math.cos(ang) * r_out
                y2 = cy + math.sin(ang) * r_out
                d.line((x1, y1, x2, y2), fill=cor_sol, width=esp)
                cap = esp / 2.0
                d.ellipse((x1 - cap, y1 - cap, x1 + cap, y1 + cap), fill=cor_sol)
                d.ellipse((x2 - cap, y2 - cap, x2 + cap, y2 + cap), fill=cor_sol)
        else:
            # Lua crescente (quando em modo claro, clicar ativa o modo escuro)
            cor_lua = (248, 250, 252, 255)  # branco gelo #F8FAFC
            mask = Image.new("L", (s, s), 0)
            md = ImageDraw.Draw(mask)
            r_ext = s * 0.36
            md.ellipse((cx - r_ext, cy - r_ext, cx + r_ext, cy + r_ext), fill=255)
            # Recorte deslocado para formar a lua crescente
            r_cut = s * 0.31
            ox = cx + s * 0.17
            oy = cy - s * 0.13
            md.ellipse((ox - r_cut, oy - r_cut, ox + r_cut, oy + r_cut), fill=0)
            camada = Image.new("RGBA", (s, s), cor_lua)
            img.paste(camada, (0, 0), mask)

        img = img.resize((size, size), Image.Resampling.LANCZOS)
        return _pil_to_photoimage(img)

    def _atualizar_botao_tema(self):
        icon = self._tema_icon_dark if self.escuro else self._tema_icon_light
        if icon is not None:
            self.btn_tema.config(image=icon, text="", width=40, height=40)
        else:
            self.btn_tema.config(image="", text="☀" if self.escuro else "☾",
                                 font=(FONTE, 13, "bold"), width=3, height=1)

    def _mostrar_tooltip_tema(self, _event=None):
        self._esconder_tooltip_tema()
        texto = "Mudar para modo claro" if self.escuro else "Mudar para modo escuro"
        tip = tk.Toplevel(self)
        tip.wm_overrideredirect(True)
        tip.attributes("-topmost", True)
        lbl = tk.Label(
            tip, text=texto, bg="#0F172A", fg="#F8FAFC",
            font=(FONTE, 8, "bold"), padx=8, pady=4,
            relief="solid", bd=1, highlightbackground="#60A5FA"
        )
        lbl.pack()
        tip.update_idletasks()
        bx = self.btn_tema.winfo_rootx() + self.btn_tema.winfo_width() - tip.winfo_reqwidth()
        by = self.btn_tema.winfo_rooty() + self.btn_tema.winfo_height() + 6
        tip.wm_geometry(f"+{bx}+{by}")
        self._tema_tooltip = tip

    def _esconder_tooltip_tema(self, _event=None):
        if self._tema_tooltip is not None:
            try:
                self._tema_tooltip.destroy()
            except tk.TclError:
                pass
            self._tema_tooltip = None

    def _retangulo_arredondado_canvas(self, canvas, x1, y1, x2, y2, r=8, **kwargs):
        pts = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return canvas.create_polygon(pts, smooth=True, **kwargs)

    def _construir_header(self):
        self.header_canvas = tk.Canvas(
            self, height=86, highlightthickness=0, bd=0, bg=cor("cabecalho_inicio")
        )
        self.header_canvas.pack(side="top", fill="x")
        self._header_logo_ref = self._carregar_png_redimensionado(
            _asset_path("brand", "scholar-viz-simbolo-branco.png"), 44
        )
        self._tema_icon_light = self._criar_icone_tema(modo_escuro=False, size=22)
        self._tema_icon_dark = self._criar_icone_tema(modo_escuro=True, size=22)
        self.btn_tema = tk.Button(
            self.header_canvas,
            command=self.alternar_tema,
            bg="#1E3A8A",
            fg="#FFFFFF",
            activebackground="#2563EB",
            activeforeground="#FFFFFF",
            highlightbackground="#93C5FD",
            highlightthickness=1,
            relief="flat",
            bd=0,
            padx=0,
            pady=0,
            cursor="hand2",
        )
        self._atualizar_botao_tema()
        self.btn_tema.bind("<Enter>", self._mostrar_tooltip_tema)
        self.btn_tema.bind("<Leave>", self._esconder_tooltip_tema)
        self.btn_tema.bind("<ButtonPress>", self._esconder_tooltip_tema)
        self.header_canvas.bind("<Configure>", self._desenhar_header)

    def _desenhar_header(self, event=None):
        c = self.header_canvas
        w = max(event.width if event else c.winfo_width(), 900)
        h = 86
        c.delete("all")

        # Gradiente horizontal oficial Cobalto -> Índigo
        if _HAS_PIL:
            r1, g1, b1 = _hex_to_rgb(cor("cabecalho_inicio"))
            r2, g2, b2 = _hex_to_rgb(cor("cabecalho_fim"))
            grad = Image.new("RGB", (w, h))
            draw = ImageDraw.Draw(grad)
            denom = max(w - 1, 1)
            for x in range(w):
                t = x / denom
                r = int(r1 + (r2 - r1) * t)
                g = int(g1 + (g2 - g1) * t)
                b = int(b1 + (b2 - b1) * t)
                draw.line([(x, 0), (x, h)], fill=(r, g, b))
            self._header_bg_ref = _pil_to_photoimage(grad)
            c.create_image(0, 0, anchor="nw", image=self._header_bg_ref)
        else:
            c.configure(bg=cor("cabecalho_inicio"))

        tx = 20
        if self._header_logo_ref is not None:
            c.create_image(20, h // 2, anchor="w", image=self._header_logo_ref)
            tx = 74

        t1 = c.create_text(tx, 25, anchor="w", text="Scholar", fill="#FFFFFF",
                           font=(FONTE_TITULO, 19, "bold"))
        bbox = c.bbox(t1)
        x_viz = (bbox[2] + 5) if bbox else (tx + 96)
        t2 = c.create_text(x_viz, 25, anchor="w", text="Viz", fill="#BAE6FD",
                           font=(FONTE_TITULO, 19))
        b2 = c.bbox(t2)
        px = (b2[2] + 12) if b2 else (x_viz + 48)
        pill_txt = f"BETA · v{__version__}"
        pt = c.create_text(px + 9, 25, anchor="w", text=pill_txt, fill="#E0E7FF",
                           font=(FONTE, 8, "bold"))
        pb = c.bbox(pt)
        if pb:
            pr = self._retangulo_arredondado_canvas(
                c, pb[0] - 8, pb[1] - 3, pb[2] + 8, pb[3] + 3, r=6,
                fill="#312E81", outline="#93C5FD", width=1
            )
            c.tag_lower(pr, pt)

        # Lema com marcador azul escuro para leitura nítida
        lema = c.create_text(
            tx + 10, 60, anchor="w",
            text="Visualizações bibliográficas, coautoria e citações offline",
            fill="#FFFFFF", font=(FONTE, 9, "bold")
        )
        lb = c.bbox(lema)
        if lb:
            marcador = self._retangulo_arredondado_canvas(
                c, lb[0] - 10, lb[1] - 4, lb[2] + 10, lb[3] + 4, r=7,
                fill="#0F296E", outline="#60A5FA", width=1
            )
            c.tag_lower(marcador, lema)

        c.create_window(w - 20, h // 2, anchor="e", window=self.btn_tema)

    # ------------------------------------------------------------------ menu
    def _construir_menu(self):
        menubar = tk.Menu(self, bg=cor("card"), fg=cor("texto"))
        menu_arquivo = tk.Menu(menubar, tearoff=0, bg=cor("card"), fg=cor("texto"))
        menu_arquivo.add_command(label="Nova aba", accelerator="Ctrl+N",
                                 command=self._nova_janela)
        menu_arquivo.add_separator()
        menu_arquivo.add_command(label="Sair", command=self.destroy)
        menubar.add_cascade(label="Arquivo", menu=menu_arquivo)

        menu_ajuda = tk.Menu(menubar, tearoff=0, bg=cor("card"), fg=cor("texto"))
        menu_ajuda.add_command(label="Manual", command=self._abrir_manual)
        menu_ajuda.add_command(label="Sobre", command=self._mostrar_sobre)
        menubar.add_cascade(label="Ajuda", menu=menu_ajuda)
        self.config(menu=menubar)

    def _nova_janela(self):
        """Abre uma nova janela do Scholar Viz para uma nova análise."""
        if getattr(sys, "frozen", False):
            subprocess.Popen([sys.executable])
        else:
            subprocess.Popen([sys.executable, os.path.abspath(sys.argv[0])])

    def _abrir_manual(self):
        webbrowser.open("https://github.com/moisescostapinto/scholar-viz#readme")

    def _mostrar_sobre(self):
        messagebox.showinfo(
            "Sobre o Scholar Viz",
            f"Scholar Viz: Versão Beta\nVersão {__version__}\n\n"
            "Visualizações para bibliotecas de referências "
            "(Google Acadêmico, Zotero e Mendeley).\n\n"
            "Contribuído por: Moisés Costa Pinto (@moisescostapinto)\n"
            "Licença: MIT",
            parent=self)

    def _aplicar_tema(self):
        """Reaplica cores claro/escuro preservando aba ativa, scroll e filtros."""
        self._configurar_estilo()
        self._atualizar_botao_tema()
        self._esconder_tooltip_tema()
        self._desenhar_header()
        self.sidebar_canvas.configure(bg=cor("painel"))
        self.canvas_graficos.configure(bg=cor("painel"))
        self.graficos_inner.configure(bg=cor("painel"))
        self.tree.tag_configure("par", background=cor("painel"))

        for card_frame in self._sidebar_cards:
            card_frame.configure(bg=cor("card"), highlightbackground=cor("grade"))
        for kpi_box, _accent_key, num_lbl, rot_lbl in self._kpi_cards:
            kpi_box.configure(bg=cor("card"), highlightbackground=cor("grade"))
            num_lbl.configure(bg=cor("card"), fg=cor(_accent_key))
            rot_lbl.configure(bg=cor("card"), fg=cor("texto_suave"))
        for gcard, gcab, glbl in self._chart_cards:
            gcard.configure(bg=cor("card"), highlightbackground=cor("grade"))
            gcab.configure(bg=cor("card"))
            glbl.configure(bg=cor("card"), fg=cor("texto"))

        self._construir_menu()
        self.network_view.aplicar_tema()

        if self._refs:
            self._refrescar()
        else:
            self._mostrar_estado_inicial()

    def alternar_tema(self):
        """Alterna claro/escuro in-place sem destruir os widgets."""
        self.escuro = not self.escuro
        set_dark_mode(self.escuro)
        self._filtro_seq += 1  # invalida atualizações pendentes
        self._aplicar_tema()

    # ------------------------------------------------------- barra lateral
    def _novo_card_sidebar(self, parent, titulo: str, badge_var=None):
        box = tk.Frame(parent, bg=cor("card"), highlightbackground=cor("grade"),
                       highlightthickness=1, bd=0)
        box.pack(fill="x", padx=(2, 6), pady=(0, 10))
        self._sidebar_cards.append(box)
        topo = ttk.Frame(box, style="Card.TFrame")
        topo.pack(fill="x", padx=12, pady=(10, 6))
        ttk.Label(topo, text=titulo, style="Secao.TLabel").pack(side="left")
        if badge_var is not None:
            ttk.Label(topo, textvariable=badge_var, style="CardMuted.TLabel").pack(side="right")
        corpo = ttk.Frame(box, style="Card.TFrame")
        corpo.pack(fill="x", padx=12, pady=(0, 12))
        return corpo

    def _construir_sidebar(self, parent):
        # Sidebar rolável: em janelas baixas nenhum controle fica cortado
        container = ttk.Frame(parent, width=304)
        container.pack(side="left", fill="y", padx=(12, 0), pady=12)
        container.pack_propagate(False)
        canvas = tk.Canvas(container, bg=cor("painel"), highlightthickness=0)
        scroll = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.sidebar_canvas = canvas

        inner = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(item, width=e.width))

        # Bloco 1: Fonte de dados
        c1 = self._novo_card_sidebar(inner, "1. Fonte de dados")
        ttk.Label(c1, text="Arquivo (.bib, .ris, .csv, .txt, .xlsx)",
                  style="CardMuted.TLabel").pack(anchor="w")
        ttk.Entry(c1, textvariable=self.input_path).pack(fill="x", pady=(3, 6))
        ttk.Button(c1, text="Procurar arquivo…", command=self._choose_input).pack(fill="x")

        # Bloco 2: Saída e exportações
        c2 = self._novo_card_sidebar(inner, "2. Saída e exportações")
        ttk.Label(c2, text="Relatório HTML (salvo em disco)",
                  style="CardMuted.TLabel").pack(anchor="w")
        ttk.Entry(c2, textvariable=self.output_path).pack(fill="x", pady=(3, 6))
        ttk.Button(c2, text="Escolher destino…", command=self._choose_output).pack(
            fill="x", pady=(0, 8))
        ttk.Checkbutton(c2, text="Exportar gráficos em PNG",
                        variable=self.export_png, command=self._toggle_png_dir).pack(anchor="w")
        self.png_entry = ttk.Entry(c2, textvariable=self.png_dir, state="disabled")
        self.png_entry.pack(fill="x", pady=(4, 5))
        self.png_button = ttk.Button(c2, text="Escolher pasta…",
                                     command=self._choose_png_dir, state="disabled")
        self.png_button.pack(fill="x")

        # Bloco 3: Filtros com contador
        self.filtros_badge = tk.StringVar(value="")
        c3 = self._novo_card_sidebar(inner, "3. Filtros", badge_var=self.filtros_badge)
        self._construir_filtros(c3)

        # CTAs principais
        ttk.Button(inner, text="Gerar visualizações", style="Primary.TButton",
                   command=self._generate).pack(fill="x", padx=(2, 6), pady=(2, 6))
        ttk.Button(inner, text="Exportar citações (ABNT, APA…)",
                   style="Secondary.TButton",
                   command=self._exportar_citacoes).pack(fill="x", padx=(2, 6), pady=(0, 8))

        self.status = ttk.Label(inner, text="", style="Status.TLabel", wraplength=272)
        self.status.pack(anchor="w", padx=(4, 6), pady=(2, 6))

        # Rola a sidebar com o mouse em qualquer widget dela
        def rolar(e):
            para_cima = (getattr(e, "num", None) == 4) or (getattr(e, "delta", 0) > 0)
            canvas.yview_scroll(-1 if para_cima else 1, "units")

        def _vincular(widget):
            widget.bind("<MouseWheel>", rolar)
            widget.bind("<Button-4>", rolar)
            widget.bind("<Button-5>", rolar)
            for filho in widget.winfo_children():
                _vincular(filho)

        _vincular(canvas)

    # ---------------------------------------------------------------- filtros
    def _construir_filtros(self, parent):
        for rotulo, var in [("Título", self.f_titulo), ("Autor", self.f_autor),
                            ("Instituição", self.f_instituicao)]:
            ttk.Label(parent, text=rotulo, style="CardMuted.TLabel").pack(anchor="w")
            entry = ttk.Entry(parent, textvariable=var)
            entry.pack(fill="x", pady=(2, 5))
            entry.bind("<KeyRelease>", self._agendar_filtro)
        ttk.Label(parent, text="Ano", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_ano = ttk.Combobox(parent, textvariable=self.f_ano, state="readonly")
        self.combo_ano.pack(fill="x", pady=(2, 5))
        self.combo_ano.bind("<<ComboboxSelected>>", lambda e: self._refrescar())
        ttk.Label(parent, text="Veículo", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_venue = ttk.Combobox(parent, textvariable=self.f_venue, state="readonly")
        self.combo_venue.pack(fill="x", pady=(2, 8))
        self.combo_venue.bind("<<ComboboxSelected>>", lambda e: self._refrescar())
        ttk.Button(parent, text="Limpar filtros", command=self._limpar_filtros).pack(fill="x")

    def _atualizar_badge_filtros(self):
        ativos = sum([
            bool(self.f_titulo.get().strip()),
            bool(self.f_autor.get().strip()),
            bool(self.f_instituicao.get().strip()),
            self.f_ano.get() not in ("", "Todos"),
            self.f_venue.get() not in ("", "Todos"),
        ])
        self.filtros_badge.set(f"{ativos} ativo{'s' if ativos > 1 else ''}" if ativos else "")

    def _agendar_filtro(self, _event=None):
        self._atualizar_badge_filtros()
        if self._filtro_job is not None:
            self.after_cancel(self._filtro_job)
        self._filtro_job = self.after(350, self._refrescar)

    def _criterios(self):
        ano_txt = self.f_ano.get()
        venue_txt = self.f_venue.get()
        return {
            "titulo": self.f_titulo.get(),
            "autor": self.f_autor.get(),
            "instituicao": self.f_instituicao.get(),
            "ano": int(ano_txt) if ano_txt not in ("", "Todos") else None,
            "venue": "" if venue_txt in ("", "Todos") else venue_txt,
        }

    def _limpar_filtros(self):
        self.f_titulo.set("")
        self.f_autor.set("")
        self.f_instituicao.set("")
        self.f_ano.set("Todos")
        self.f_venue.set("Todos")
        self._atualizar_badge_filtros()
        self._refrescar()

    def _refrescar(self):
        """Aplica os filtros e atualiza cartões, gráficos, rede e tabela."""
        self._atualizar_badge_filtros()
        if not self._refs:
            return
        self._filtro_seq += 1
        seq = self._filtro_seq
        criterios = self._criterios()

        def work():
            try:
                filtradas = aplicar_filtros(self._refs, **criterios)
                stats = compute_stats(filtradas)
                images = self._renderizar_graficos(filtradas) if filtradas else []
                self.after(0, self._on_refresco, filtradas, stats, images, seq)
            except Exception as exc:
                self.after(0, self._on_error, exc)

        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- arquivos
    def _choose_input(self):
        path = filedialog.askopenfilename(
            title="Selecione a biblioteca exportada",
            filetypes=[("Bibliotecas e exportações", "*.bib *.ris *.csv *.txt *.xlsx *.xls"),
                       ("BibTeX / Zotero / Mendeley", "*.bib"),
                       ("RIS", "*.ris"), ("CSV / Zotero / Mendeley", "*.csv"),
                       ("Texto", "*.txt"), ("Excel", "*.xlsx *.xls"),
                       ("Todos os arquivos", "*.*")]
        )
        if path:
            self.input_path.set(path)
            base = os.path.splitext(path)[0]
            self.output_path.set(base + "_relatorio.html")
            self.png_dir.set(base + "_graficos")

    def _choose_output(self):
        path = filedialog.asksaveasfilename(
            title="Salvar relatório HTML",
            defaultextension=".html",
            filetypes=[("Página HTML", "*.html")],
        )
        if path:
            self.output_path.set(path)

    def _toggle_png_dir(self):
        state = "normal" if self.export_png.get() else "disabled"
        self.png_entry.config(state=state)
        self.png_button.config(state=state)

    def _choose_png_dir(self):
        path = filedialog.askdirectory(title="Selecione a pasta para os gráficos PNG")
        if path:
            self.png_dir.set(path)

    # ------------------------------------------------------- citações formatadas
    def _exportar_citacoes(self):
        """Diálogo para exportar as referências em ABNT, APA, Chicago ou IEEE."""
        if not self._refs:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca antes de exportar.")
            return
        dialogo = tk.Toplevel(self)
        dialogo.title("Exportar referências formatadas")
        dialogo.geometry("700x540")
        dialogo.configure(bg=cor("painel"))
        dialogo.transient(self)

        topo = ttk.Frame(dialogo)
        topo.pack(fill="x", padx=14, pady=(12, 8))
        ttk.Label(topo, text="Formato:").pack(side="left")
        var_formato = tk.StringVar(value="ABNT")
        combo = ttk.Combobox(topo, textvariable=var_formato, state="readonly", width=12,
                             values=list(NOMES_FORMATOS.values()))
        combo.pack(side="left", padx=(6, 12))

        area = tk.Frame(dialogo, bg=cor("card"), highlightbackground=cor("grade"),
                        highlightthickness=1)
        area.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        texto = tk.Text(area, wrap="word", font=(FONTE, 10), bd=0, padx=12, pady=10,
                        bg=cor("card"), fg=cor("texto"), insertbackground=cor("texto"))
        scroll = ttk.Scrollbar(area, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=scroll.set)
        texto.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        def salvar():
            self._salvar_citacoes(dialogo, var_formato, texto)

        ttk.Button(topo, text="Salvar como…", style="Primary.TButton",
                   command=salvar).pack(side="right")

        def atualizar_preview(*_):
            chave = [k for k, v in NOMES_FORMATOS.items() if v == var_formato.get()][0]
            refs_alvo = self._filtradas_atuais or self._refs
            conteudo = formatar_referencias(refs_alvo, chave)
            texto.config(state="normal")
            texto.delete("1.0", "end")
            texto.insert("1.0", conteudo)
            texto.config(state="disabled")

        combo.bind("<<ComboboxSelected>>", atualizar_preview)
        atualizar_preview()
        combo.focus_set()

    def _salvar_citacoes(self, dialogo, var_formato, widget_texto):
        nome = var_formato.get().lower()
        path = filedialog.asksaveasfilename(
            parent=dialogo, title="Salvar referências formatadas",
            defaultextension=".txt", initialfile=f"referencias_{nome}.txt",
            filetypes=[("Texto", "*.txt")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(widget_texto.get("1.0", "end"))
        messagebox.showinfo(
            "Exportado",
            f"Referências formatadas ({var_formato.get()}) salvas em:\n{path}",
            parent=dialogo)

    # -------------------------------------------------------------- geração
    def _generate(self):
        source = self.input_path.get().strip()
        if not source:
            messagebox.showwarning("Atenção", "Selecione um arquivo de entrada.")
            return
        output = self.output_path.get().strip() or os.path.splitext(source)[0] + "_relatorio.html"
        png_folder = self.png_dir.get().strip() if self.export_png.get() else ""
        if self.export_png.get() and not png_folder:
            png_folder = os.path.splitext(source)[0] + "_graficos"
        self.status.config(text="Gerando visualizações…")
        self.update_idletasks()

        def work():
            try:
                refs = load_references(source)
                generate_report(refs, output, source_name=os.path.basename(source))
                pngs = export_charts_png(refs, png_folder) if png_folder else []
                self.after(0, self._on_carregado, refs, output, len(pngs))
            except Exception as exc:
                self.after(0, self._on_error, exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_carregado(self, refs, output, png_count):
        self._refs = refs
        self._info_export = (f" · HTML salvo"
                             + (f" · {png_count} PNGs" if png_count else ""))
        self.combo_ano["values"] = ["Todos"] + [str(a) for a in anos_disponiveis(refs)]
        self.combo_ano.set("Todos")
        self.combo_venue["values"] = ["Todos"] + venues_disponiveis(refs)
        self.combo_venue.set("Todos")
        self._refrescar()

    def _renderizar_graficos(self, refs):
        """Salva cópias nítidas em PNG (dpi 115) para exibição na janela."""
        images = []
        for title, slug, builder in CHART_BUILDERS:
            fig = builder(refs)
            if fig is None:
                continue
            path = os.path.join(self._temp_dir, slug + ".png")
            fig.savefig(path, format="png", dpi=115, bbox_inches="tight",
                        facecolor=fig.get_facecolor())
            plt.close(fig)
            images.append((title, slug, path))
        return images

    def _baixar_grafico(self, slug):
        """Salva o gráfico em alta resolução (dpi 150) no arquivo escolhido."""
        refs = self._filtradas_atuais or self._refs
        builder = next((b for _t, s, b in CHART_BUILDERS if s == slug), None)
        if builder is None or not refs:
            return
        fig = builder(refs)
        if fig is None:
            return
        path = filedialog.asksaveasfilename(
            title="Baixar gráfico", defaultextension=".png",
            initialfile=f"{slug}.png", filetypes=[("Imagem PNG", "*.png")])
        if not path:
            plt.close(fig)
            return
        fig.savefig(path, format="png", dpi=150, bbox_inches="tight",
                    facecolor=fig.get_facecolor())
        plt.close(fig)
        self.status.config(text=f"Gráfico salvo em: {path}")

    def _on_refresco(self, filtradas, stats, images, seq):
        if seq != self._filtro_seq:
            return
        try:
            self._filtradas_atuais = filtradas
            periodo = (f'{stats["ano_inicial"]}-{stats["ano_final"]}'
                       if stats["ano_inicial"] else "-")
            citacoes = stats["citacoes_total"] if stats["citacoes_total"] is not None else "-"
            media = stats["media_citacoes"] if stats["media_citacoes"] is not None else "-"
            self._stats_labels["total"].config(text=str(stats["total"]))
            self._stats_labels["autores"].config(text=str(stats["autores"]))
            self._stats_labels["periodo"].config(text=periodo)
            self._stats_labels["citacoes"].config(text=str(citacoes))
            self._stats_labels["media"].config(text=str(media))

            for widget in self.graficos_inner.winfo_children():
                widget.destroy()
            self._chart_images = []
            self._chart_cards = []
            if not filtradas:
                tk.Label(self.graficos_inner,
                         text="Nenhuma referência corresponde aos filtros ativos.",
                         bg=cor("painel"), fg=cor("texto_suave"),
                         font=(FONTE, 11)).pack(pady=48)
            for title, slug, path in images:
                card = tk.Frame(self.graficos_inner, bg=cor("card"),
                                highlightbackground=cor("grade"), highlightthickness=1)
                card.pack(fill="x", padx=6, pady=(0, 12))
                cab = tk.Frame(card, bg=cor("card"))
                cab.pack(fill="x", padx=16, pady=(12, 4))
                lbl = tk.Label(cab, text=title, bg=cor("card"), fg=cor("texto"),
                               font=(FONTE_TITULO, 11, "bold"))
                lbl.pack(side="left")
                ttk.Button(cab, text="Baixar gráfico",
                           command=lambda s=slug: self._baixar_grafico(s)).pack(side="right")
                img = tk.PhotoImage(file=path)
                self._chart_images.append(img)
                tk.Label(card, image=img, bg=cor("card")).pack(padx=12, pady=(2, 12))
                self._chart_cards.append((card, cab, lbl))

            self._preencher_tabela()
            self.network_view.set_refs(filtradas)

            self.status.config(
                text=f"Mostrando {len(filtradas)} de {len(self._refs)} referências"
                     f"{self._info_export}")
        except tk.TclError:
            pass

    # ---------------------------------------------------------------- abas
    def _construir_area_principal(self, parent):
        cards = ttk.Frame(parent)
        cards.pack(fill="x", pady=(0, 12))
        defs = [
            ("total", "Referências", "primaria"),
            ("autores", "Autores", "destaque"),
            ("periodo", "Período", "secundaria"),
            ("citacoes", "Citações", "amber"),
            ("media", "Média cit.", "teal"),
        ]
        for idx, (chave, rotulo, accent_key) in enumerate(defs):
            pad_r = 0 if idx == len(defs) - 1 else 10
            box = tk.Frame(cards, bg=cor("card"), highlightbackground=cor("grade"),
                           highlightthickness=1, bd=0)
            box.pack(side="left", fill="x", expand=True, padx=(0, pad_r))
            strip = tk.Frame(box, bg=cor(accent_key), height=3)
            strip.pack(side="top", fill="x")
            num = tk.Label(box, text="-", bg=cor("card"), fg=cor(accent_key),
                           font=(FONTE_TITULO, 18, "bold"))
            num.pack(anchor="w", padx=14, pady=(10, 0))
            rot = tk.Label(box, text=rotulo.upper(), bg=cor("card"),
                           fg=cor("texto_suave"), font=(FONTE, 8, "bold"))
            rot.pack(anchor="w", padx=14, pady=(1, 11))
            self._stats_labels[chave] = num
            self._kpi_cards.append((box, accent_key, num, rot))

        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True)
        self._construir_aba_graficos(self.notebook)
        self._construir_aba_rede(self.notebook)
        self._construir_aba_tabela(self.notebook)
        self.notebook.add(self.graficos_tab, text="  Gráficos  ")
        self.notebook.add(self.rede_tab, text="  Rede interativa  ")
        self.notebook.add(self.tabela_tab, text="  Referências  ")

    def _construir_aba_graficos(self, notebook):
        self.graficos_tab = ttk.Frame(notebook)
        self.canvas_graficos = tk.Canvas(self.graficos_tab, bg=cor("painel"),
                                         highlightthickness=0)
        vsb = ttk.Scrollbar(self.graficos_tab, orient="vertical",
                            command=self.canvas_graficos.yview)
        hsb = ttk.Scrollbar(self.graficos_tab, orient="horizontal",
                            command=self.canvas_graficos.xview)
        self.canvas_graficos.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.canvas_graficos.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.graficos_tab.rowconfigure(0, weight=1)
        self.graficos_tab.columnconfigure(0, weight=1)

        self.graficos_inner = tk.Frame(self.canvas_graficos, bg=cor("painel"))
        self._graficos_win = self.canvas_graficos.create_window(
            (0, 0), window=self.graficos_inner, anchor="nw"
        )
        self.graficos_inner.bind(
            "<Configure>",
            lambda e: self.canvas_graficos.configure(
                scrollregion=self.canvas_graficos.bbox("all")))
        self.canvas_graficos.bind("<Configure>", self._ajustar_largura_graficos)
        self.canvas_graficos.bind("<MouseWheel>", self._rolar)
        self.canvas_graficos.bind("<Button-4>",
                                  lambda e: self.canvas_graficos.yview_scroll(-1, "units"))
        self.canvas_graficos.bind("<Button-5>",
                                  lambda e: self.canvas_graficos.yview_scroll(1, "units"))

    def _ajustar_largura_graficos(self, event):
        req = self.graficos_inner.winfo_reqwidth()
        target = max(event.width, req)
        self.canvas_graficos.itemconfig(self._graficos_win, width=target)

    def _rolar(self, event):
        self.canvas_graficos.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _construir_aba_rede(self, notebook):
        self.rede_tab = ttk.Frame(notebook)
        self.network_view = NetworkCanvas(self.rede_tab)
        self.network_view.pack(fill="both", expand=True)

    def _construir_aba_tabela(self, notebook):
        self.tabela_tab = ttk.Frame(notebook)
        colunas = ("titulo", "autores", "ano", "local", "citacoes")
        self.tree = ttk.Treeview(self.tabela_tab, columns=colunas, show="headings")
        for col in colunas:
            self.tree.heading(col, text=self._col_titles[col],
                              command=lambda c=col: self._ordenar_tabela(c))
        self.tree.column("titulo", width=360, minwidth=180)
        self.tree.column("autores", width=230, minwidth=130)
        self.tree.column("ano", width=68, minwidth=56, anchor="center")
        self.tree.column("local", width=200, minwidth=120)
        self.tree.column("citacoes", width=88, minwidth=72, anchor="center")
        vsb = ttk.Scrollbar(self.tabela_tab, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self.tabela_tab, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tabela_tab.rowconfigure(0, weight=1)
        self.tabela_tab.columnconfigure(0, weight=1)
        self.tree.tag_configure("par", background=cor("painel"))
        self._atualizar_setas_tabela()

    def _atualizar_setas_tabela(self):
        seta = " ▼" if self._sort_rev else " ▲"
        for col, titulo in self._col_titles.items():
            texto = f"{titulo}{seta}" if col == self._sort_col else titulo
            self.tree.heading(col, text=texto)

    def _ordenar_tabela(self, col: str):
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col = col
            self._sort_rev = col in ("ano", "citacoes")
        self._atualizar_setas_tabela()
        self._preencher_tabela()

    def _preencher_tabela(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        col = self._sort_col
        if col == "ano":
            key_fn = lambda r: (r.year or 0)
        elif col == "citacoes":
            key_fn = lambda r: (r.citations if r.citations is not None else -1)
        elif col == "autores":
            key_fn = lambda r: _norm_sort(", ".join(r.authors))
        elif col == "local":
            key_fn = lambda r: _norm_sort(r.venue)
        else:
            key_fn = lambda r: _norm_sort(r.title)
        ordenadas = sorted(self._filtradas_atuais, key=key_fn, reverse=self._sort_rev)
        for idx, r in enumerate(ordenadas):
            self.tree.insert("", "end", values=(
                r.title, ", ".join(r.authors), r.year or "", r.venue,
                r.citations if r.citations is not None else "",
            ), tags=("par",) if idx % 2 else ())

    def _mostrar_estado_inicial(self):
        for widget in self.graficos_inner.winfo_children():
            widget.destroy()
        self._chart_cards = []
        wrap = tk.Frame(self.graficos_inner, bg=cor("painel"))
        wrap.pack(expand=True, pady=68, padx=32)

        sym_name = "scholar-viz-simbolo-escuro.png" if self.escuro else "scholar-viz-simbolo-cor.png"
        self._empty_logo_ref = self._carregar_png_redimensionado(
            _asset_path("brand", sym_name), 84
        )
        if self._empty_logo_ref is not None:
            tk.Label(wrap, image=self._empty_logo_ref, bg=cor("painel")).pack(pady=(0, 14))

        tk.Label(
            wrap, text="Importe sua biblioteca de referências",
            bg=cor("painel"), fg=cor("texto"), font=(FONTE_TITULO, 15, "bold"),
        ).pack()
        tk.Label(
            wrap,
            text="Selecione um arquivo exportado do Google Acadêmico, Zotero ou Mendeley\n"
                 "na barra lateral e clique em “Gerar visualizações”.",
            bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 10), justify="center",
        ).pack(pady=(8, 16))

        chips = tk.Frame(wrap, bg=cor("painel"))
        chips.pack()
        for fmt in [".bib", ".ris", ".csv", ".txt", ".xlsx", ".xls"]:
            tk.Label(
                chips, text=fmt, bg=cor("card"), fg=cor("primaria"),
                highlightbackground=cor("grade"), highlightthickness=1,
                padx=10, pady=4, font=(FONTE, 9, "bold"),
            ).pack(side="left", padx=4)

        tk.Label(
            wrap,
            text="100% offline e sem scraping · exporta ABNT, APA, Chicago e IEEE",
            bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 9),
        ).pack(pady=(16, 0))

    def _on_error(self, exc):
        try:
            self.status.config(text="Falha ao gerar as visualizações.")
            messagebox.showerror("Erro", str(exc))
        except tk.TclError:
            pass
