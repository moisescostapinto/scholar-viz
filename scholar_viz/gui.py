"""Interface gráfica moderna e interativa do Scholar Viz (Tkinter + ttk).

Recursos:
- Cabeçalho oficial Scholar Viz com gradiente, marcador azul no lema e
  alternância claro/escuro por ícone (lua/sol) com tooltip, sem ImageTk
- Importação de múltiplos arquivos (.bib, .ris, .csv, .txt, .xlsx, .xls),
  mesclagem adicional e deduplicação inteligente (DOI + similaridade)
- Projetos salvos (.sviz) para guardar biblioteca, filtros, triagem e notas
- Filtros combináveis (título, autor, instituição, palavra-chave, ano exato
  ou faixa, citações mínimas, veículo, tipo, idioma e triagem) + chips
  removíveis sincronizados com cross-filtering nos gráficos
- 5 KPIs principais + faixa de métricas bibliométricas (Índice h, i10,
  média de autores, coautoria % e crescimento anual CAGR)
- Aba Gráficos: cartões interativos Matplotlib TkAgg (hover, clique para
  filtrar, Top N, escala log, tela cheia com zoom/pan e baixar PNG)
- Aba Análise Avançada: Dispersão Citações x Ano, Evolução Temática,
  Heatmap Autor x Ano, Lei de Bradford, Lei de Lotka, Coocorrência e
  Nuvem comparativa de períodos
- Aba Rede interativa: modos Coautoria, Palavras-chave e Instituições,
  comunidades, zoom/pan/arraste, busca, vínculo mínimo e evolução temporal
- Aba Referências: ordenação clicável por coluna + painel de detalhes com
  DOI/URL clicável, resumo completo, triagem (Incluir/Talvez/Excluir),
  notas e cópia de citação (ABNT, APA, Chicago, IEEE) em 1 clique
- Enriquecimento opcional online multifonte (OpenAlex, CrossRef, Semantic
  Scholar, DataCite, Unpaywall, Europe PMC, arXiv, DBLP, SciELO e Oasisbr)
  desligado por padrão)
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
from .ai_client import (AIConfig, PROVIDERS, fetch_available_models,
                        generate_chart_analysis, load_ai_config,
                        save_ai_config, test_ai_connection)
from .citations import NOMES_FORMATOS, format_single_reference, formatar_referencias
from .countries import _PT_NAMES as COUNTRY_PT_NAMES
from .dedup import deduplicate_references, find_duplicates, merge_selected_groups
from .enrich import DEFAULT_SOURCES, ENRICH_SOURCES, enrich_references, get_default_source_keys
from .exporters import export_references
from .filters import (anos_disponiveis, aplicar_filtros, doc_types_disponiveis,
                      idiomas_disponiveis, venues_disponiveis)
from .interactive_charts import InteractiveChartCard
from .models import DOC_TYPE_OPTIONS, Reference, TRIAGE_LABELS
from .network_view import NetworkCanvas
from .parsers import load_multiple_references, load_references
from .pdf_report import generate_pdf_report
from .project import load_project, save_project
from .report import generate_report
from .updater import (REPO_URL, check_for_updates, download_release_asset,
                      get_local_git_info, perform_git_update)
from .visualize import (ADVANCED_CHART_BUILDERS, CHART_BUILDERS,
                        CITATION_CHART_BUILDERS, compute_stats,
                        cor, export_charts_png, set_dark_mode)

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


DETAIL_FIELD_SPECS = [
    ("authors", "Autores", "list_semi"),
    ("year", "Ano", "int"),
    ("venue", "Local / Veículo", "text"),
    ("doc_type", "Pub. / Evento / Acad.", "doc_type"),
    ("institution", "Instituição", "text"),
    ("country", "País", "country"),
    ("citations", "Citações", "int_nonneg"),
    ("keywords", "Palavras-chave", "list_kw"),
    ("doi", "DOI", "text"),
    ("url", "URL", "text"),
    ("oa_url", "PDF (OA)", "text"),
    ("language", "Idioma", "language"),
    ("source_file", "Fonte", "text"),
]

LANGUAGE_OPTIONS = ("Português", "Inglês", "Espanhol", "Francês", "Alemão", "Italiano")


def _split_authors_input(raw: str) -> list[str]:
    txt = (raw or "").strip()
    if not txt:
        return []
    parts = [p.strip() for p in txt.replace("\n", ";").split(";")]
    return [p for p in parts if p]


def _split_keywords_input(raw: str) -> list[str]:
    txt = (raw or "").strip()
    if not txt:
        return []
    normalized = txt.replace("\n", ";").replace(",", ";")
    parts = [p.strip() for p in normalized.split(";")]
    return [p for p in parts if p]


class ScholarVizApp(tk.Tk):
    def __init__(self):
        super().__init__(className="Scholarviz")
        self.tk.call("tk", "appname", "Scholar Viz")
        self.title(f"Scholar Viz v{__version__} (Beta)")
        self.geometry("1300x860")
        self.minsize(1120, 680)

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
        self.incluir_resumo = tk.BooleanVar(value=False)
        self.include_ai_export = tk.BooleanVar(value=True)

        self._ai_config = load_ai_config()
        self._enrich_email = ""
        self._enrich_s2_key = ""
        self._ai_analyses = {}       # {slug: {"text", "provider", "provider_label", "model", "generated_at"}}
        self._ai_batch_running = False
        self._update_info = None
        self._last_notified_update = ""
        self._update_timer_id = None
        self._update_banner_visible = False

        # Filtros combináveis
        self.f_titulo = tk.StringVar()
        self.f_autor = tk.StringVar()
        self.f_instituicao = tk.StringVar()
        self.f_palavra = tk.StringVar()
        self.f_ano = tk.StringVar(value="Todos")
        self.f_ano_min = tk.StringVar()
        self.f_ano_max = tk.StringVar()
        self.f_cit_min = tk.StringVar()
        self.f_venue = tk.StringVar(value="Todos")
        self.f_doc_type = tk.StringVar(value="Todos")
        self.f_language = tk.StringVar(value="Todos")
        self.f_triage = tk.StringVar(value="Todos")

        self._source_files = []
        self._refs = []
        self._filtradas_atuais = []
        self._tree_ref_map = {}      # iid -> Reference
        self._checked_delete_ids = set()  # id(Reference) marcados na coluna Excluir
        self._selected_ref = None
        self._filtro_job = None
        self._info_export = ""
        self._last_report_path = ""
        self._cit_dirty = True
        self._adv_dirty = True

        # Ordenação da tabela
        self._sort_col = "ano"
        self._sort_rev = True

        self._temp_dir = tempfile.mkdtemp(prefix="scholar-viz-")
        self._stats_labels = {}
        self._sec_labels = {}
        self._kpi_cards = []
        self._sidebar_cards = []
        self._sidebar_arrows = []
        self._sidebar_sections = {}
        self._chart_widgets = []
        self._cit_widgets = []
        self._adv_widgets = []
        self._detail_field_widgets = {}  # key -> {"cell": Frame, "lbl": Label, "val": Label, "btn": Button}
        self._col_titles = {
            "excluir": "Excluir ☐",
            "titulo": "Título",
            "autores": "Autores",
            "ano": "Ano",
            "local": "Local",
            "citacoes": "Citações",
            "triagem": "Triagem",
        }

        self._definir_icone_janela()
        self._configurar_estilo()
        self._construir_interface()
        self._vincular_scroll_global()
        self._mostrar_estado_inicial()
        # Verifica atualizações silenciosamente após abrir e a cada 10 minutos
        self.after(2500, lambda: self._verificar_atualizacoes(silent=True))
        self._agendar_checagem_atualizacoes()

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
        self.option_add("*TCombobox*Listbox.background", card)
        self.option_add("*TCombobox*Listbox.foreground", texto)
        self.option_add("*TCombobox*Listbox.selectBackground", primaria)
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

        style.configure("TFrame", background=painel)
        style.configure("Card.TFrame", background=card)
        style.configure("TLabel", background=painel, foreground=texto, font=(FONTE, 9))
        style.configure("Card.TLabel", background=card, foreground=texto, font=(FONTE, 9))
        style.configure("CardMuted.TLabel", background=card, foreground=suave, font=(FONTE, 8))
        style.configure("Secao.TLabel", background=card, foreground=texto, font=(FONTE, 10, "bold"))
        style.configure("Status.TLabel", background=painel, foreground=suave, font=(FONTE, 8))

        style.configure("TCheckbutton", background=card, foreground=texto, font=(FONTE, 9))
        style.map("TCheckbutton",
                  background=[("active", card)],
                  foreground=[("disabled", suave), ("active", texto)])

        style.configure("TEntry", font=(FONTE, 9), fieldbackground=painel,
                        foreground=texto, bordercolor=grade, lightcolor=grade,
                        darkcolor=grade, insertcolor=texto, padding=3)
        style.map("TEntry",
                  fieldbackground=[("disabled", card)],
                  foreground=[("disabled", suave)],
                  bordercolor=[("focus", primaria)])

        style.configure("TCombobox", font=(FONTE, 9), fieldbackground=painel,
                        background=grade, foreground=texto, arrowcolor=texto,
                        bordercolor=grade, padding=3)
        style.map("TCombobox",
                  fieldbackground=[("readonly", painel), ("disabled", card)],
                  foreground=[("readonly", texto), ("disabled", suave)],
                  selectbackground=[("readonly", painel)],
                  selectforeground=[("readonly", texto)])

        style.configure("TButton", font=(FONTE, 9), background=painel,
                        foreground=texto, bordercolor=grade, padding=(8, 5))
        style.map("TButton",
                  background=[("active", grade), ("disabled", card)],
                  foreground=[("disabled", suave)])

        style.configure("Secondary.TButton", font=(FONTE, 9, "bold"),
                        background=card, foreground=primaria, bordercolor=primaria,
                        padding=(10, 7))
        style.map("Secondary.TButton",
                  background=[("active", grade), ("pressed", grade)],
                  foreground=[("active", primaria_esc)])

        style.configure("Primary.TButton", background=primaria, foreground="#FFFFFF",
                        bordercolor=primaria, font=(FONTE, 10, "bold"), padding=(10, 8))
        style.map("Primary.TButton",
                  background=[("active", primaria_esc), ("pressed", primaria_esc)],
                  foreground=[("active", "#FFFFFF")])

        danger_bg = "#DC2626"
        danger_act = "#B91C1C"
        style.configure("Danger.TButton", background=danger_bg, foreground="#FFFFFF",
                        bordercolor=danger_bg, font=(FONTE, 9, "bold"), padding=(10, 5))
        style.map("Danger.TButton",
                  background=[("disabled", card), ("active", danger_act), ("pressed", danger_act)],
                  foreground=[("disabled", suave), ("active", "#FFFFFF")],
                  bordercolor=[("disabled", grade)])

        style.configure("Mini.TButton", font=(FONTE, 8), background=painel,
                        foreground=primaria, bordercolor=grade, padding=(5, 1))
        style.map("Mini.TButton",
                  background=[("active", grade), ("disabled", card)],
                  foreground=[("disabled", suave), ("active", primaria_esc)])

        style.configure("TNotebook", background=painel, borderwidth=0)
        style.configure("TNotebook.Tab", font=(FONTE, 9, "bold"),
                        background=painel, foreground=suave, padding=[14, 8],
                        bordercolor=grade)
        style.map("TNotebook.Tab",
                  background=[("selected", card), ("active", grade)],
                  foreground=[("selected", primaria), ("active", texto)])

        style.configure("Treeview", font=(FONTE, 9), rowheight=27,
                        background=card, fieldbackground=card,
                        foreground=texto, bordercolor=grade)
        style.configure("Treeview.Heading", font=(FONTE, 9, "bold"),
                        background=painel, foreground=texto,
                        bordercolor=grade, relief="flat", padding=(6, 6))
        style.map("Treeview.Heading", background=[("active", grade)])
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

        # Banner discreto de notificação de atualização (oculto até detectar novidade)
        self.update_banner = tk.Frame(self, bg="#DBEAFE", highlightbackground="#60A5FA",
                                      highlightthickness=1, bd=0)
        self.update_banner_lbl = tk.Label(
            self.update_banner, text="", bg="#DBEAFE", fg="#1E3A8A",
            font=(FONTE, 9, "bold"), anchor="w"
        )
        self.update_banner_lbl.pack(side="left", fill="x", expand=True, padx=(16, 8), pady=6)
        tk.Button(
            self.update_banner, text="✕", command=self._ocultar_banner_update,
            bg="#DBEAFE", fg="#1E3A8A", bd=0, relief="flat", cursor="hand2",
            font=(FONTE, 9, "bold"), padx=6
        ).pack(side="right", padx=(2, 10))
        ttk.Button(
            self.update_banner, text="Ver / Atualizar",
            command=lambda: self._abrir_dialogo_atualizacao(self._update_info)
        ).pack(side="right", padx=(0, 6), pady=4)

        self._body_frame = ttk.Frame(self)
        self._body_frame.pack(side="top", fill="both", expand=True)
        self._construir_sidebar(self._body_frame)

        main = ttk.Frame(self._body_frame)
        main.pack(side="left", fill="both", expand=True, padx=(10, 14), pady=10)
        self._construir_area_principal(main)
        self._construir_menu()
        self.bind("<Control-n>", lambda e: self._nova_janela())
        self.bind("<Control-s>", lambda e: self._salvar_projeto())
        self.bind("<Control-o>", lambda e: self._abrir_projeto())

    def _vincular_scroll_global(self):
        """Rola Sidebar, Gráficos ou Análise Avançada com a rodinha do mouse sobre qualquer widget filho."""
        self.bind_all("<MouseWheel>", self._on_global_mousewheel, add="+")
        self.bind_all("<Button-4>", self._on_global_mousewheel, add="+")
        self.bind_all("<Button-5>", self._on_global_mousewheel, add="+")

    def _on_global_mousewheel(self, event):
        widget = event.widget
        if widget is None:
            return
        # Ignora janelas de diálogo Toplevel e widgets com rolagem/zoom próprios
        try:
            top = widget.winfo_toplevel()
        except Exception:
            return
        if top is not self:
            return

        w = widget
        target_canvas = None
        while w is not None:
            # Preserva rolagem nativa de Text, Treeview, Listbox e zoom da Rede
            if isinstance(w, (tk.Text, ttk.Treeview, tk.Listbox, ttk.Combobox)):
                return
            if hasattr(self, "network_view") and w is self.network_view:
                return
            if hasattr(self, "sidebar_container") and w is self.sidebar_container:
                target_canvas = self.sidebar_canvas
                break
            if hasattr(self, "graficos_tab") and w is self.graficos_tab:
                target_canvas = self.canvas_graficos
                break
            if hasattr(self, "cit_tab") and w is self.cit_tab:
                target_canvas = self.canvas_cit
                break
            if hasattr(self, "adv_tab") and w is self.adv_tab:
                target_canvas = self.canvas_adv
                break
            if hasattr(self, "detail_canvas") and w is self.detail_canvas:
                target_canvas = self.detail_canvas
                break
            if hasattr(self, "detail_fields_host") and w is self.detail_fields_host:
                target_canvas = self.detail_canvas
                break
            w = getattr(w, "master", None)

        if target_canvas is None:
            return
        try:
            lo, hi = target_canvas.yview()
            if lo <= 0.0 and hi >= 1.0:
                return
            num = getattr(event, "num", None)
            delta = getattr(event, "delta", 0)
            if num == 4:
                step = -3
            elif num == 5:
                step = 3
            elif delta != 0:
                if abs(delta) >= 120:
                    step = -int(delta / 120) * 3
                else:
                    step = -1 if delta > 0 else 1
            else:
                return
            target_canvas.yview_scroll(step, "units")
        except tk.TclError:
            pass

    # ---------------------------------------------------------------- header
    def _criar_icone_tema(self, modo_escuro: bool, size: int = 22):
        if not _HAS_PIL:
            return None
        scale = 4
        s = size * scale
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        cx = cy = s / 2.0

        if modo_escuro:
            cor_sol = (253, 224, 71, 255)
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
            cor_lua = (248, 250, 252, 255)
            mask = Image.new("L", (s, s), 0)
            md = ImageDraw.Draw(mask)
            r_ext = s * 0.36
            md.ellipse((cx - r_ext, cy - r_ext, cx + r_ext, cy + r_ext), fill=255)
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
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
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
        menu_arq = tk.Menu(menubar, tearoff=0, bg=cor("card"), fg=cor("texto"))
        menu_arq.add_command(label="Nova janela", accelerator="Ctrl+N", command=self._nova_janela)
        menu_arq.add_separator()
        menu_arq.add_command(label="Abrir projeto (.sviz)…", accelerator="Ctrl+O", command=self._abrir_projeto)
        menu_arq.add_command(label="Salvar projeto (.sviz)…", accelerator="Ctrl+S", command=self._salvar_projeto)
        menu_arq.add_separator()
        menu_arq.add_command(label="Adicionar/mesclar arquivos…", command=self._adicionar_arquivos)
        menu_arq.add_command(label="Adicionar referência manual…", command=self._abrir_adicionar_ref_dialog)
        menu_arq.add_command(label="Exportar recorte (.bib/.ris/.csv/.xlsx)…", command=self._exportar_dataset)
        menu_arq.add_command(label="Exportar relatório PDF…", command=self._exportar_pdf)
        menu_arq.add_separator()
        menu_arq.add_command(label="Sair", command=self.destroy)
        menubar.add_cascade(label="Arquivo", menu=menu_arq)

        menu_ferr = tk.Menu(menubar, tearoff=0, bg=cor("card"), fg=cor("texto"))
        menu_ferr.add_command(label="Configurar IA (API key)…", command=self._abrir_config_ia)
        menu_ferr.add_command(label="Analisar todos os gráficos com IA", command=self._analisar_todos_com_ia)
        menu_ferr.add_separator()
        menu_ferr.add_command(label="Detectar e mesclar duplicatas…", command=self._abrir_dedup_dialog)
        menu_ferr.add_command(label="Enriquecer metadados online…", command=self._enriquecer_online)
        menu_ferr.add_separator()
        menu_ferr.add_command(label="Abrir relatório HTML interativo", command=self._abrir_relatorio_html)
        menubar.add_cascade(label="Ferramentas", menu=menu_ferr)

        menu_ajuda = tk.Menu(menubar, tearoff=0, bg=cor("card"), fg=cor("texto"))
        menu_ajuda.add_command(label="Manual", command=self._abrir_manual)
        menu_ajuda.add_command(label="Atualização", command=lambda: self._verificar_atualizacoes(silent=False))
        menu_ajuda.add_separator()
        menu_ajuda.add_command(label="Sobre", command=self._mostrar_sobre)
        menubar.add_cascade(label="Ajuda", menu=menu_ajuda)
        self.config(menu=menubar)

    def _nova_janela(self):
        if getattr(sys, "frozen", False):
            subprocess.Popen([sys.executable])
        else:
            subprocess.Popen([sys.executable, os.path.abspath(sys.argv[0])])

    def _abrir_manual(self):
        webbrowser.open(f"{REPO_URL}#readme")

    def _mostrar_sobre(self):
        dlg = tk.Toplevel(self)
        dlg.title("Sobre o Scholar Viz")
        dlg.geometry("470x340")
        dlg.resizable(False, False)
        dlg.configure(bg=cor("card"))
        dlg.transient(self)
        dlg.grab_set()

        topo = tk.Frame(dlg, bg=cor("cabecalho_inicio"))
        topo.pack(fill="x")
        logo = self._carregar_png_redimensionado(_asset_path("brand", "scholar-viz-simbolo-branco.png"), 42)
        if logo is not None:
            lbl_logo = tk.Label(topo, image=logo, bg=cor("cabecalho_inicio"))
            lbl_logo.image = logo
            lbl_logo.pack(side="left", padx=(18, 10), pady=14)
        tit_box = tk.Frame(topo, bg=cor("cabecalho_inicio"))
        tit_box.pack(side="left", pady=12)
        tk.Label(tit_box, text="Scholar Viz", bg=cor("cabecalho_inicio"), fg="#FFFFFF",
                 font=(FONTE_TITULO, 15, "bold")).pack(anchor="w")
        tk.Label(tit_box, text=f"Versão {__version__} (Beta)", bg=cor("cabecalho_inicio"),
                 fg="#DBEAFE", font=(FONTE, 9)).pack(anchor="w")

        corpo = tk.Frame(dlg, bg=cor("card"))
        corpo.pack(fill="both", expand=True, padx=20, pady=16)
        tk.Label(
            corpo,
            text=(
                "Análise bibliométrica interativa para bibliotecas do\n"
                "Google Acadêmico, Zotero e Mendeley.\n\n"
                "Offline-first com enriquecimento opcional multifonte\n"
                "(OpenAlex, CrossRef, Semantic Scholar, DataCite, SciELO, Oasisbr…)\n"
                "e análises contextuais opcionais por IA (API key)."
            ),
            bg=cor("card"), fg=cor("texto"), font=(FONTE, 9), justify="left"
        ).pack(anchor="w", pady=(0, 12))

        link_row = tk.Frame(corpo, bg=cor("card"))
        link_row.pack(anchor="w", pady=(0, 10))
        tk.Label(link_row, text="Repositório GitHub:", bg=cor("card"),
                 fg=cor("texto_suave"), font=(FONTE, 9, "bold")).pack(side="left", padx=(0, 6))
        link = tk.Label(
            link_row, text=REPO_URL, bg=cor("card"), fg=cor("primaria"),
            font=(FONTE, 9, "underline"), cursor="hand2"
        )
        link.pack(side="left")
        link.bind("<Button-1>", lambda _e: webbrowser.open(REPO_URL))

        tk.Label(
            corpo,
            text="Contribuído por: Moisés Costa Pinto (@moisescostapinto)\nLicença: MIT",
            bg=cor("card"), fg=cor("texto_suave"), font=(FONTE, 8), justify="left"
        ).pack(anchor="w", pady=(4, 14))

        bar = tk.Frame(corpo, bg=cor("card"))
        bar.pack(fill="x", side="bottom")
        ttk.Button(bar, text="Fechar", style="Primary.TButton", command=dlg.destroy).pack(side="right")
        ttk.Button(bar, text="Abrir GitHub", command=lambda: webbrowser.open(REPO_URL)).pack(side="right", padx=(0, 6))

    # ------------------------------------------------------------------ tema
    def _aplicar_tema(self):
        self._configurar_estilo()
        self._atualizar_botao_tema()
        self._esconder_tooltip_tema()
        self._desenhar_header()
        self.sidebar_canvas.configure(bg=cor("painel"))
        self.canvas_graficos.configure(bg=cor("painel"))
        self.graficos_inner.configure(bg=cor("painel"))
        self.canvas_adv.configure(bg=cor("painel"))
        self.adv_inner.configure(bg=cor("painel"))
        self.chips_bar.configure(bg=cor("painel"))
        self.sec_strip.configure(bg=cor("card"), highlightbackground=cor("grade"))
        for lbl in self._sec_labels.values():
            lbl.configure(bg=cor("card"), fg=cor("texto"))
        self.detail_frame.configure(bg=cor("card"), highlightbackground=cor("grade"))
        self.table_toolbar.configure(bg=cor("painel"))
        self.detail_head.configure(bg=cor("card"))
        self.detail_copy_bar.configure(bg=cor("card"))
        self.detail_title.configure(bg=cor("card"), fg=cor("texto"))
        self.detail_canvas.configure(bg=cor("card"))
        self.detail_inner.configure(bg=cor("card"))
        self.detail_fields_host.configure(bg=cor("card"))
        for info in self._detail_field_widgets.values():
            info["cell"].configure(bg=cor("painel"), highlightbackground=cor("grade"))
            info["lbl"].configure(bg=cor("painel"), fg=cor("texto_suave"))
            info["val"].configure(bg=cor("painel"), fg=cor("texto"))
        self.detail_abstract.configure(bg=cor("painel"), fg=cor("texto"), insertbackground=cor("texto"))
        self.detail_notes.configure(bg=cor("painel"), fg=cor("texto"), insertbackground=cor("texto"))
        if hasattr(self, "update_banner"):
            ub_bg = "#1E3A8A" if self.escuro else "#DBEAFE"
            ub_fg = "#EFF6FF" if self.escuro else "#1E3A8A"
            self.update_banner.configure(bg=ub_bg, highlightbackground="#60A5FA")
            self.update_banner_lbl.configure(bg=ub_bg, fg=ub_fg)

        self._configurar_tags_tabela()

        for card_frame in self._sidebar_cards:
            card_frame.configure(bg=cor("card"), highlightbackground=cor("grade"))
        for arrow_lbl in self._sidebar_arrows:
            arrow_lbl.configure(bg=cor("card"), fg=cor("primaria"))
        for kpi_box, accent_key, num_lbl, rot_lbl in self._kpi_cards:
            kpi_box.configure(bg=cor("card"), highlightbackground=cor("grade"))
            num_lbl.configure(bg=cor("card"), fg=cor(accent_key))
            rot_lbl.configure(bg=cor("card"), fg=cor("texto_suave"))

        self._construir_menu()
        self.network_view.aplicar_tema()

        if self._refs:
            self._cit_dirty = True
            self._adv_dirty = True
            self._refrescar()
        else:
            self._mostrar_estado_inicial()

    def alternar_tema(self):
        self.escuro = not self.escuro
        set_dark_mode(self.escuro)
        self._aplicar_tema()

    # ------------------------------------------------------- barra lateral
    def _novo_card_sidebar(self, parent, titulo: str, badge_var=None,
                           expanded: bool = False, section_key: str = ""):
        box = tk.Frame(parent, bg=cor("card"), highlightbackground=cor("grade"),
                       highlightthickness=1, bd=0)
        box.pack(fill="x", padx=(2, 6), pady=(0, 8))
        self._sidebar_cards.append(box)

        topo = ttk.Frame(box, style="Card.TFrame", cursor="hand2")
        topo.pack(fill="x", padx=11, pady=(8, 8))

        lbl_tit = ttk.Label(topo, text=titulo, style="Secao.TLabel", cursor="hand2")
        lbl_tit.pack(side="left")

        arrow_lbl = tk.Label(
            topo, text="▾" if expanded else "▸",
            bg=cor("card"), fg=cor("primaria"),
            font=(FONTE_TITULO, 11, "bold"), cursor="hand2", padx=4,
        )
        arrow_lbl.pack(side="right")
        self._sidebar_arrows.append(arrow_lbl)

        lbl_badge = None
        if badge_var is not None:
            lbl_badge = ttk.Label(topo, textvariable=badge_var, style="CardMuted.TLabel", cursor="hand2")
            lbl_badge.pack(side="right", padx=(0, 6))

        corpo = ttk.Frame(box, style="Card.TFrame")
        state = {"expanded": bool(expanded)}

        def _apply():
            if state["expanded"]:
                corpo.pack(fill="x", padx=11, pady=(0, 10))
                topo.pack_configure(pady=(8, 4))
                arrow_lbl.config(text="▾")
            else:
                corpo.pack_forget()
                topo.pack_configure(pady=(8, 8))
                arrow_lbl.config(text="▸")
            if hasattr(self, "sidebar_canvas"):
                self.sidebar_canvas.after_idle(
                    lambda: self.sidebar_canvas.configure(scrollregion=self.sidebar_canvas.bbox("all"))
                )

        def _toggle(_event=None):
            state["expanded"] = not state["expanded"]
            _apply()

        for clickable in (topo, lbl_tit, arrow_lbl, lbl_badge):
            if clickable is not None:
                clickable.bind("<Button-1>", _toggle)

        _apply()
        if section_key:
            self._sidebar_sections[section_key] = {
                "state": state,
                "toggle": _toggle,
                "apply": _apply,
                "body": corpo,
                "arrow": arrow_lbl,
            }
        return corpo

    def _construir_sidebar(self, parent):
        container = ttk.Frame(parent, width=308)
        container.pack(side="left", fill="y", padx=(12, 0), pady=10)
        container.pack_propagate(False)
        self.sidebar_container = container
        canvas = tk.Canvas(container, bg=cor("painel"), highlightthickness=0)
        scroll = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.sidebar_canvas = canvas

        inner = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(item, width=e.width))

        # Bloco 1: Fonte de dados (sempre expandido ao iniciar)
        c1 = self._novo_card_sidebar(inner, "1. Fonte de dados", expanded=True, section_key="fonte")
        ttk.Label(c1, text="Em lote: .bib, .ris, .csv, .txt, .xlsx",
                  style="CardMuted.TLabel").pack(anchor="w")
        ttk.Entry(c1, textvariable=self.input_path).pack(fill="x", pady=(2, 5))
        row_btn1 = ttk.Frame(c1, style="Card.TFrame")
        row_btn1.pack(fill="x")
        ttk.Button(row_btn1, text="Selecionar…", command=self._choose_input).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(row_btn1, text="+ Mesclar", command=self._adicionar_arquivos).pack(
            side="left", padx=(0, 0))
        ttk.Button(c1, text="Adicionar Ref.", style="Secondary.TButton",
                   command=self._abrir_adicionar_ref_dialog).pack(fill="x", pady=(5, 0))
        row_btn2 = ttk.Frame(c1, style="Card.TFrame")
        row_btn2.pack(fill="x", pady=(5, 6))
        ttk.Button(row_btn2, text="Deduplicar", command=self._abrir_dedup_dialog).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(row_btn2, text="Enriquecer ↗", command=self._enriquecer_online).pack(
            side="left")
        ttk.Button(c1, text="Gerar visualizações", style="Primary.TButton",
                   command=self._generate).pack(fill="x", pady=(2, 0))

        # Bloco 2: Saída e exportações (dropdown, inicia recolhido)
        c2 = self._novo_card_sidebar(inner, "2. Saída e exportações", expanded=False, section_key="saida")
        ttk.Label(c2, text="Relatório HTML interativo (offline)",
                  style="CardMuted.TLabel").pack(anchor="w")
        ttk.Entry(c2, textvariable=self.output_path).pack(fill="x", pady=(2, 5))
        row_out = ttk.Frame(c2, style="Card.TFrame")
        row_out.pack(fill="x", pady=(0, 6))
        ttk.Button(row_out, text="Destino…", command=self._choose_output).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(row_out, text="Abrir HTML", command=self._abrir_relatorio_html).pack(side="left")
        ttk.Checkbutton(c2, text="Exportar gráficos em PNG",
                        variable=self.export_png, command=self._toggle_png_dir).pack(anchor="w")
        self.png_entry = ttk.Entry(c2, textvariable=self.png_dir, state="disabled")
        self.png_entry.pack(fill="x", pady=(3, 4))
        self.png_button = ttk.Button(c2, text="Escolher pasta…",
                                     command=self._choose_png_dir, state="disabled")
        self.png_button.pack(fill="x", pady=(0, 7))
        ttk.Checkbutton(c2, text="Incluir análises de IA (HTML/PDF)",
                        variable=self.include_ai_export).pack(anchor="w", pady=(0, 6))
        ttk.Button(c2, text="Exportar citações (ABNT, APA…)",
                   style="Secondary.TButton",
                   command=self._exportar_citacoes).pack(fill="x", pady=(0, 5))
        ttk.Button(c2, text="Exportar recorte (.bib/.ris/.csv/.xlsx)",
                   command=self._exportar_dataset).pack(fill="x", pady=(0, 5))
        ttk.Button(c2, text="Exportar relatório PDF…",
                   command=self._exportar_pdf).pack(fill="x")

        # Bloco 3: Filtros combináveis (dropdown, inicia recolhido)
        self.filtros_badge = tk.StringVar(value="")
        c3 = self._novo_card_sidebar(inner, "3. Filtros", badge_var=self.filtros_badge,
                                     expanded=False, section_key="filtros")
        self._construir_filtros(c3)

        self.status = ttk.Label(inner, text="", style="Status.TLabel", wraplength=274)
        self.status.pack(anchor="w", padx=(4, 6), pady=(2, 8))

    # ---------------------------------------------------------------- filtros
    def _construir_filtros(self, parent):
        for rotulo, var in [
            ("Título", self.f_titulo),
            ("Autor", self.f_autor),
            ("Instituição", self.f_instituicao),
            ("Palavra-chave", self.f_palavra),
        ]:
            ttk.Label(parent, text=rotulo, style="CardMuted.TLabel").pack(anchor="w")
            entry = ttk.Entry(parent, textvariable=var)
            entry.pack(fill="x", pady=(1, 4))
            entry.bind("<KeyRelease>", self._agendar_filtro)

        # Faixa de anos + citações mínimas
        grid_f = ttk.Frame(parent, style="Card.TFrame")
        grid_f.pack(fill="x", pady=(2, 4))
        ttk.Label(grid_f, text="Ano mín.", style="CardMuted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(grid_f, text="Ano máx.", style="CardMuted.TLabel").grid(row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(grid_f, text="Cit. mín.", style="CardMuted.TLabel").grid(row=0, column=2, sticky="w", padx=(6, 0))
        for col_i, var in enumerate((self.f_ano_min, self.f_ano_max, self.f_cit_min)):
            e = ttk.Entry(grid_f, textvariable=var, width=8)
            e.grid(row=1, column=col_i, sticky="ew", padx=(0 if col_i == 0 else 6, 0), pady=(1, 0))
            e.bind("<KeyRelease>", self._agendar_filtro)
            grid_f.columnconfigure(col_i, weight=1)

        ttk.Label(parent, text="Ano exato", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_ano = ttk.Combobox(parent, textvariable=self.f_ano, state="readonly")
        self.combo_ano.pack(fill="x", pady=(1, 4))
        self.combo_ano.bind("<<ComboboxSelected>>", lambda e: self._refrescar())

        ttk.Label(parent, text="Veículo", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_venue = ttk.Combobox(parent, textvariable=self.f_venue, state="readonly")
        self.combo_venue.pack(fill="x", pady=(1, 4))
        self.combo_venue.bind("<<ComboboxSelected>>", lambda e: self._refrescar())

        ttk.Label(parent, text="Tipo de documento", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_tipo = ttk.Combobox(parent, textvariable=self.f_doc_type, state="readonly")
        self.combo_tipo.pack(fill="x", pady=(1, 4))
        self.combo_tipo.bind("<<ComboboxSelected>>", lambda e: self._refrescar())

        ttk.Label(parent, text="Idioma", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_lang = ttk.Combobox(parent, textvariable=self.f_language, state="readonly")
        self.combo_lang.pack(fill="x", pady=(1, 4))
        self.combo_lang.bind("<<ComboboxSelected>>", lambda e: self._refrescar())

        ttk.Label(parent, text="Triagem", style="CardMuted.TLabel").pack(anchor="w")
        self.combo_triage = ttk.Combobox(
            parent, textvariable=self.f_triage, state="readonly",
            values=("Todos", "Incluir", "Talvez", "Excluir", "Sem triagem"),
        )
        self.combo_triage.pack(fill="x", pady=(1, 6))
        self.combo_triage.bind("<<ComboboxSelected>>", lambda e: self._refrescar())

        ttk.Checkbutton(
            parent, text="Incluir resumos na nuvem/termos",
            variable=self.incluir_resumo, command=self._refrescar
        ).pack(anchor="w", pady=(0, 6))

        ttk.Button(parent, text="Limpar todos os filtros", command=self._limpar_filtros).pack(fill="x")

    def _safe_int(self, val: str):
        s = (val or "").strip()
        if not s:
            return None
        try:
            return int(s)
        except ValueError:
            return None

    def _criterios(self):
        ano_txt = self.f_ano.get()
        venue_txt = self.f_venue.get()
        tipo_txt = self.f_doc_type.get()
        lang_txt = self.f_language.get()
        tri_map = {"Incluir": "incluir", "Talvez": "talvez", "Excluir": "excluir", "Sem triagem": "__sem__"}
        tri_txt = tri_map.get(self.f_triage.get(), "")
        return {
            "titulo": self.f_titulo.get(),
            "autor": self.f_autor.get(),
            "instituicao": self.f_instituicao.get(),
            "palavra_chave": self.f_palavra.get(),
            "ano": int(ano_txt) if ano_txt not in ("", "Todos") else None,
            "ano_min": self._safe_int(self.f_ano_min.get()),
            "ano_max": self._safe_int(self.f_ano_max.get()),
            "citacoes_min": self._safe_int(self.f_cit_min.get()),
            "venue": "" if venue_txt in ("", "Todos") else venue_txt,
            "doc_type": "" if tipo_txt in ("", "Todos") else tipo_txt,
            "language": "" if lang_txt in ("", "Todos") else lang_txt,
            "triage": tri_txt,
        }

    def _filtros_ativos_lista(self) -> list[tuple[str, str]]:
        """Retorna [(chave, rótulo_exibição)] para renderizar chips removíveis."""
        items = []
        if self.f_titulo.get().strip():
            items.append(("titulo", f"Título: {self.f_titulo.get().strip()}"))
        if self.f_autor.get().strip():
            items.append(("autor", f"Autor: {self.f_autor.get().strip()}"))
        if self.f_instituicao.get().strip():
            items.append(("instituicao", f"Instituição: {self.f_instituicao.get().strip()}"))
        if self.f_palavra.get().strip():
            items.append(("palavra_chave", f"Termo: {self.f_palavra.get().strip()}"))
        if self.f_ano.get() not in ("", "Todos"):
            items.append(("ano", f"Ano: {self.f_ano.get()}"))
        if self.f_ano_min.get().strip():
            items.append(("ano_min", f"Ano ≥ {self.f_ano_min.get().strip()}"))
        if self.f_ano_max.get().strip():
            items.append(("ano_max", f"Ano ≤ {self.f_ano_max.get().strip()}"))
        if self.f_cit_min.get().strip():
            items.append(("cit_min", f"Cit. ≥ {self.f_cit_min.get().strip()}"))
        if self.f_venue.get() not in ("", "Todos"):
            items.append(("venue", f"Veículo: {self.f_venue.get()}"))
        if self.f_doc_type.get() not in ("", "Todos"):
            items.append(("doc_type", f"Tipo: {self.f_doc_type.get()}"))
        if self.f_language.get() not in ("", "Todos"):
            items.append(("language", f"Idioma: {self.f_language.get()}"))
        if self.f_triage.get() not in ("", "Todos"):
            items.append(("triage", f"Triagem: {self.f_triage.get()}"))
        return items

    def _remover_filtro(self, chave: str):
        mapping = {
            "titulo": (self.f_titulo, ""),
            "autor": (self.f_autor, ""),
            "instituicao": (self.f_instituicao, ""),
            "palavra_chave": (self.f_palavra, ""),
            "ano": (self.f_ano, "Todos"),
            "ano_min": (self.f_ano_min, ""),
            "ano_max": (self.f_ano_max, ""),
            "cit_min": (self.f_cit_min, ""),
            "venue": (self.f_venue, "Todos"),
            "doc_type": (self.f_doc_type, "Todos"),
            "language": (self.f_language, "Todos"),
            "triage": (self.f_triage, "Todos"),
        }
        if chave in mapping:
            var, val = mapping[chave]
            var.set(val)
            self._refrescar()

    def _aplicar_cross_filter(self, filtros: dict):
        """Chamado ao clicar em barras/heatmap/nós da rede."""
        for k, v in filtros.items():
            if k == "ano":
                self.f_ano.set(str(v) if v else "Todos")
            elif k == "autor":
                self.f_autor.set(str(v))
            elif k == "venue":
                self.f_venue.set(str(v) if v else "Todos")
            elif k == "palavra_chave":
                self.f_palavra.set(str(v))
            elif k == "instituicao":
                self.f_instituicao.set(str(v))
        self._refrescar()

    def _selecionar_ref_por_grafico(self, ref):
        """Abre a aba Referências focada no item clicado em um gráfico."""
        self.notebook.select(self.tabela_tab)
        self._mostrar_detalhe_ref(ref)
        for iid, item in self._tree_ref_map.items():
            if item is ref:
                self.tree.selection_set(iid)
                self.tree.see(iid)
                break

    def _atualizar_chips_filtros(self):
        ativos = self._filtros_ativos_lista()
        n = len(ativos)
        self.filtros_badge.set(f"{n} ativo{'s' if n > 1 else ''}" if n else "")

        for w in self.chips_bar.winfo_children():
            w.destroy()
        if not ativos:
            return
        tk.Label(self.chips_bar, text="Filtros ativos:", bg=cor("painel"),
                 fg=cor("texto_suave"), font=(FONTE, 8, "bold")).pack(side="left", padx=(0, 6))
        for chave, texto in ativos:
            curto = texto if len(texto) <= 34 else texto[:33] + "…"
            btn = tk.Button(
                self.chips_bar, text=f"{curto}  ✕",
                command=lambda k=chave: self._remover_filtro(k),
                bg=cor("card"), fg=cor("primaria"),
                activebackground=cor("grade"), activeforeground=cor("texto"),
                highlightbackground=cor("primaria"), highlightthickness=1,
                bd=0, relief="flat", padx=8, pady=2,
                font=(FONTE, 8, "bold"), cursor="hand2"
            )
            btn.pack(side="left", padx=(0, 5), pady=2)
        ttk.Button(self.chips_bar, text="Limpar", command=self._limpar_filtros).pack(
            side="left", padx=(4, 0)
        )

    def _agendar_filtro(self, _event=None):
        if self._filtro_job is not None:
            self.after_cancel(self._filtro_job)
        self._filtro_job = self.after(300, self._refrescar)

    def _limpar_filtros(self):
        self.f_titulo.set("")
        self.f_autor.set("")
        self.f_instituicao.set("")
        self.f_palavra.set("")
        self.f_ano.set("Todos")
        self.f_ano_min.set("")
        self.f_ano_max.set("")
        self.f_cit_min.set("")
        self.f_venue.set("Todos")
        self.f_doc_type.set("Todos")
        self.f_language.set("Todos")
        self.f_triage.set("Todos")
        self._refrescar()

    def _atualizar_combos_filtros(self):
        self.combo_ano["values"] = ["Todos"] + [str(a) for a in anos_disponiveis(self._refs)]
        self.combo_venue["values"] = ["Todos"] + venues_disponiveis(self._refs)
        self.combo_tipo["values"] = ["Todos"] + doc_types_disponiveis(self._refs)
        self.combo_lang["values"] = ["Todos"] + idiomas_disponiveis(self._refs)

    # ------------------------------------------------------------ atualização
    def _refrescar(self):
        self._atualizar_chips_filtros()
        if not self._refs:
            return
        filtradas = aplicar_filtros(self._refs, **self._criterios())
        self._filtradas_atuais = filtradas
        stats = compute_stats(filtradas)
        self._atualizar_kpis(stats)
        self._renderizar_graficos_interativos(filtradas, self.graficos_inner,
                                              CHART_BUILDERS, self._chart_widgets)
        self._cit_dirty = True
        self._adv_dirty = True
        cur_tab = self.notebook.select()
        if cur_tab == str(self.cit_tab):
            self._renderizar_aba_citacoes()
        elif cur_tab == str(self.adv_tab):
            self._renderizar_aba_avancada()
        self._preencher_tabela()
        self.network_view.set_refs(filtradas)
        self.status.config(
            text=f"Mostrando {len(filtradas)} de {len(self._refs)} referências{self._info_export}"
        )

    def _atualizar_kpis(self, stats: dict):
        periodo = f'{stats["ano_inicial"]}–{stats["ano_final"]}' if stats["ano_inicial"] else "-"
        citacoes = stats["citacoes_total"] if stats["citacoes_total"] is not None else "-"
        media = stats["media_citacoes"] if stats["media_citacoes"] is not None else "-"
        self._stats_labels["total"].config(text=str(stats["total"]))
        self._stats_labels["autores"].config(text=str(stats["autores"]))
        self._stats_labels["periodo"].config(text=periodo)
        self._stats_labels["citacoes"].config(text=str(citacoes))
        self._stats_labels["media"].config(text=str(media))

        self._sec_labels["h_index"].config(
            text=f"Índice h: {stats['h_index'] if stats['h_index'] is not None else '-'}")
        self._sec_labels["i10"].config(
            text=f"i10: {stats['i10_index'] if stats['i10_index'] is not None else '-'}")
        self._sec_labels["med_aut"].config(text=f"Méd. autores: {stats['media_autores']}")
        self._sec_labels["coaut"].config(text=f"Coautoria: {stats['pct_coautoria']}%")
        cagr_txt = f"{stats['cagr']:+.1f}%/ano" if stats["cagr"] is not None else "-"
        self._sec_labels["cagr"].config(text=f"Crescimento: {cagr_txt}")

    def _renderizar_graficos_interativos(self, refs: list, container, builders, widget_list: list):
        for w in widget_list:
            try:
                w.destroy()
            except tk.TclError:
                pass
        widget_list.clear()
        for child in container.winfo_children():
            child.destroy()

        if not refs:
            tk.Label(container,
                     text="Nenhuma referência corresponde aos filtros ativos.",
                     bg=cor("painel"), fg=cor("texto_suave"),
                     font=(FONTE, 11)).pack(pady=48)
            return

        inc_resumo = bool(self.incluir_resumo.get())
        for title, slug, builder in builders:
            allow_top = slug in {
                "publicacoes_por_ano", "autores_mais_publicados", "termos_frequentes",
                "periodicos_e_eventos", "mais_citadas",
                "autores_mais_citados", "citacoes_por_ano", "citacoes_por_pais",
                "termos_mais_citados",
                "evolucao_tematica", "heatmap_autor_ano", "coocorrencia_palavras",
            }
            allow_all_opt = slug in ("publicacoes_por_ano", "citacoes_por_ano")
            allow_txt = (slug == "nuvem_de_palavras")
            allow_log = slug in {
                "mais_citadas", "citacoes_vs_ano", "autores_mais_citados",
                "citacoes_por_ano", "citacoes_por_pais", "mapa_citacoes_pais",
                "termos_mais_citados",
            }
            if slug in ("publicacoes_por_ano", "citacoes_por_ano"):
                default_n = "Tudo"
            elif slug == "evolucao_tematica":
                default_n = 6
            elif slug in ("termos_frequentes", "termos_mais_citados", "coocorrencia_palavras"):
                default_n = 15
            else:
                default_n = 10
            card = InteractiveChartCard(
                container,
                title=title,
                slug=slug,
                builder=builder,
                refs=refs,
                on_cross_filter=self._aplicar_cross_filter,
                on_select_ref=self._selecionar_ref_por_grafico,
                allow_top_n=allow_top,
                allow_all_option=allow_all_opt,
                allow_log=allow_log,
                allow_export_txt=allow_txt,
                default_top_n=default_n,
                incluir_resumo=inc_resumo,
                font_title=FONTE_TITULO,
                font_ui=FONTE,
                on_status=lambda msg: self.status.config(text=msg),
                ai_entry=self._ai_analyses.get(slug),
                on_request_ai=self._analisar_grafico_com_ia,
            )
            if card.has_data():
                card.pack(fill="x", padx=6, pady=(0, 12))
                widget_list.append(card)
            else:
                card.destroy()

        if not widget_list:
            tk.Label(container,
                     text="Dados insuficientes para os gráficos desta aba com o recorte atual.",
                     bg=cor("painel"), fg=cor("texto_suave"),
                     font=(FONTE, 10)).pack(pady=44)

    def _renderizar_aba_citacoes(self):
        if not self._cit_dirty:
            return
        self._cit_dirty = False
        self._renderizar_graficos_interativos(
            self._filtradas_atuais, self.cit_inner, CITATION_CHART_BUILDERS, self._cit_widgets
        )

    def _renderizar_aba_avancada(self):
        if not self._adv_dirty:
            return
        self._adv_dirty = False
        self._renderizar_graficos_interativos(
            self._filtradas_atuais, self.adv_inner, ADVANCED_CHART_BUILDERS, self._adv_widgets
        )

    def _on_tab_changed(self, _event=None):
        if not self._refs:
            return
        cur = self.notebook.select()
        if cur == str(self.cit_tab):
            self._renderizar_aba_citacoes()
        elif cur == str(self.adv_tab):
            self._renderizar_aba_avancada()

    # ---------------------------------------------------------------- arquivos
    def _choose_input(self):
        paths = filedialog.askopenfilenames(
            title="Selecione uma ou mais bibliotecas exportadas",
            filetypes=[("Bibliotecas e exportações", "*.bib *.ris *.csv *.txt *.xlsx *.xls"),
                       ("BibTeX / Zotero / Mendeley", "*.bib"),
                       ("RIS", "*.ris"), ("CSV / Zotero / Mendeley", "*.csv"),
                       ("Texto", "*.txt"), ("Excel", "*.xlsx *.xls"),
                       ("Todos os arquivos", "*.*")]
        )
        if paths:
            self._source_files = list(paths)
            self.input_path.set("; ".join(paths))
            base = os.path.splitext(paths[0])[0]
            self.output_path.set(base + "_relatorio.html")
            self.png_dir.set(base + "_graficos")

    def _adicionar_arquivos(self):
        paths = filedialog.askopenfilenames(
            title="Adicionar e mesclar arquivos à biblioteca atual",
            filetypes=[("Bibliotecas e exportações", "*.bib *.ris *.csv *.txt *.xlsx *.xls"),
                       ("Todos os arquivos", "*.*")]
        )
        if not paths:
            return
        try:
            novas = load_multiple_references(list(paths))
        except Exception as exc:
            messagebox.showerror("Erro ao importar", str(exc), parent=self)
            return
        self._source_files.extend(paths)
        self._refs.extend(novas)
        self.input_path.set("; ".join(dict.fromkeys(self._source_files)))
        if not self.output_path.get().strip():
            base = os.path.splitext(paths[0])[0]
            self.output_path.set(base + "_relatorio.html")
        self._atualizar_combos_filtros()
        self._info_export = f" · +{len(novas)} mescladas"
        self._refrescar()
        dups = find_duplicates(self._refs)
        if dups:
            if messagebox.askyesno(
                "Duplicatas encontradas",
                f"Foram detectados {len(dups)} grupo(s) de possíveis duplicatas.\n"
                "Deseja abrir a revisão de duplicatas agora?",
                parent=self,
            ):
                self._abrir_dedup_dialog()

    def _choose_output(self):
        path = filedialog.asksaveasfilename(
            title="Salvar relatório HTML", defaultextension=".html",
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

    def _abrir_relatorio_html(self):
        path = self._last_report_path or self.output_path.get().strip()
        if not path or not os.path.exists(path):
            if not self._refs:
                messagebox.showwarning("Atenção", "Carregue uma biblioteca primeiro.", parent=self)
                return
            path = os.path.join(self._temp_dir, "relatorio_interativo.html")
            generate_report(
                self._filtradas_atuais or self._refs,
                path,
                source_name=os.path.basename(self._source_files[0]) if self._source_files else "Biblioteca",
                ai_analyses=self._ai_analyses,
                include_ai=bool(self.include_ai_export.get()),
            )
            self._last_report_path = path
        webbrowser.open("file://" + os.path.abspath(path))

    # --------------------------------------------------------- exportação PDF
    def _exportar_pdf(self):
        alvo = self._filtradas_atuais or self._refs
        if not alvo:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca antes de exportar o PDF.", parent=self)
            return
        sugestao = "scholar_viz_relatorio.pdf"
        if self._source_files:
            base = os.path.splitext(os.path.basename(self._source_files[0]))[0]
            sugestao = f"{base}_relatorio.pdf"
        path = filedialog.asksaveasfilename(
            title="Exportar relatório em PDF",
            defaultextension=".pdf",
            initialfile=sugestao,
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not path:
            return
        source_label = ", ".join(os.path.basename(p) for p in self._source_files) or "Biblioteca"
        filtros_txt = [lbl for _k, lbl in self._filtros_ativos_lista()]
        inc_ai = bool(self.include_ai_export.get())
        inc_res = bool(self.incluir_resumo.get())
        ai_snap = dict(self._ai_analyses)
        self.status.config(text="Gerando relatório PDF multipágina…")

        def worker():
            try:
                generate_pdf_report(
                    alvo,
                    path,
                    source_name=source_label,
                    ai_analyses=ai_snap,
                    include_ai=inc_ai,
                    include_advanced=True,
                    incluir_resumo=inc_res,
                    active_filters=filtros_txt,
                )
                self.after(0, self._on_pdf_saved, path)
            except Exception as exc:
                self.after(0, self._on_error, exc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_pdf_saved(self, path: str):
        self.status.config(text=f"Relatório PDF salvo: {os.path.basename(path)}")
        if messagebox.askyesno(
            "PDF exportado",
            f"Relatório PDF gerado com sucesso em:\n{path}\n\nDeseja abrir o arquivo agora?",
            parent=self,
        ):
            webbrowser.open("file://" + os.path.abspath(path))

    # ------------------------------------------------------------ IA (API key)
    def _abrir_config_ia(self, on_saved=None):
        dlg = tk.Toplevel(self)
        dlg.title("Configurar IA (API key)")
        dlg.geometry("590x510")
        dlg.configure(bg=cor("painel"))
        dlg.transient(self)
        dlg.grab_set()

        card = tk.Frame(dlg, bg=cor("card"), highlightbackground=cor("grade"),
                        highlightthickness=1, bd=0)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        ttk.Label(card, text="Conectar provedor de IA", style="Secao.TLabel").pack(
            anchor="w", padx=16, pady=(14, 2))
        ttk.Label(
            card,
            text="Escolha seu provedor e informe a API key para gerar interpretações contextuais "
                 "embaixo de cada gráfico (exportáveis para HTML e PDF).",
            style="CardMuted.TLabel", wraplength=490
        ).pack(anchor="w", padx=16, pady=(0, 12))

        form = ttk.Frame(card, style="Card.TFrame")
        form.pack(fill="x", padx=16)

        prov_keys = list(PROVIDERS.keys())
        prov_labels = [PROVIDERS[k]["label"] for k in prov_keys]
        label_to_key = {PROVIDERS[k]["label"]: k for k in prov_keys}

        var_prov = tk.StringVar(value=PROVIDERS.get(self._ai_config.provider, PROVIDERS["openai"])["label"])
        var_model = tk.StringVar(value=self._ai_config.model)
        var_key = tk.StringVar(value=self._ai_config.api_key)
        var_url = tk.StringVar(value=self._ai_config.base_url or PROVIDERS.get(self._ai_config.provider, PROVIDERS["openai"])["base_url"])
        var_remember = tk.BooleanVar(value=bool(self._ai_config.remember_key))
        var_show = tk.BooleanVar(value=False)

        ttk.Label(form, text="Provedor", style="CardMuted.TLabel").pack(anchor="w")
        cb_prov = ttk.Combobox(form, textvariable=var_prov, values=prov_labels, state="readonly")
        cb_prov.pack(fill="x", pady=(2, 8))

        ttk.Label(form, text="Modelo (escolha na lista, busque da API ou digite qualquer ID novo)",
                  style="CardMuted.TLabel").pack(anchor="w")
        model_row = ttk.Frame(form, style="Card.TFrame")
        model_row.pack(fill="x", pady=(2, 8))
        cb_model = ttk.Combobox(model_row, textvariable=var_model,
                                values=PROVIDERS.get(self._ai_config.provider, PROVIDERS["openai"])["models"])
        cb_model.pack(side="left", fill="x", expand=True)
        btn_fetch = ttk.Button(model_row, text="Atualizar modelos")
        btn_fetch.pack(side="left", padx=(6, 0))

        ttk.Label(form, text="API Key", style="CardMuted.TLabel").pack(anchor="w")
        key_row = ttk.Frame(form, style="Card.TFrame")
        key_row.pack(fill="x", pady=(2, 8))
        ent_key = ttk.Entry(key_row, textvariable=var_key, show="•")
        ent_key.pack(side="left", fill="x", expand=True)
        ttk.Checkbutton(
            key_row, text="Mostrar", variable=var_show,
            command=lambda: ent_key.config(show="" if var_show.get() else "•")
        ).pack(side="left", padx=(8, 0))

        ttk.Label(form, text="Endpoint / Base URL (opcional para provedores padrão)",
                  style="CardMuted.TLabel").pack(anchor="w")
        ttk.Entry(form, textvariable=var_url).pack(fill="x", pady=(2, 8))

        ttk.Checkbutton(
            form,
            text="Lembrar chave neste computador (~/.config/scholar-viz, permissão 0600)",
            variable=var_remember,
        ).pack(anchor="w", pady=(2, 6))

        ttk.Label(
            form,
            text="Compatível com modelos mais recentes (raciocínio, max_completion_tokens e busca ao vivo). "
                 "Sua chave nunca é salva em .sviz, HTML ou PDF.",
            style="CardMuted.TLabel", wraplength=520
        ).pack(anchor="w", pady=(0, 8))

        status_lbl = tk.Label(card, text="", bg=cor("card"), fg=cor("texto_suave"),
                              font=(FONTE, 8, "bold"), wraplength=490, justify="left")
        status_lbl.pack(anchor="w", padx=16, pady=(2, 8))

        def _on_prov_change(_e=None):
            pk = label_to_key.get(var_prov.get(), "openai")
            spec = PROVIDERS[pk]
            cb_model["values"] = spec["models"]
            var_model.set(spec["default_model"])
            var_url.set(spec["base_url"])

        cb_prov.bind("<<ComboboxSelected>>", _on_prov_change)

        def _build_cfg():
            pk = label_to_key.get(var_prov.get(), "openai")
            return AIConfig(
                provider=pk,
                model=var_model.get().strip(),
                api_key=var_key.get().strip(),
                base_url=var_url.get().strip(),
                remember_key=bool(var_remember.get()),
            )

        def _buscar_modelos():
            cfg = _build_cfg()
            btn_fetch.config(state="disabled", text="Buscando…")
            status_lbl.config(text=f"Consultando modelos disponíveis em {cfg.provider_label()}…",
                              fg=cor("texto_suave"))

            def wk():
                try:
                    models = fetch_available_models(cfg)

                    def _ok():
                        btn_fetch.config(state="normal", text="Atualizar modelos")
                        cb_model["values"] = models
                        if var_model.get().strip() not in models and models:
                            var_model.set(models[0])
                        status_lbl.config(
                            text=f"{len(models)} modelo(s) carregado(s) diretamente da API de {cfg.provider_label()}.",
                            fg="#0D9488",
                        )

                    self.after(0, _ok)
                except Exception as exc:
                    def _err(e=exc):
                        btn_fetch.config(state="normal", text="Atualizar modelos")
                        status_lbl.config(text=f"Não foi possível listar modelos: {e}", fg="#DC2626")
                    self.after(0, _err)

            threading.Thread(target=wk, daemon=True).start()

        btn_fetch.config(command=_buscar_modelos)

        def _testar():
            cfg = _build_cfg()
            status_lbl.config(text="Testando conexão…", fg=cor("texto_suave"))
            def wk():
                try:
                    resp = test_ai_connection(cfg)
                    self.after(0, lambda: status_lbl.config(
                        text=f"Sucesso: {resp[:100]}", fg="#0D9488"))
                except Exception as exc:
                    self.after(0, lambda e=exc: status_lbl.config(
                        text=f"Falha: {e}", fg="#DC2626"))
            threading.Thread(target=wk, daemon=True).start()

        def _salvar():
            cfg = _build_cfg()
            self._ai_config = cfg
            save_ai_config(cfg)
            self.status.config(text=f"IA configurada: {cfg.provider_label()} ({cfg.model})")
            dlg.destroy()
            if on_saved:
                on_saved()

        bar = ttk.Frame(card, style="Card.TFrame")
        bar.pack(fill="x", side="bottom", padx=16, pady=(0, 14))
        ttk.Button(bar, text="Salvar", style="Primary.TButton", command=_salvar).pack(side="right")
        ttk.Button(bar, text="Cancelar", command=dlg.destroy).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="Testar conexão", command=_testar).pack(side="left")

    def _analisar_grafico_com_ia(self, card: InteractiveChartCard):
        if not self._ai_config.is_ready():
            self._abrir_config_ia(on_saved=lambda: self._analisar_grafico_com_ia(card))
            return
        refs = list(card.refs)
        stats = compute_stats(refs)
        slug = card.slug
        title = card.title_text
        top_n = card.get_current_top_n()
        inc_res = bool(self.incluir_resumo.get())
        cfg = self._ai_config

        card.set_ai_loading(True)
        self.status.config(text=f"Gerando análise por IA para '{title}'…")

        def worker():
            try:
                entry = generate_chart_analysis(
                    cfg, slug, title, refs, stats, top_n=top_n, incluir_resumo=inc_res
                )
                self.after(0, self._on_chart_ai_done, card, slug, entry)
            except Exception as exc:
                self.after(0, self._on_chart_ai_error, card, title, exc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_chart_ai_done(self, card: InteractiveChartCard, slug: str, entry: dict):
        self._ai_analyses[slug] = entry
        try:
            if card.winfo_exists():
                card.set_ai_analysis(entry)
        except tk.TclError:
            pass
        self.status.config(text=f"Análise por IA concluída ({entry.get('provider_label', 'IA')}).")

    def _on_chart_ai_error(self, card: InteractiveChartCard, title: str, exc: Exception):
        try:
            if card.winfo_exists():
                card.set_ai_error(str(exc))
        except tk.TclError:
            pass
        self.status.config(text=f"Falha na IA em '{title}'.")

    def _analisar_todos_com_ia(self):
        if not self._refs:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca primeiro.", parent=self)
            return
        if not self._ai_config.is_ready():
            self._abrir_config_ia(on_saved=self._analisar_todos_com_ia)
            return
        if self._ai_batch_running:
            messagebox.showinfo("Em andamento", "Já existe uma análise em lote em execução.", parent=self)
            return
        # Garante que os cards das abas Citações e Avançada também existam
        if self._cit_dirty:
            self._renderizar_aba_citacoes()
        if self._adv_dirty:
            self._renderizar_aba_avancada()
        cards = list(self._chart_widgets) + list(self._cit_widgets) + list(self._adv_widgets)
        if not cards:
            return
        cfg = self._ai_config
        refs = list(self._filtradas_atuais or self._refs)
        stats = compute_stats(refs)
        inc_res = bool(self.incluir_resumo.get())
        self._ai_batch_running = True
        for c in cards:
            try:
                c.set_ai_loading(True)
            except tk.TclError:
                pass
        self.status.config(text=f"Analisando 0/{len(cards)} gráficos com {cfg.provider_label()}…")

        def worker():
            ok_count = 0
            err_count = 0
            for idx, c in enumerate(cards, start=1):
                try:
                    entry = generate_chart_analysis(
                        cfg, c.slug, c.title_text, refs, stats,
                        top_n=c.get_current_top_n(), incluir_resumo=inc_res,
                    )
                    self.after(0, self._on_chart_ai_done, c, c.slug, entry)
                    ok_count += 1
                except Exception as exc:
                    self.after(0, self._on_chart_ai_error, c, c.title_text, exc)
                    err_count += 1
                self.after(0, lambda i=idx, tot=len(cards): self.status.config(
                    text=f"Analisando {i}/{tot} gráficos com {cfg.provider_label()}…"
                ))
            def _finish():
                self._ai_batch_running = False
                self.status.config(
                    text=f"Análise em lote finalizada: {ok_count} concluído(s), {err_count} falha(s)."
                )
            self.after(0, _finish)

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------ atualização
    def _agendar_checagem_atualizacoes(self):
        if self._update_timer_id is not None:
            try:
                self.after_cancel(self._update_timer_id)
            except tk.TclError:
                pass
        self._update_timer_id = self.after(
            600_000, self._ciclo_checagem_atualizacoes
        )

    def _ciclo_checagem_atualizacoes(self):
        self._verificar_atualizacoes(silent=True)
        self._agendar_checagem_atualizacoes()

    def _verificar_atualizacoes(self, silent: bool = True):
        def worker():
            info = check_for_updates(__version__, manual=not silent)
            try:
                self.after(0, self._on_update_checked, info, silent)
            except (RuntimeError, tk.TclError):
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _on_update_checked(self, info: dict, silent: bool):
        self._update_info = info
        if silent:
            if info.get("error") or not info.get("has_update"):
                return
            token = info.get("latest_version") if info.get("update_kind") == "release" else info.get("remote_sha")
            if token and token == self._last_notified_update:
                return
            self._last_notified_update = token or ""
            self._mostrar_banner_update(info)
        else:
            self._abrir_dialogo_atualizacao(info)

    def _mostrar_banner_update(self, info: dict):
        if info.get("update_kind") == "release":
            msg = f"Nova versão disponível: v{info['latest_version']} (você está na v{__version__})."
        else:
            short = (info.get("remote_sha") or "")[:7]
            desc = (info.get("remote_message") or "Atualização enviada ao repositório")[:70]
            msg = f"Nova atualização no repositório ({short}): {desc}"
        ub_bg = "#1E3A8A" if self.escuro else "#DBEAFE"
        ub_fg = "#EFF6FF" if self.escuro else "#1E3A8A"
        self.update_banner.configure(bg=ub_bg, highlightbackground="#60A5FA")
        self.update_banner_lbl.configure(text=msg, bg=ub_bg, fg=ub_fg)
        if not self._update_banner_visible:
            self.update_banner.pack(side="top", fill="x", before=self._body_frame)
            self._update_banner_visible = True

    def _ocultar_banner_update(self):
        if self._update_banner_visible:
            self.update_banner.pack_forget()
            self._update_banner_visible = False

    def _abrir_dialogo_atualizacao(self, info: dict | None):
        if info is None:
            self._verificar_atualizacoes(silent=False)
            return
        dlg = tk.Toplevel(self)
        dlg.title("Atualização do Scholar Viz")
        dlg.geometry("540x360")
        dlg.configure(bg=cor("painel"))
        dlg.transient(self)
        dlg.grab_set()

        card = tk.Frame(dlg, bg=cor("card"), highlightbackground=cor("grade"),
                        highlightthickness=1, bd=0)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        git_info = get_local_git_info()
        local_line = f"Versão instalada: v{__version__}"
        if git_info.get("is_git_repo"):
            local_line += f" (commit {git_info.get('short_sha', '')} · {git_info.get('branch', '')})"

        if info.get("error"):
            titulo = "Não foi possível verificar atualizações"
            detalhe = f"Erro de conexão: {info['error']}"
        elif info.get("has_update") and info.get("update_kind") == "release":
            titulo = f"Nova versão disponível: v{info['latest_version']}"
            detalhe = info.get("release_notes") or "Uma nova release foi publicada no GitHub."
        elif info.get("has_update") and info.get("update_kind") == "commit":
            short = (info.get("remote_sha") or "")[:7]
            titulo = f"Nova atualização disponível no repositório ({short})"
            detalhe = (
                f"Último envio em main ({info.get('remote_date', '')}):\n"
                f"{info.get('remote_message', '')}"
            )
        else:
            titulo = "Seu Scholar Viz está atualizado"
            rem = (info.get("remote_sha") or "")[:7]
            detalhe = "Nenhuma nova versão ou commit pendente em main."
            if rem:
                detalhe += f"\nÚltimo commit verificado: {rem}"

        ttk.Label(card, text=titulo, style="Secao.TLabel").pack(anchor="w", padx=16, pady=(14, 4))
        ttk.Label(card, text=local_line, style="CardMuted.TLabel").pack(anchor="w", padx=16, pady=(0, 8))

        box = tk.Text(card, height=8, wrap="word", font=(FONTE, 9),
                      bg=cor("painel"), fg=cor("texto"), bd=0, padx=10, pady=8)
        box.insert("1.0", detalhe)
        box.config(state="disabled")
        box.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        bar = ttk.Frame(card, style="Card.TFrame")
        bar.pack(fill="x", padx=16, pady=(0, 14))
        ttk.Button(bar, text="Fechar", command=dlg.destroy).pack(side="right")
        ttk.Button(bar, text="Abrir no GitHub",
                   command=lambda: webbrowser.open(info.get("release_url") or REPO_URL)).pack(side="right", padx=(0, 6))

        if info.get("has_update"):
            if info.get("is_git_repo") and info.get("update_kind") == "commit":
                def _atualizar_git():
                    if not messagebox.askyesno(
                        "Confirmar atualização",
                        "O Scholar Viz executará 'git pull --ff-only origin main' para atualizar o programa.\nDeseja continuar?",
                        parent=dlg,
                    ):
                        return
                    ok, msg = perform_git_update(info["repo_dir"])
                    if ok:
                        self._ocultar_banner_update()
                        if messagebox.askyesno(
                            "Atualizado!",
                            f"Programa atualizado com sucesso:\n{msg}\n\nReiniciar o Scholar Viz agora?",
                            parent=dlg,
                        ):
                            dlg.destroy()
                            self._nova_janela()
                            self.destroy()
                    else:
                        messagebox.showwarning("Atualização não aplicada", msg, parent=dlg)
                ttk.Button(bar, text="Atualizar agora (Git)", style="Primary.TButton",
                           command=_atualizar_git).pack(side="left")
            elif info.get("download_url"):
                def _baixar():
                    fname = os.path.basename(info["download_url"]) or "ScholarViz_update"
                    dest = filedialog.asksaveasfilename(
                        parent=dlg, title="Salvar atualização", initialfile=fname
                    )
                    if not dest:
                        return
                    try:
                        download_release_asset(info["download_url"], dest)
                        messagebox.showinfo("Download concluído", f"Arquivo salvo em:\n{dest}", parent=dlg)
                    except Exception as exc:
                        messagebox.showerror("Erro no download", str(exc), parent=dlg)
                ttk.Button(bar, text="Baixar atualização", style="Primary.TButton",
                           command=_baixar).pack(side="left")
        else:
            def _recheck():
                dlg.destroy()
                self._verificar_atualizacoes(silent=False)
            ttk.Button(bar, text="Verificar novamente", command=_recheck).pack(side="left")

    # ------------------------------------------------------------ projetos .sviz
    def _salvar_projeto(self):
        if not self._refs:
            messagebox.showwarning("Atenção", "Não há referências carregadas para salvar.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            title="Salvar projeto Scholar Viz",
            defaultextension=".sviz",
            filetypes=[("Projeto Scholar Viz", "*.sviz"), ("JSON", "*.json")],
        )
        if not path:
            return
        filtros = {
            "titulo": self.f_titulo.get(), "autor": self.f_autor.get(),
            "instituicao": self.f_instituicao.get(), "palavra_chave": self.f_palavra.get(),
            "ano": self.f_ano.get(), "ano_min": self.f_ano_min.get(),
            "ano_max": self.f_ano_max.get(), "cit_min": self.f_cit_min.get(),
            "venue": self.f_venue.get(), "doc_type": self.f_doc_type.get(),
            "language": self.f_language.get(), "triage": self.f_triage.get(),
        }
        settings = {
            "escuro": self.escuro,
            "incluir_resumo": self.incluir_resumo.get(),
            "include_ai_export": self.include_ai_export.get(),
        }
        save_project(path, self._refs, filters=filtros, settings=settings,
                     source_files=self._source_files, ai_analyses=self._ai_analyses)
        self.status.config(text=f"Projeto salvo: {os.path.basename(path)}")

    def _abrir_projeto(self):
        path = filedialog.askopenfilename(
            title="Abrir projeto Scholar Viz",
            filetypes=[("Projeto Scholar Viz", "*.sviz"), ("JSON", "*.json")],
        )
        if not path:
            return
        try:
            proj = load_project(path)
        except Exception as exc:
            messagebox.showerror("Erro ao abrir projeto", str(exc), parent=self)
            return
        self._refs = proj["references"]
        self._checked_delete_ids.clear()
        self._selected_ref = None
        self._source_files = proj["source_files"]
        self.input_path.set("; ".join(self._source_files) if self._source_files else path)
        f = proj["filters"]
        self.f_titulo.set(f.get("titulo", ""))
        self.f_autor.set(f.get("autor", ""))
        self.f_instituicao.set(f.get("instituicao", ""))
        self.f_palavra.set(f.get("palavra_chave", ""))
        self.f_ano.set(f.get("ano", "Todos"))
        self.f_ano_min.set(f.get("ano_min", ""))
        self.f_ano_max.set(f.get("ano_max", ""))
        self.f_cit_min.set(f.get("cit_min", ""))
        self.f_venue.set(f.get("venue", "Todos"))
        self.f_doc_type.set(f.get("doc_type", "Todos"))
        self.f_language.set(f.get("language", "Todos"))
        self.f_triage.set(f.get("triage", "Todos"))
        self.incluir_resumo.set(bool(proj["settings"].get("incluir_resumo", False)))
        self.include_ai_export.set(bool(proj["settings"].get("include_ai_export", True)))
        self._ai_analyses = dict(proj.get("ai_analyses") or {})
        want_dark = bool(proj["settings"].get("escuro", self.escuro))
        if want_dark != self.escuro:
            self.escuro = want_dark
            set_dark_mode(want_dark)
        self._atualizar_combos_filtros()
        self._info_export = f" · projeto {os.path.basename(path)}"
        self._aplicar_tema()

    # ------------------------------------------------------------ deduplicação
    def _abrir_dedup_dialog(self):
        if not self._refs:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca primeiro.", parent=self)
            return
        grupos = find_duplicates(self._refs)
        if not grupos:
            messagebox.showinfo("Deduplicação", "Nenhuma duplicata encontrada!", parent=self)
            return
        dlg = tk.Toplevel(self)
        dlg.title(f"Duplicatas detectadas ({len(grupos)} grupos)")
        dlg.geometry("840x560")
        dlg.minsize(680, 420)
        dlg.configure(bg=cor("painel"))
        dlg.transient(self)
        dlg.grab_set()

        ttk.Label(
            dlg,
            text=f"Foram encontrados {len(grupos)} grupo(s) de possíveis duplicatas. "
                 "Selecione os grupos que deseja mesclar (ou use 'Selecionar tudo'). "
                 "Ao clicar em Deduplicar, os registros são mesclados preservando a maior quantidade de informações.",
            wraplength=800,
        ).pack(anchor="w", padx=14, pady=(12, 8))

        group_vars = [tk.BooleanVar(value=False) for _ in grupos]
        sel_info_var = tk.StringVar()

        top_bar = ttk.Frame(dlg)
        top_bar.pack(fill="x", padx=14, pady=(0, 8))

        outer = tk.Frame(dlg, bg=cor("card"), highlightbackground=cor("grade"), highlightthickness=1)
        outer.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        canvas = tk.Canvas(outer, bg=cor("card"), highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        inner = tk.Frame(canvas, bg=cor("card"))
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))

        def _on_dedup_wheel(ev):
            if ev.num == 4:
                canvas.yview_scroll(-3, "units")
            elif ev.num == 5:
                canvas.yview_scroll(3, "units")
            elif getattr(ev, "delta", 0):
                canvas.yview_scroll(-int(ev.delta / 120) * 3 if abs(ev.delta) >= 120 else (-1 if ev.delta > 0 else 1), "units")

        canvas.bind("<Enter>", lambda _e: (
            canvas.bind_all("<MouseWheel>", _on_dedup_wheel),
            canvas.bind_all("<Button-4>", _on_dedup_wheel),
            canvas.bind_all("<Button-5>", _on_dedup_wheel),
        ))
        canvas.bind("<Leave>", lambda _e: (
            canvas.unbind_all("<MouseWheel>"),
            canvas.unbind_all("<Button-4>"),
            canvas.unbind_all("<Button-5>"),
            self._vincular_scroll_global(),
        ))

        def _describe_ref_fields(r) -> str:
            filled = []
            if r.authors:
                filled.append("Autores")
            if r.venue:
                filled.append("Local")
            if r.doc_type:
                filled.append(r.doc_type)
            if r.country:
                filled.append(r.country)
            if r.citations is not None:
                filled.append(f"{r.citations} cit.")
            if r.doi:
                filled.append("DOI")
            if r.abstract:
                filled.append("Resumo")
            if r.keywords:
                filled.append(f"{len(r.keywords)} kw")
            return " · ".join(filled) if filled else "Metadados mínimos"

        bar = ttk.Frame(dlg)
        bar.pack(fill="x", padx=14, pady=(0, 12))
        btn_dedup = ttk.Button(bar, text="Deduplicar (0)", style="Primary.TButton", state="disabled")

        def _atualizar_contador(*_):
            n = sum(1 for v in group_vars if v.get())
            sel_info_var.set(f"{n} de {len(grupos)} grupo(s) selecionado(s)")
            btn_dedup.config(
                text=f"Deduplicar ({n})" if n else "Deduplicar",
                state="normal" if n else "disabled",
            )

        for gi, (g, var) in enumerate(zip(grupos, group_vars), start=1):
            var.trace_add("write", _atualizar_contador)
            card = tk.Frame(inner, bg=cor("painel"), highlightbackground=cor("grade"),
                            highlightthickness=1, padx=10, pady=8)
            card.pack(fill="x", padx=10, pady=(8 if gi == 1 else 4, 4))

            hdr = tk.Frame(card, bg=cor("painel"))
            hdr.pack(fill="x")
            chk = ttk.Checkbutton(
                hdr,
                text=f"Grupo {gi} · {g['reason']} ({len(g['indices'])} registros)",
                variable=var,
            )
            chk.pack(side="left", anchor="w")

            for idx in g["indices"]:
                r = self._refs[idx]
                line_title = f"• [{r.year or 's.d.'}] {r.title or '(Sem título)'}"
                tk.Label(
                    card, text=line_title, bg=cor("painel"), fg=cor("texto"),
                    font=(FONTE, 9, "bold"), anchor="w", justify="left", wraplength=740,
                ).pack(fill="x", padx=(22, 4), pady=(3, 0))
                meta_txt = f"{_describe_ref_fields(r)}  |  Fonte: {r.source_file or 'arquivo'}"
                tk.Label(
                    card, text=meta_txt, bg=cor("painel"), fg=cor("texto_suave"),
                    font=(FONTE, 8), anchor="w", justify="left", wraplength=740,
                ).pack(fill="x", padx=(34, 4), pady=(0, 2))

        def _sel_tudo():
            for v in group_vars:
                v.set(True)

        def _limpar_sel():
            for v in group_vars:
                v.set(False)

        ttk.Button(top_bar, text="Selecionar tudo", command=_sel_tudo).pack(side="left", padx=(0, 6))
        ttk.Button(top_bar, text="Limpar seleção", command=_limpar_sel).pack(side="left")
        ttk.Label(top_bar, textvariable=sel_info_var, style="Status.TLabel").pack(side="right")

        def _fechar():
            self._vincular_scroll_global()
            dlg.destroy()

        def _mesclar():
            selecionados = [g for g, v in zip(grupos, group_vars) if v.get()]
            if not selecionados:
                return
            cleaned, removed = merge_selected_groups(self._refs, selecionados)
            self._refs = cleaned
            self._checked_delete_ids.clear()
            self._selected_ref = None
            self._atualizar_combos_filtros()
            self._info_export = f" · {removed} duplicata(s) mesclada(s)"
            _fechar()
            self._refrescar()
            messagebox.showinfo(
                "Concluído",
                f"{len(selecionados)} grupo(s) mesclado(s): {removed} registro(s) duplicado(s) "
                "combinado(s) preservando o máximo de informações.",
                parent=self,
            )

        btn_dedup.config(command=_mesclar)
        ttk.Button(bar, text="Cancelar", command=_fechar).pack(side="right", padx=(6, 0))
        btn_dedup.pack(side="right")
        dlg.protocol("WM_DELETE_WINDOW", _fechar)
        dlg.bind("<Escape>", lambda _e: _fechar())
        # Expõe referências internas para testes automatizados
        dlg._group_vars = group_vars
        dlg._btn_dedup = btn_dedup
        dlg._select_all = _sel_tudo
        dlg._clear_all = _limpar_sel
        dlg._merge_action = _mesclar
        _atualizar_contador()

    # ------------------------------------------------------- enriquecimento online
    def _enriquecer_online(self):
        if not self._refs:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca primeiro.", parent=self)
            return
        alvo = self._filtradas_atuais or self._refs

        dlg = tk.Toplevel(self)
        dlg.title("Enriquecer metadados online")
        dlg.geometry("640x680")
        dlg.configure(bg=cor("painel"))
        dlg.transient(self)
        dlg.grab_set()

        card = tk.Frame(dlg, bg=cor("card"), highlightbackground=cor("grade"),
                        highlightthickness=1, bd=0)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        ttk.Label(card, text="Selecionar fontes de enriquecimento", style="Secao.TLabel").pack(
            anchor="w", padx=16, pady=(14, 2))
        ttk.Label(
            card,
            text=f"Serão consultadas até {len(alvo)} referência(s) do recorte atual. "
                 "Campos já preenchidos nunca são sobrescritos (exceto citações se o valor encontrado for maior).",
            style="CardMuted.TLabel", wraplength=580
        ).pack(anchor="w", padx=16, pady=(0, 8))

        # Área rolável para a lista de fontes
        list_wrap = tk.Frame(card, bg=cor("card"))
        list_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        src_canvas = tk.Canvas(list_wrap, bg=cor("card"), highlightthickness=0, bd=0)
        src_sb = ttk.Scrollbar(list_wrap, orient="vertical", command=src_canvas.yview)
        src_inner = tk.Frame(src_canvas, bg=cor("card"))
        src_inner.bind("<Configure>", lambda _e: src_canvas.configure(scrollregion=src_canvas.bbox("all")))
        src_item = src_canvas.create_window((0, 0), window=src_inner, anchor="nw")
        src_canvas.bind("<Configure>", lambda e: src_canvas.itemconfig(src_item, width=e.width))
        src_canvas.configure(yscrollcommand=src_sb.set)
        src_canvas.pack(side="left", fill="both", expand=True)
        src_sb.pack(side="right", fill="y")

        def _on_src_wheel(ev):
            lo, hi = src_canvas.yview()
            if lo <= 0.0 and hi >= 1.0:
                return
            num = getattr(ev, "num", None)
            delta = getattr(ev, "delta", 0)
            step = -2 if num == 4 else (2 if num == 5 else (-2 if delta > 0 else 2))
            src_canvas.yview_scroll(step, "units")

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            dlg.bind(seq, _on_src_wheel, add="+")

        # OpenAlex e CrossRef sempre pré-marcados ao abrir o seletor
        source_vars: dict[str, tk.BooleanVar] = {}
        seen_groups: list[str] = []
        for key, meta in ENRICH_SOURCES.items():
            grp = meta["group"]
            if grp not in seen_groups:
                seen_groups.append(grp)
                tk.Label(
                    src_inner, text=grp, bg=cor("card"), fg=cor("primaria"),
                    font=(FONTE_TITULO, 9, "bold"), anchor="w",
                ).pack(fill="x", pady=(8 if len(seen_groups) > 1 else 2, 2))

            var = tk.BooleanVar(value=(key in DEFAULT_SOURCES))
            source_vars[key] = var
            row = tk.Frame(src_inner, bg=cor("card"))
            row.pack(fill="x", pady=1)
            lbl_txt = meta["label"]
            if key in DEFAULT_SOURCES:
                lbl_txt += "  (padrão)"
            ttk.Checkbutton(row, text=lbl_txt, variable=var).pack(anchor="w")
            tk.Label(
                row, text=f"    {meta['note']}", bg=cor("card"),
                fg=cor("texto_suave"), font=(FONTE, 8), anchor="w", justify="left",
            ).pack(fill="x", padx=(18, 0), pady=(0, 2))

        quick_row = ttk.Frame(card, style="Card.TFrame")
        quick_row.pack(fill="x", padx=16, pady=(2, 8))

        def _so_padrao():
            defaults = set(get_default_source_keys())
            for k, v in source_vars.items():
                v.set(k in defaults)

        def _marcar_todas():
            for v in source_vars.values():
                v.set(True)

        ttk.Button(quick_row, text="Só padrão (OpenAlex + CrossRef)", command=_so_padrao).pack(side="left", padx=(0, 6))
        ttk.Button(quick_row, text="Marcar todas", command=_marcar_todas).pack(side="left")

        opt_frame = tk.Frame(card, bg=cor("painel"), highlightbackground=cor("grade"), highlightthickness=1)
        opt_frame.pack(fill="x", padx=16, pady=(0, 10))
        opt_inner = tk.Frame(opt_frame, bg=cor("painel"))
        opt_inner.pack(fill="x", padx=10, pady=8)

        var_email = tk.StringVar(value=self._enrich_email)
        var_s2_key = tk.StringVar(value=self._enrich_s2_key)
        var_show_s2 = tk.BooleanVar(value=False)

        tk.Label(opt_inner, text="E-mail (obrigatório apenas se marcar Unpaywall):",
                 bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 8)).pack(anchor="w")
        ttk.Entry(opt_inner, textvariable=var_email).pack(fill="x", pady=(2, 6))

        tk.Label(opt_inner, text="Chave API Semantic Scholar (opcional, gratuita; usada só nesta sessão):",
                 bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 8)).pack(anchor="w")
        s2_row = tk.Frame(opt_inner, bg=cor("painel"))
        s2_row.pack(fill="x", pady=(2, 0))
        ent_s2 = ttk.Entry(s2_row, textvariable=var_s2_key, show="•")
        ent_s2.pack(side="left", fill="x", expand=True)
        ttk.Checkbutton(
            s2_row, text="Mostrar", variable=var_show_s2,
            command=lambda: ent_s2.config(show="" if var_show_s2.get() else "•")
        ).pack(side="left", padx=(6, 0))

        bar = ttk.Frame(card, style="Card.TFrame")
        bar.pack(fill="x", padx=16, pady=(0, 12))

        def _iniciar():
            escolhidas = [k for k in ENRICH_SOURCES if source_vars[k].get()]
            if not escolhidas:
                messagebox.showwarning("Atenção", "Selecione pelo menos uma fonte.", parent=dlg)
                return
            email = var_email.get().strip()
            s2_key = var_s2_key.get().strip()
            if "unpaywall" in escolhidas and "@" not in email:
                if not messagebox.askyesno(
                    "Unpaywall sem e-mail",
                    "O Unpaywall exige um e-mail válido para consultar PDFs em acesso aberto.\n"
                    "Deseja continuar mesmo assim (o Unpaywall será pulado)?",
                    parent=dlg,
                ):
                    return
            self._enrich_email = email
            self._enrich_s2_key = s2_key
            dlg.destroy()

            nomes = ", ".join(ENRICH_SOURCES[k]["label"] for k in escolhidas)
            self.status.config(text=f"Enriquecendo {len(alvo)} referência(s) ({nomes})…")

            def _progress(idx, total, _title, _changed):
                if idx == 1 or idx == total or idx % 3 == 0:
                    self.after(0, lambda i=idx, t=total: self.status.config(
                        text=f"Enriquecendo {i}/{t} referência(s)…"
                    ))

            def worker():
                try:
                    res = enrich_references(
                        alvo,
                        progress_cb=_progress,
                        sources=escolhidas,
                        email=email,
                        semantic_scholar_api_key=s2_key,
                    )
                    self.after(0, self._on_enriched, res)
                except Exception as exc:
                    self.after(0, self._on_error, exc)

            threading.Thread(target=worker, daemon=True).start()

        ttk.Button(bar, text="Cancelar", command=dlg.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Enriquecer selecionadas", style="Primary.TButton",
                   command=_iniciar).pack(side="right")

        dlg._source_vars = source_vars  # facilita verificação automatizada
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

    def _on_enriched(self, res: dict):
        self._atualizar_combos_filtros()
        self._info_export = f" · {res['atualizadas']} enriquecida(s)"
        self._refrescar()
        linhas = [
            f"Referências consultadas: {res['total']}",
            f"Referências atualizadas: {res['atualizadas']}",
            f"Campos preenchidos: {res['campos']}",
        ]
        por_fonte = res.get("por_fonte") or {}
        if por_fonte:
            linhas.append("")
            linhas.append("Contribuições por fonte:")
            for k, count in por_fonte.items():
                lbl = ENRICH_SOURCES.get(k, {}).get("label", k)
                linhas.append(f"  • {lbl}: {count} ref.")
        avisos = res.get("avisos") or []
        if avisos:
            linhas.append("")
            linhas.append("Avisos:")
            for w in avisos:
                linhas.append(f"  - {w}")
        messagebox.showinfo("Enriquecimento concluído", "\n".join(linhas), parent=self)

    # --------------------------------------------------------- exportações
    def _exportar_dataset(self):
        alvo = self._filtradas_atuais or self._refs
        if not alvo:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca antes de exportar.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            title="Exportar recorte limpo",
            defaultextension=".bib",
            initialfile="scholar_viz_recorte.bib",
            filetypes=[("BibTeX", "*.bib"), ("RIS", "*.ris"),
                       ("CSV", "*.csv"), ("Excel", "*.xlsx")],
        )
        if not path:
            return
        try:
            n = export_references(alvo, path)
            self.status.config(text=f"{n} referência(s) exportada(s) para {os.path.basename(path)}")
            messagebox.showinfo("Exportado", f"{n} referência(s) exportada(s) em:\n{path}", parent=self)
        except Exception as exc:
            messagebox.showerror("Erro ao exportar", str(exc), parent=self)

    def _exportar_citacoes(self):
        if not self._refs:
            messagebox.showwarning("Atenção", "Carregue uma biblioteca antes de exportar.")
            return
        dialogo = tk.Toplevel(self)
        dialogo.title("Exportar referências formatadas")
        dialogo.geometry("720x540")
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

        def copiar():
            self.clipboard_clear()
            self.clipboard_append(texto.get("1.0", "end").strip())
            self.status.config(text=f"Referências ({var_formato.get()}) copiadas!")

        ttk.Button(topo, text="Salvar como…", style="Primary.TButton",
                   command=lambda: self._salvar_citacoes(dialogo, var_formato, texto)).pack(side="right")
        ttk.Button(topo, text="Copiar tudo", command=copiar).pack(side="right", padx=(0, 6))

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
        messagebox.showinfo("Exportado",
                            f"Referências ({var_formato.get()}) salvas em:\n{path}",
                            parent=dialogo)

    # -------------------------------------------------------------- geração
    def _generate(self):
        raw = self.input_path.get().strip()
        if not raw:
            messagebox.showwarning("Atenção", "Selecione pelo menos um arquivo de entrada.")
            return
        paths = [p.strip() for p in raw.split(";") if p.strip()]
        if not paths:
            return
        output = self.output_path.get().strip() or os.path.splitext(paths[0])[0] + "_relatorio.html"
        png_folder = self.png_dir.get().strip() if self.export_png.get() else ""
        if self.export_png.get() and not png_folder:
            png_folder = os.path.splitext(paths[0])[0] + "_graficos"
        self.status.config(text="Carregando dados e gerando relatório…")
        self.update_idletasks()

        inc_ai = bool(self.include_ai_export.get())
        ai_snap = dict(self._ai_analyses)

        def work():
            try:
                refs = load_multiple_references(paths) if len(paths) > 1 else load_references(paths[0])
                generate_report(
                    refs, output,
                    source_name=", ".join(os.path.basename(p) for p in paths),
                    ai_analyses=ai_snap,
                    include_ai=inc_ai,
                )
                pngs = export_charts_png(refs, png_folder, include_advanced=True) if png_folder else []
                self.after(0, self._on_carregado, paths, refs, output, len(pngs))
            except Exception as exc:
                self.after(0, self._on_error, exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_carregado(self, paths, refs, output, png_count):
        self._source_files = list(paths)
        self._refs = refs
        self._checked_delete_ids.clear()
        self._selected_ref = None
        self._last_report_path = output
        self._info_export = " · HTML interativo salvo" + (f" · {png_count} PNGs" if png_count else "")
        self._atualizar_combos_filtros()
        self.combo_ano.set("Todos")
        self.combo_venue.set("Todos")
        self.combo_tipo.set("Todos")
        self.combo_lang.set("Todos")
        self.combo_triage.set("Todos")
        self._refrescar()

    # ------------------------------------------------------------ área principal
    def _construir_area_principal(self, parent):
        # Linha 1: 5 KPIs principais
        cards = ttk.Frame(parent)
        cards.pack(fill="x", pady=(0, 6))
        defs = [
            ("total", "Referências", "primaria"),
            ("autores", "Autores", "destaque"),
            ("periodo", "Período", "secundaria"),
            ("citacoes", "Citações", "amber"),
            ("media", "Média cit.", "teal"),
        ]
        for idx, (chave, rotulo, accent_key) in enumerate(defs):
            pad_r = 0 if idx == len(defs) - 1 else 8
            box = tk.Frame(cards, bg=cor("card"), highlightbackground=cor("grade"),
                           highlightthickness=1, bd=0)
            box.pack(side="left", fill="x", expand=True, padx=(0, pad_r))
            tk.Frame(box, bg=cor(accent_key), height=3).pack(side="top", fill="x")
            num = tk.Label(box, text="-", bg=cor("card"), fg=cor(accent_key),
                           font=(FONTE_TITULO, 17, "bold"))
            num.pack(anchor="w", padx=12, pady=(8, 0))
            rot = tk.Label(box, text=rotulo.upper(), bg=cor("card"),
                           fg=cor("texto_suave"), font=(FONTE, 7, "bold"))
            rot.pack(anchor="w", padx=12, pady=(1, 8))
            self._stats_labels[chave] = num
            self._kpi_cards.append((box, accent_key, num, rot))

        # Linha 2: faixa compacta de métricas bibliométricas (Índice h, i10, etc.)
        self.sec_strip = tk.Frame(parent, bg=cor("card"), highlightbackground=cor("grade"),
                                  highlightthickness=1)
        self.sec_strip.pack(fill="x", pady=(0, 6))
        for k, txt in [
            ("h_index", "Índice h: -"),
            ("i10", "i10: -"),
            ("med_aut", "Méd. autores: -"),
            ("coaut", "Coautoria: -"),
            ("cagr", "Crescimento: -"),
        ]:
            lbl = tk.Label(self.sec_strip, text=txt, bg=cor("card"), fg=cor("texto"),
                           font=(FONTE, 8, "bold"), padx=12, pady=5)
            lbl.pack(side="left")
            self._sec_labels[k] = lbl

        # Linha 3: chips de filtros ativos (cross-filtering)
        self.chips_bar = tk.Frame(parent, bg=cor("painel"))
        self.chips_bar.pack(fill="x", pady=(0, 4))

        # Abas
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True)
        self._construir_aba_graficos(self.notebook)
        self._construir_aba_citacoes(self.notebook)
        self._construir_aba_avancada(self.notebook)
        self._construir_aba_rede(self.notebook)
        self._construir_aba_tabela(self.notebook)
        self.notebook.add(self.graficos_tab, text="  Gráficos  ")
        self.notebook.add(self.cit_tab, text="  Citações  ")
        self.notebook.add(self.adv_tab, text="  Análise Avançada  ")
        self.notebook.add(self.rede_tab, text="  Rede interativa  ")
        self.notebook.add(self.tabela_tab, text="  Referências  ")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _criar_aba_rolavel(self, notebook):
        tab = ttk.Frame(notebook)
        canvas = tk.Canvas(tab, bg=cor("painel"), highlightthickness=0)
        vsb = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        tab.rowconfigure(0, weight=1)
        tab.columnconfigure(0, weight=1)

        inner = tk.Frame(canvas, bg=cor("painel"))
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=max(e.width, 620)))
        return tab, canvas, inner

    def _construir_aba_graficos(self, notebook):
        self.graficos_tab, self.canvas_graficos, self.graficos_inner = self._criar_aba_rolavel(notebook)

    def _construir_aba_citacoes(self, notebook):
        self.cit_tab, self.canvas_cit, self.cit_inner = self._criar_aba_rolavel(notebook)

    def _construir_aba_avancada(self, notebook):
        self.adv_tab, self.canvas_adv, self.adv_inner = self._criar_aba_rolavel(notebook)

    def _construir_aba_rede(self, notebook):
        self.rede_tab = ttk.Frame(notebook)
        self.network_view = NetworkCanvas(self.rede_tab, on_cross_filter=self._aplicar_cross_filter)
        self.network_view.pack(fill="both", expand=True)

    # ----------------------------------------------------- tabela + detalhes
    def _construir_aba_tabela(self, notebook):
        self.tabela_tab = ttk.Frame(notebook)

        # Barra de ações da tabela (seleção para exclusão + adicionar referência individual)
        self.table_toolbar = tk.Frame(self.tabela_tab, bg=cor("painel"))
        self.table_toolbar.pack(fill="x", padx=4, pady=(6, 4))
        ttk.Button(self.table_toolbar, text="Selecionar todas",
                   command=self._selecionar_todas_para_excluir).pack(side="left", padx=(0, 4))
        ttk.Button(self.table_toolbar, text="Desmarcar",
                   command=self._desmarcar_todas_para_excluir).pack(side="left", padx=(0, 6))
        self.btn_excluir_sel = ttk.Button(
            self.table_toolbar, text="Excluir selecionadas",
            style="Danger.TButton", command=self._excluir_refs_selecionadas,
            state="disabled",
        )
        self.btn_excluir_sel.pack(side="left")
        ttk.Button(
            self.table_toolbar, text="Adicionar Ref.", style="Secondary.TButton",
            command=self._abrir_adicionar_ref_dialog,
        ).pack(side="right")

        paned = ttk.Panedwindow(self.tabela_tab, orient="vertical")
        paned.pack(fill="both", expand=True)

        top_frame = ttk.Frame(paned)
        colunas = ("excluir", "titulo", "autores", "ano", "local", "citacoes", "triagem")
        self.tree = ttk.Treeview(top_frame, columns=colunas, show="headings")
        for col in colunas:
            if col == "excluir":
                self.tree.heading(col, text=self._col_titles[col],
                                  command=self._alternar_selecao_todas_excluir)
            else:
                self.tree.heading(col, text=self._col_titles[col],
                                  command=lambda c=col: self._ordenar_tabela(c))
        self.tree.column("excluir", width=74, minwidth=66, anchor="center", stretch=False)
        self.tree.column("titulo", width=310, minwidth=160)
        self.tree.column("autores", width=190, minwidth=110)
        self.tree.column("ano", width=60, minwidth=50, anchor="center")
        self.tree.column("local", width=170, minwidth=110)
        self.tree.column("citacoes", width=78, minwidth=62, anchor="center")
        self.tree.column("triagem", width=92, minwidth=74, anchor="center")
        vsb = ttk.Scrollbar(top_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(top_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        top_frame.rowconfigure(0, weight=1)
        top_frame.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Button-1>", self._on_tree_click, add="+")
        self._configurar_tags_tabela()
        self._atualizar_setas_tabela()
        paned.add(top_frame, weight=3)

        # Painel de detalhes da referência selecionada (com edição por variável)
        self.detail_frame = tk.Frame(paned, bg=cor("card"), highlightbackground=cor("grade"),
                                     highlightthickness=1)
        self.detail_head = tk.Frame(self.detail_frame, bg=cor("card"))
        self.detail_head.pack(fill="x", padx=12, pady=(8, 4))
        self.detail_title = tk.Label(
            self.detail_head,
            text="Selecione uma referência para ver detalhes, editar campos, triagem e citação.",
            bg=cor("card"), fg=cor("texto"), font=(FONTE_TITULO, 10, "bold"),
            anchor="w", justify="left", wraplength=540,
        )
        self.detail_title.pack(side="left", fill="x", expand=True)
        self.btn_edit_title = ttk.Button(
            self.detail_head, text="Editar", style="Mini.TButton",
            command=lambda: self._editar_campo_ref("title"), state="disabled",
        )
        self.btn_edit_title.pack(side="left", padx=(6, 8))

        self.detail_copy_bar = tk.Frame(self.detail_head, bg=cor("card"))
        self.detail_copy_bar.pack(side="right")
        for fmt_key, fmt_name in NOMES_FORMATOS.items():
            ttk.Button(self.detail_copy_bar, text=f"Copiar {fmt_name}",
                       command=lambda k=fmt_key: self._copiar_citacao_unica(k)).pack(side="left", padx=2)
        self.btn_abrir_doi = ttk.Button(self.detail_copy_bar, text="Abrir DOI/URL",
                                        command=self._abrir_link_ref, state="disabled")
        self.btn_abrir_doi.pack(side="left", padx=(6, 0))
        self.btn_abrir_oa = ttk.Button(self.detail_copy_bar, text="Abrir PDF (OA)",
                                       command=self._abrir_oa_ref, state="disabled")
        self.btn_abrir_oa.pack(side="left", padx=(4, 0))

        # Área rolável com todos os campos editáveis + resumo + triagem/notas
        dc_wrap = tk.Frame(self.detail_frame, bg=cor("card"))
        dc_wrap.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.detail_canvas = tk.Canvas(dc_wrap, bg=cor("card"), highlightthickness=0)
        d_vsb = ttk.Scrollbar(dc_wrap, orient="vertical", command=self.detail_canvas.yview)
        self.detail_canvas.configure(yscrollcommand=d_vsb.set)
        self.detail_canvas.pack(side="left", fill="both", expand=True)
        d_vsb.pack(side="right", fill="y")

        self.detail_inner = tk.Frame(self.detail_canvas, bg=cor("card"))
        d_win = self.detail_canvas.create_window((0, 0), window=self.detail_inner, anchor="nw")
        self.detail_inner.bind("<Configure>", lambda _e: self.detail_canvas.configure(
            scrollregion=self.detail_canvas.bbox("all")))
        self.detail_canvas.bind("<Configure>", lambda e: self.detail_canvas.itemconfig(
            d_win, width=max(e.width, 520)))

        # Grade de campos individuais com botão Editar em cada variável
        self.detail_fields_host = tk.Frame(self.detail_inner, bg=cor("card"))
        self.detail_fields_host.pack(fill="x", padx=2, pady=(2, 6))
        self.detail_fields_host.columnconfigure(0, weight=1, uniform="df")
        self.detail_fields_host.columnconfigure(1, weight=1, uniform="df")
        self._detail_field_widgets = {}

        for idx, (fkey, flabel, _ftype) in enumerate(DETAIL_FIELD_SPECS):
            r_i, c_i = divmod(idx, 2)
            cell = tk.Frame(self.detail_fields_host, bg=cor("painel"),
                            highlightbackground=cor("grade"), highlightthickness=1)
            cell.grid(row=r_i, column=c_i, sticky="ew", padx=(0, 6) if c_i == 0 else (0, 0), pady=2)
            lbl = tk.Label(cell, text=f"{flabel}:", bg=cor("painel"), fg=cor("texto_suave"),
                           font=(FONTE, 8, "bold"), anchor="w", width=19)
            lbl.pack(side="left", padx=(6, 4), pady=3)
            val = tk.Label(cell, text="-", bg=cor("painel"), fg=cor("texto"),
                           font=(FONTE, 8), anchor="w", justify="left")
            val.pack(side="left", fill="x", expand=True, padx=(0, 4), pady=3)
            btn = ttk.Button(
                cell, text="Editar", style="Mini.TButton",
                command=lambda k=fkey: self._editar_campo_ref(k), state="disabled",
            )
            btn.pack(side="right", padx=(2, 4), pady=2)
            self._detail_field_widgets[fkey] = {"cell": cell, "lbl": lbl, "val": val, "btn": btn}

        body = ttk.Frame(self.detail_inner, style="Card.TFrame")
        body.pack(fill="both", expand=True, padx=2, pady=(2, 4))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(1, weight=1)

        abs_head = ttk.Frame(body, style="Card.TFrame")
        abs_head.grid(row=0, column=0, sticky="ew")
        ttk.Label(abs_head, text="Resumo / Abstract", style="CardMuted.TLabel").pack(side="left")
        self.btn_edit_abstract = ttk.Button(
            abs_head, text="Editar", style="Mini.TButton",
            command=lambda: self._editar_campo_ref("abstract"), state="disabled",
        )
        self.btn_edit_abstract.pack(side="right")

        ttk.Label(body, text="Triagem e Notas", style="CardMuted.TLabel").grid(row=0, column=1, sticky="w", padx=(10, 0))

        self.detail_abstract = tk.Text(
            body, height=4, wrap="word", font=(FONTE, 9),
            bg=cor("painel"), fg=cor("texto"), insertbackground=cor("texto"),
            bd=0, padx=8, pady=6, state="disabled"
        )
        self.detail_abstract.grid(row=1, column=0, sticky="nsew", pady=(2, 0))

        right_d = ttk.Frame(body, style="Card.TFrame")
        right_d.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(2, 0))
        tri_row = ttk.Frame(right_d, style="Card.TFrame")
        tri_row.pack(fill="x", pady=(0, 4))
        for val, lbl in (("incluir", "Incluir"), ("talvez", "Talvez"),
                         ("excluir", "Excluir"), ("", "Limpar")):
            ttk.Button(tri_row, text=lbl,
                       command=lambda v=val: self._definir_triagem(v)).pack(side="left", padx=(0, 3))
        self.detail_notes = tk.Text(
            right_d, height=3, wrap="word", font=(FONTE, 9),
            bg=cor("painel"), fg=cor("texto"), insertbackground=cor("texto"),
            bd=0, padx=8, pady=5
        )
        self.detail_notes.pack(fill="both", expand=True)
        self.detail_notes.bind("<FocusOut>", lambda _e: self._salvar_nota_ref())
        paned.add(self.detail_frame, weight=2)

    def _configurar_tags_tabela(self):
        self.tree.tag_configure("par", background=cor("painel"))
        if self.escuro:
            self.tree.tag_configure("tri_incluir", background="#064E3B", foreground="#ECFDF5")
            self.tree.tag_configure("tri_talvez", background="#78350F", foreground="#FFFBEB")
            self.tree.tag_configure("tri_excluir", background="#7F1D1D", foreground="#FEF2F2")
        else:
            self.tree.tag_configure("tri_incluir", background="#DCFCE7", foreground="#14532D")
            self.tree.tag_configure("tri_talvez", background="#FEF3C7", foreground="#78350F")
            self.tree.tag_configure("tri_excluir", background="#FEE2E2", foreground="#7F1D1D")

    def _on_tree_click(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        col_id = self.tree.identify_column(event.x)
        if col_id != "#1":
            return
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        ref = self._tree_ref_map.get(iid)
        if ref is None:
            return
        rid = id(ref)
        if rid in self._checked_delete_ids:
            self._checked_delete_ids.discard(rid)
        else:
            self._checked_delete_ids.add(rid)
        vals = list(self.tree.item(iid, "values"))
        if vals:
            vals[0] = "☑" if rid in self._checked_delete_ids else "☐"
            self.tree.item(iid, values=vals)
        self._atualizar_estado_excluir()

    def _alternar_selecao_todas_excluir(self):
        visiveis = [id(r) for r in self._filtradas_atuais]
        if not visiveis:
            return
        if all(rid in self._checked_delete_ids for rid in visiveis):
            self._desmarcar_todas_para_excluir()
        else:
            self._selecionar_todas_para_excluir()

    def _selecionar_todas_para_excluir(self):
        for r in self._filtradas_atuais:
            self._checked_delete_ids.add(id(r))
        self._sincronizar_checkmarks_tabela()

    def _desmarcar_todas_para_excluir(self):
        for r in self._filtradas_atuais:
            self._checked_delete_ids.discard(id(r))
        self._sincronizar_checkmarks_tabela()

    def _sincronizar_checkmarks_tabela(self):
        for iid, ref in self._tree_ref_map.items():
            vals = list(self.tree.item(iid, "values"))
            if vals:
                vals[0] = "☑" if id(ref) in self._checked_delete_ids else "☐"
                self.tree.item(iid, values=vals)
        self._atualizar_estado_excluir()

    def _atualizar_estado_excluir(self):
        alive_ids = {id(r) for r in self._refs}
        self._checked_delete_ids &= alive_ids
        visiveis = [id(r) for r in self._filtradas_atuais]
        n = len(self._checked_delete_ids)
        all_checked = bool(visiveis) and all(rid in self._checked_delete_ids for rid in visiveis)
        self._col_titles["excluir"] = "Excluir ☑" if all_checked else "Excluir ☐"
        self.tree.heading("excluir", text=self._col_titles["excluir"])
        if hasattr(self, "btn_excluir_sel"):
            self.btn_excluir_sel.config(
                text=f"Excluir selecionadas ({n})" if n else "Excluir selecionadas",
                state="normal" if n else "disabled",
            )

    def _excluir_refs_selecionadas(self, confirmar: bool = True):
        alive_ids = {id(r) for r in self._refs}
        alvos = self._checked_delete_ids & alive_ids
        if not alvos:
            return
        n = len(alvos)
        if confirmar:
            ok = messagebox.askyesno(
                "Excluir referências",
                f"Tem certeza que deseja excluir {n} referência(s) selecionada(s) da base?",
                parent=self,
            )
            if not ok:
                return
        self._refs = [r for r in self._refs if id(r) not in alvos]
        if self._selected_ref is not None and id(self._selected_ref) in alvos:
            self._limpar_detalhe_ref()
        self._checked_delete_ids.clear()
        self._info_export = f" · {n} referência(s) excluída(s)"
        self._atualizar_combos_filtros()
        if self._refs:
            self._refrescar()
        else:
            self._filtradas_atuais = []
            self._atualizar_kpis(compute_stats([]))
            self._preencher_tabela()
            self.network_view.set_refs([])
            self._limpar_detalhe_ref()
            self._cit_dirty = True
            self._adv_dirty = True
            self._mostrar_estado_inicial()
            self.status.config(text="Base vazia. Adicione ou importe novas referências.")

    def _limpar_detalhe_ref(self):
        self._selected_ref = None
        self.detail_title.config(
            text="Selecione uma referência para ver detalhes, editar campos, triagem e citação."
        )
        self.btn_edit_title.config(state="disabled")
        self.btn_edit_abstract.config(state="disabled")
        self.btn_abrir_doi.config(state="disabled")
        self.btn_abrir_oa.config(state="disabled")
        for info in self._detail_field_widgets.values():
            info["val"].config(text="-")
            info["btn"].config(state="disabled")
        self.detail_abstract.config(state="normal")
        self.detail_abstract.delete("1.0", "end")
        self.detail_abstract.config(state="disabled")
        self.detail_notes.delete("1.0", "end")

    def _formatar_valor_campo(self, ref, fkey: str) -> str:
        val = getattr(ref, fkey, "")
        if fkey == "authors":
            txt = "; ".join(val) if val else ""
        elif fkey == "keywords":
            txt = ", ".join(val) if val else ""
        elif fkey in ("year", "citations"):
            txt = str(val) if val is not None else ""
        else:
            txt = str(val or "")
        if not txt.strip():
            return "(vazio)"
        return txt if len(txt) <= 85 else txt[:82] + "..."

    def _on_tree_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        ref = self._tree_ref_map.get(sel[0])
        if ref is not None:
            self._mostrar_detalhe_ref(ref)

    def _mostrar_detalhe_ref(self, ref):
        self._selected_ref = ref
        self.detail_title.config(text=ref.title or "(Sem título)")
        self.btn_edit_title.config(state="normal")
        self.btn_edit_abstract.config(state="normal")
        self.btn_abrir_doi.config(state="normal" if (ref.doi or ref.url) else "disabled")
        self.btn_abrir_oa.config(state="normal" if ref.oa_url else "disabled")

        for fkey, info in self._detail_field_widgets.items():
            info["val"].config(text=self._formatar_valor_campo(ref, fkey))
            info["btn"].config(state="normal")

        self.detail_abstract.config(state="normal")
        self.detail_abstract.delete("1.0", "end")
        self.detail_abstract.insert(
            "1.0",
            ref.abstract or "Resumo não disponível neste arquivo. Clique em 'Editar' ou use 'Enriquecer ↗'."
        )
        self.detail_abstract.config(state="disabled")

        self.detail_notes.delete("1.0", "end")
        self.detail_notes.insert("1.0", ref.notes or "")

    def _editar_campo_ref(self, fkey: str):
        ref = self._selected_ref
        if ref is None:
            return
        spec_map = {k: (lbl, ft) for k, lbl, ft in DETAIL_FIELD_SPECS}
        if fkey == "title":
            flabel, ftype = "Título", "text"
        elif fkey == "abstract":
            flabel, ftype = "Resumo / Abstract", "multiline"
        elif fkey in spec_map:
            flabel, ftype = spec_map[fkey]
        else:
            return

        dlg = tk.Toplevel(self)
        dlg.title(f"Editar {flabel}")
        dlg.geometry("540x290" if ftype == "multiline" else "500x190")
        dlg.configure(bg=cor("painel"))
        dlg.transient(self)
        dlg.grab_set()

        ttk.Label(dlg, text=flabel, style="Secao.TLabel").pack(anchor="w", padx=16, pady=(14, 4))
        hint = ""
        if ftype == "list_semi":
            hint = "Separe múltiplos autores por ponto e vírgula (ex.: Maria Silva; João Souza)."
        elif ftype == "list_kw":
            hint = "Separe palavras-chave por ponto e vírgula ou vírgula."
        elif ftype == "doc_type":
            hint = "Escolha uma categoria ou digite (ex.: Artigo, Evento, TCC, Dissertação, Tese)."
        elif ftype == "int":
            hint = "Informe um ano inteiro (ex.: 2025) ou deixe vazio."
        elif ftype == "int_nonneg":
            hint = "Informe um número inteiro >= 0 ou deixe vazio."
        if hint:
            ttk.Label(dlg, text=hint, style="Status.TLabel", wraplength=460).pack(
                anchor="w", padx=16, pady=(0, 6))

        cur_val = getattr(ref, fkey, "")
        widget_text = None
        var = tk.StringVar()

        if ftype == "multiline":
            widget_text = tk.Text(
                dlg, height=7, wrap="word", font=(FONTE, 9),
                bg=cor("card"), fg=cor("texto"), insertbackground=cor("texto"),
                bd=1, relief="solid", padx=8, pady=6,
            )
            widget_text.pack(fill="both", expand=True, padx=16, pady=(2, 10))
            widget_text.insert("1.0", str(cur_val or ""))
            widget_text.focus_set()
        elif ftype in ("doc_type", "country", "language"):
            if ftype == "doc_type":
                opts = list(DOC_TYPE_OPTIONS)
            elif ftype == "country":
                opts = sorted(set(COUNTRY_PT_NAMES.values()))
            else:
                opts = list(LANGUAGE_OPTIONS)
            var.set(str(cur_val or ""))
            cb = ttk.Combobox(dlg, textvariable=var, values=opts)
            cb.pack(fill="x", padx=16, pady=(2, 10))
            cb.focus_set()
        else:
            if ftype == "list_semi":
                var.set("; ".join(cur_val or []))
            elif ftype == "list_kw":
                var.set("; ".join(cur_val or []))
            elif ftype in ("int", "int_nonneg"):
                var.set("" if cur_val is None else str(cur_val))
            else:
                var.set(str(cur_val or ""))
            ent = ttk.Entry(dlg, textvariable=var)
            ent.pack(fill="x", padx=16, pady=(2, 10))
            ent.focus_set()
            ent.selection_range(0, "end")

        def _salvar(_event=None):
            if ftype == "multiline":
                new_val = widget_text.get("1.0", "end").strip()
            elif ftype == "list_semi":
                new_val = _split_authors_input(var.get())
            elif ftype == "list_kw":
                new_val = _split_keywords_input(var.get())
            elif ftype in ("int", "int_nonneg"):
                raw = var.get().strip()
                if not raw:
                    new_val = None
                else:
                    try:
                        parsed = int(raw)
                    except ValueError:
                        messagebox.showwarning("Valor inválido", f"{flabel} deve ser um número inteiro.", parent=dlg)
                        return
                    if ftype == "int_nonneg" and parsed < 0:
                        messagebox.showwarning("Valor inválido", f"{flabel} não pode ser negativo.", parent=dlg)
                        return
                    new_val = parsed
            else:
                new_val = var.get().strip()

            setattr(ref, fkey, new_val)
            self._info_export = f" · '{flabel}' atualizado"
            dlg.destroy()
            self._atualizar_combos_filtros()
            self._refrescar()
            self._mostrar_detalhe_ref(ref)
            for iid, item in self._tree_ref_map.items():
                if item is ref:
                    self.tree.selection_set(iid)
                    self.tree.see(iid)
                    break

        bar = ttk.Frame(dlg)
        bar.pack(fill="x", padx=16, pady=(0, 12))
        ttk.Button(bar, text="Cancelar", command=dlg.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Salvar", style="Primary.TButton", command=_salvar).pack(side="right")
        if ftype != "multiline":
            dlg.bind("<Return>", _salvar)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

    # ------------------------------------------------- adicionar referência
    def _abrir_adicionar_ref_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Adicionar referência")
        dlg.geometry("680x640")
        dlg.minsize(560, 480)
        dlg.configure(bg=cor("painel"))
        dlg.transient(self)
        dlg.grab_set()

        ttk.Label(
            dlg,
            text="Adicione uma referência individual à biblioteca. Para importar em lote, use '1. Fonte de dados'.",
            wraplength=640,
        ).pack(anchor="w", padx=16, pady=(12, 8))

        outer = tk.Frame(dlg, bg=cor("card"), highlightbackground=cor("grade"), highlightthickness=1)
        outer.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        canvas = tk.Canvas(outer, bg=cor("card"), highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        form = tk.Frame(canvas, bg=cor("card"), padx=14, pady=12)
        win_id = canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        form.columnconfigure(0, weight=1, uniform="af")
        form.columnconfigure(1, weight=1, uniform="af")

        vars_map = {
            "title": tk.StringVar(),
            "authors": tk.StringVar(),
            "year": tk.StringVar(),
            "venue": tk.StringVar(),
            "doc_type": tk.StringVar(value="Artigo"),
            "institution": tk.StringVar(),
            "country": tk.StringVar(),
            "citations": tk.StringVar(),
            "keywords": tk.StringVar(),
            "doi": tk.StringVar(),
            "url": tk.StringVar(),
            "oa_url": tk.StringVar(),
            "language": tk.StringVar(value="Português"),
            "triage": tk.StringVar(value="Sem triagem"),
        }

        def _add_entry(row, col, label, key, colspan=1, values=None, readonly=False):
            wrap = tk.Frame(form, bg=cor("card"))
            wrap.grid(row=row, column=col, columnspan=colspan, sticky="ew",
                      padx=(0, 8) if (col == 0 and colspan == 1) else (0, 0), pady=(0, 8))
            ttk.Label(wrap, text=label, style="CardMuted.TLabel").pack(anchor="w")
            if values is not None:
                w = ttk.Combobox(wrap, textvariable=vars_map[key], values=values,
                                 state="readonly" if readonly else "normal")
            else:
                w = ttk.Entry(wrap, textvariable=vars_map[key])
            w.pack(fill="x", pady=(2, 0))
            return w

        ent_title = _add_entry(0, 0, "Título *", "title", colspan=2)
        _add_entry(1, 0, "Autores (separe por ';')", "authors", colspan=2)
        _add_entry(2, 0, "Ano", "year")
        _add_entry(2, 1, "Citações", "citations")
        _add_entry(3, 0, "Local / Periódico / Evento", "venue", colspan=2)
        _add_entry(4, 0, "Publicação / Evento / Acadêmico", "doc_type",
                   values=list(DOC_TYPE_OPTIONS))
        _add_entry(4, 1, "País", "country", values=sorted(set(COUNTRY_PT_NAMES.values())))
        _add_entry(5, 0, "Instituição", "institution")
        _add_entry(5, 1, "Idioma", "language", values=list(LANGUAGE_OPTIONS))
        _add_entry(6, 0, "Palavras-chave (separe por ';' ou ',')", "keywords", colspan=2)
        _add_entry(7, 0, "DOI", "doi")
        _add_entry(7, 1, "Triagem", "triage",
                   values=[TRIAGE_LABELS[k] for k in ("", "incluir", "talvez", "excluir")],
                   readonly=True)
        _add_entry(8, 0, "URL", "url")
        _add_entry(8, 1, "PDF (Acesso Aberto)", "oa_url")

        abs_wrap = tk.Frame(form, bg=cor("card"))
        abs_wrap.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(abs_wrap, text="Resumo / Abstract", style="CardMuted.TLabel").pack(anchor="w")
        txt_abs = tk.Text(abs_wrap, height=4, wrap="word", font=(FONTE, 9),
                          bg=cor("painel"), fg=cor("texto"), insertbackground=cor("texto"),
                          bd=1, relief="solid", padx=6, pady=4)
        txt_abs.pack(fill="x", pady=(2, 0))

        notes_wrap = tk.Frame(form, bg=cor("card"))
        notes_wrap.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        ttk.Label(notes_wrap, text="Notas", style="CardMuted.TLabel").pack(anchor="w")
        txt_notes = tk.Text(notes_wrap, height=2, wrap="word", font=(FONTE, 9),
                            bg=cor("painel"), fg=cor("texto"), insertbackground=cor("texto"),
                            bd=1, relief="solid", padx=6, pady=4)
        txt_notes.pack(fill="x", pady=(2, 0))

        ent_title.focus_set()
        triage_inv = {v: k for k, v in TRIAGE_LABELS.items()}

        def _criar_ref():
            titulo = vars_map["title"].get().strip()
            if not titulo:
                messagebox.showwarning("Campo obrigatório", "Informe o título da referência.", parent=dlg)
                ent_title.focus_set()
                return None
            year_raw = vars_map["year"].get().strip()
            year_val = None
            if year_raw:
                try:
                    year_val = int(year_raw)
                except ValueError:
                    messagebox.showwarning("Ano inválido", "Informe o ano como número inteiro (ex.: 2025).", parent=dlg)
                    return None
            cit_raw = vars_map["citations"].get().strip()
            cit_val = None
            if cit_raw:
                try:
                    cit_val = int(cit_raw)
                    if cit_val < 0:
                        raise ValueError()
                except ValueError:
                    messagebox.showwarning("Citações inválidas", "Informe um número inteiro >= 0.", parent=dlg)
                    return None
            return Reference(
                title=titulo,
                authors=_split_authors_input(vars_map["authors"].get()),
                year=year_val,
                venue=vars_map["venue"].get().strip(),
                institution=vars_map["institution"].get().strip(),
                country=vars_map["country"].get().strip(),
                citations=cit_val,
                keywords=_split_keywords_input(vars_map["keywords"].get()),
                doi=vars_map["doi"].get().strip(),
                abstract=txt_abs.get("1.0", "end").strip(),
                url=vars_map["url"].get().strip(),
                oa_url=vars_map["oa_url"].get().strip(),
                doc_type=vars_map["doc_type"].get().strip(),
                language=vars_map["language"].get().strip(),
                triage=triage_inv.get(vars_map["triage"].get(), ""),
                notes=txt_notes.get("1.0", "end").strip(),
                source_file="Cadastro manual",
            )

        def _on_add_wheel(ev):
            if ev.num == 4:
                canvas.yview_scroll(-3, "units")
            elif ev.num == 5:
                canvas.yview_scroll(3, "units")
            elif getattr(ev, "delta", 0):
                canvas.yview_scroll(-int(ev.delta / 120) * 3 if abs(ev.delta) >= 120 else (-1 if ev.delta > 0 else 1), "units")

        def _bind_add_wheel(_e):
            canvas.bind_all("<MouseWheel>", _on_add_wheel)
            canvas.bind_all("<Button-4>", _on_add_wheel)
            canvas.bind_all("<Button-5>", _on_add_wheel)

        def _unbind_add_wheel(_e):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")
            self._vincular_scroll_global()

        canvas.bind("<Enter>", _bind_add_wheel)
        canvas.bind("<Leave>", _unbind_add_wheel)

        def _fechar_dlg():
            _unbind_add_wheel(None)
            dlg.destroy()

        def _salvar(fechar: bool):
            nova = _criar_ref()
            if nova is None:
                return
            self._refs.append(nova)
            self._info_export = " · +1 referência manual"
            self._atualizar_combos_filtros()
            self._refrescar()
            self.notebook.select(self.tabela_tab)
            self._mostrar_detalhe_ref(nova)
            for iid, item in self._tree_ref_map.items():
                if item is nova:
                    self.tree.selection_set(iid)
                    self.tree.see(iid)
                    break
            if fechar:
                _fechar_dlg()
            else:
                for k, v in vars_map.items():
                    if k == "doc_type":
                        v.set("Artigo")
                    elif k == "language":
                        v.set("Português")
                    elif k == "triage":
                        v.set("Sem triagem")
                    else:
                        v.set("")
                txt_abs.delete("1.0", "end")
                txt_notes.delete("1.0", "end")
                ent_title.focus_set()

        bar = ttk.Frame(dlg)
        bar.pack(fill="x", padx=16, pady=(0, 12))
        ttk.Button(bar, text="Cancelar", command=_fechar_dlg).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Salvar e adicionar outra",
                   command=lambda: _salvar(False)).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Adicionar Ref.", style="Primary.TButton",
                   command=lambda: _salvar(True)).pack(side="right")
        dlg.protocol("WM_DELETE_WINDOW", _fechar_dlg)
        dlg.bind("<Escape>", lambda _e: _fechar_dlg())
        dlg._vars = vars_map
        dlg._save_ref = _salvar

    def _definir_triagem(self, valor: str):
        if self._selected_ref is None:
            return
        self._selected_ref.triage = valor
        self._preencher_tabela()
        self.status.config(text=f"Triagem atualizada: {TRIAGE_LABELS.get(valor, valor)}")

    def _salvar_nota_ref(self):
        if self._selected_ref is not None:
            self._selected_ref.notes = self.detail_notes.get("1.0", "end").strip()

    def _copiar_citacao_unica(self, formato: str):
        if self._selected_ref is None:
            return
        txt = format_single_reference(self._selected_ref, formato)
        self.clipboard_clear()
        self.clipboard_append(txt)
        self.status.config(text=f"Citação {NOMES_FORMATOS[formato]} copiada para a área de transferência!")

    def _abrir_link_ref(self):
        if self._selected_ref is None:
            return
        url = self._selected_ref.url or (
            f"https://doi.org/{self._selected_ref.doi}" if self._selected_ref.doi else ""
        )
        if url:
            webbrowser.open(url)

    def _abrir_oa_ref(self):
        if self._selected_ref is not None and self._selected_ref.oa_url:
            webbrowser.open(self._selected_ref.oa_url)

    def _atualizar_setas_tabela(self):
        seta = " ▼" if self._sort_rev else " ▲"
        for col, titulo in self._col_titles.items():
            if col == "excluir":
                self.tree.heading(col, text=titulo)
            else:
                self.tree.heading(col, text=f"{titulo}{seta}" if col == self._sort_col else titulo)

    def _ordenar_tabela(self, col: str):
        if col == "excluir":
            self._alternar_selecao_todas_excluir()
            return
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
        self._tree_ref_map = {}
        col = self._sort_col
        if col == "ano":
            key_fn = lambda r: (r.year or 0)
        elif col == "citacoes":
            key_fn = lambda r: (r.citations if r.citations is not None else -1)
        elif col == "autores":
            key_fn = lambda r: _norm_sort(", ".join(r.authors))
        elif col == "local":
            key_fn = lambda r: _norm_sort(r.venue)
        elif col == "triagem":
            key_fn = lambda r: _norm_sort(r.triage)
        else:
            key_fn = lambda r: _norm_sort(r.title)
        ordenadas = sorted(self._filtradas_atuais, key=key_fn, reverse=self._sort_rev)
        for idx, r in enumerate(ordenadas):
            tags = ()
            if r.triage in ("incluir", "talvez", "excluir"):
                tags = (f"tri_{r.triage}",)
            elif idx % 2:
                tags = ("par",)
            marcado = "☑" if id(r) in self._checked_delete_ids else "☐"
            iid = self.tree.insert("", "end", values=(
                marcado, r.title, ", ".join(r.authors), r.year or "", r.venue,
                r.citations if r.citations is not None else "",
                TRIAGE_LABELS.get(r.triage, ""),
            ), tags=tags)
            self._tree_ref_map[iid] = r
        self._atualizar_estado_excluir()

    def _mostrar_estado_inicial(self):
        for w in self._chart_widgets:
            try:
                w.destroy()
            except tk.TclError:
                pass
        self._chart_widgets.clear()
        for widget in self.graficos_inner.winfo_children():
            widget.destroy()

        wrap = tk.Frame(self.graficos_inner, bg=cor("painel"))
        wrap.pack(expand=True, pady=64, padx=32)

        sym_name = "scholar-viz-simbolo-escuro.png" if self.escuro else "scholar-viz-simbolo-cor.png"
        self._empty_logo_ref = self._carregar_png_redimensionado(
            _asset_path("brand", sym_name), 84
        )
        if self._empty_logo_ref is not None:
            tk.Label(wrap, image=self._empty_logo_ref, bg=cor("painel")).pack(pady=(0, 14))

        tk.Label(wrap, text="Importe sua biblioteca de referências",
                 bg=cor("painel"), fg=cor("texto"), font=(FONTE_TITULO, 15, "bold")).pack()
        tk.Label(
            wrap,
            text="Selecione um ou mais arquivos (Google Acadêmico, Zotero ou Mendeley)\n"
                 "na barra lateral ou abra um projeto salvo (.sviz).",
            bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 10), justify="center",
        ).pack(pady=(8, 16))

        chips = tk.Frame(wrap, bg=cor("painel"))
        chips.pack()
        for fmt in [".bib", ".ris", ".csv", ".txt", ".xlsx", ".xls", ".sviz"]:
            tk.Label(
                chips, text=fmt, bg=cor("card"), fg=cor("primaria"),
                highlightbackground=cor("grade"), highlightthickness=1,
                padx=9, pady=4, font=(FONTE, 9, "bold"),
            ).pack(side="left", padx=3)

        tk.Label(
            wrap,
            text="100% offline por padrão · cross-filtering · rede com comunidades · HTML interativo",
            bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 9),
        ).pack(pady=(16, 0))

    def _on_error(self, exc):
        try:
            self.status.config(text="Falha ao executar a operação.")
            messagebox.showerror("Erro", str(exc))
        except tk.TclError:
            pass
