"""Interface gráfica moderna do Scholar Viz (Tkinter + ttk).

Todo o resultado aparece **dentro da própria janela**: cartões de estatísticas,
gráficos embutidos em aba rolável e tabela de referências. O navegador não é
utilizado. Dependências: apenas o Tkinter 8.6+ (exibição nativa de PNG).

Inclui filtros por categoria (título, autor, instituição, ano e veículo) que
atualizam a visualização em tempo real sobre a biblioteca carregada.
"""
import os
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .filters import aplicar_filtros, anos_disponiveis, venues_disponiveis
from .parsers import load_references
from .report import generate_report
from .visualize import CHART_BUILDERS, compute_stats, export_charts_png

import matplotlib.pyplot as plt  # backend Agg já definido pelo visualize

COR_PRIMARIA = "#2563eb"
COR_PRIMARIA_ESCURO = "#1d4ed8"
COR_FUNDO = "#f1f5f9"
COR_TEXTO = "#0f172a"
COR_TEXTO_SUAVE = "#64748b"

FONTE = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


class ScholarVizApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scholar Viz")
        self.geometry("1200x800")
        self.minsize(1100, 620)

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

        self._refs = []            # biblioteca carregada (completa)
        self._filtro_seq = 0       # controle de resultados obsoletos
        self._filtro_job = None    # debounce da digitação
        self._info_export = ""

        self._chart_images = []  # mantém as PhotoImage vivas
        self._temp_dir = tempfile.mkdtemp(prefix="scholar-viz-")
        self._stats_labels = {}

        self._configurar_estilo()
        self._construir_interface()
        self._mostrar_estado_inicial()

    # ------------------------------------------------------------------ estilo
    def _configurar_estilo(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=COR_FUNDO)
        style.configure("TLabel", background=COR_FUNDO, foreground=COR_TEXTO,
                        font=(FONTE, 10))
        style.configure("Secao.TLabel", background=COR_FUNDO, foreground=COR_TEXTO,
                        font=(FONTE, 10, "bold"))
        style.configure("Status.TLabel", background=COR_FUNDO, foreground=COR_PRIMARIA,
                        font=(FONTE, 9))
        style.configure("TCheckbutton", background=COR_FUNDO, font=(FONTE, 10))
        style.configure("TEntry", font=(FONTE, 10), fieldbackground="white")
        style.configure("TCombobox", font=(FONTE, 10), fieldbackground="white")
        style.configure("TButton", font=(FONTE, 10), padding=6)
        style.configure("Primary.TButton", background=COR_PRIMARIA, foreground="white",
                        font=(FONTE, 11, "bold"), padding=10)
        style.map("Primary.TButton",
                  background=[("active", COR_PRIMARIA_ESCURO),
                              ("pressed", COR_PRIMARIA_ESCURO)])
        style.configure("Card.TFrame", background="white")
        style.configure("CardNumero.TLabel", background="white", foreground=COR_PRIMARIA,
                        font=(FONTE, 20, "bold"))
        style.configure("CardRotulo.TLabel", background="white", foreground=COR_TEXTO_SUAVE,
                        font=(FONTE, 8))
        style.configure("TNotebook", background=COR_FUNDO)
        style.configure("TNotebook.Tab", font=(FONTE, 10), padding=[16, 8])
        style.configure("Treeview", font=(FONTE, 9), rowheight=28,
                        background="white", fieldbackground="white", foreground=COR_TEXTO)
        style.configure("Treeview.Heading", font=(FONTE, 9, "bold"), background="#e2e8f0")
        style.map("Treeview", background=[("selected", COR_PRIMARIA)],
                  foreground=[("selected", "white")])

    # -------------------------------------------------------------- interface
    def _construir_interface(self):
        header = tk.Frame(self, bg=COR_PRIMARIA, height=74)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="Scholar Viz", bg=COR_PRIMARIA, fg="white",
                 font=(FONTE, 20, "bold")).pack(side="left", padx=(20, 12), pady=14)
        tk.Label(header, text="Visualizações da sua biblioteca de referências",
                 bg=COR_PRIMARIA, fg="#dbeafe", font=(FONTE, 10)).pack(side="left", pady=14)

        body = ttk.Frame(self)
        body.pack(side="top", fill="both", expand=True)

        sidebar = ttk.Frame(body, width=300)
        sidebar.pack(side="left", fill="y", padx=(12, 0), pady=12)
        sidebar.pack_propagate(False)
        self._construir_sidebar(sidebar)

        main = ttk.Frame(body)
        main.pack(side="left", fill="both", expand=True, padx=12, pady=12)
        self._construir_area_principal(main)

    def _construir_sidebar(self, parent):
        ttk.Label(parent, text="1. Biblioteca exportada", style="Secao.TLabel").pack(
            anchor="w", padx=4)
        ttk.Entry(parent, textvariable=self.input_path).pack(fill="x", padx=4, pady=(4, 4))
        ttk.Button(parent, text="Procurar arquivo…", command=self._choose_input).pack(
            fill="x", padx=4, pady=(0, 12))

        ttk.Label(parent, text="2. Relatório HTML (salvo em disco)", style="Secao.TLabel").pack(
            anchor="w", padx=4)
        ttk.Entry(parent, textvariable=self.output_path).pack(fill="x", padx=4, pady=(4, 4))
        ttk.Button(parent, text="Escolher destino…", command=self._choose_output).pack(
            fill="x", padx=4, pady=(0, 12))

        ttk.Checkbutton(parent, text="Exportar gráficos em PNG também",
                        variable=self.export_png, command=self._toggle_png_dir).pack(
            anchor="w", padx=4)
        self.png_entry = ttk.Entry(parent, textvariable=self.png_dir, state="disabled")
        self.png_entry.pack(fill="x", padx=4, pady=(4, 4))
        self.png_button = ttk.Button(parent, text="Escolher pasta…",
                                     command=self._choose_png_dir, state="disabled")
        self.png_button.pack(fill="x", padx=4, pady=(0, 16))

        ttk.Button(parent, text="Gerar visualizações", style="Primary.TButton",
                   command=self._generate).pack(fill="x", padx=4, pady=4, ipady=6)

        self.status = ttk.Label(parent, text="", style="Status.TLabel", wraplength=280)
        self.status.pack(anchor="w", padx=4, pady=(10, 0))

    def _construir_area_principal(self, parent):
        self._construir_barra_filtros(parent)

        cards = ttk.Frame(parent)
        cards.pack(fill="x", pady=(0, 12))
        for chave, rotulo in [("total", "Referências"), ("autores", "Autores"),
                              ("periodo", "Período"), ("citacoes", "Citações")]:
            card = ttk.Frame(cards, style="Card.TFrame", padding=14)
            card.pack(side="left", fill="x", expand=True, padx=(0, 10))
            numero = ttk.Label(card, text="—", style="CardNumero.TLabel")
            numero.pack(anchor="w")
            ttk.Label(card, text=rotulo.upper(), style="CardRotulo.TLabel").pack(anchor="w")
            self._stats_labels[chave] = numero

        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True)
        self._construir_aba_graficos(notebook)
        self._construir_aba_tabela(notebook)
        notebook.add(self.graficos_tab, text="  Gráficos  ")
        notebook.add(self.tabela_tab, text="  Referências  ")

    # ---------------------------------------------------------------- filtros
    def _construir_barra_filtros(self, parent):
        barra = ttk.Frame(parent)
        barra.pack(fill="x", pady=(0, 12))
        ttk.Label(barra, text="Filtrar:", style="Secao.TLabel").pack(side="left", padx=(0, 8))

        linha1 = ttk.Frame(barra)
        linha1.pack(fill="x", expand=True)
        ttk.Label(linha1, text="Título").pack(side="left")
        self.entry_titulo = ttk.Entry(linha1, textvariable=self.f_titulo)
        self.entry_titulo.pack(side="left", fill="x", expand=True, padx=(4, 12))
        ttk.Label(linha1, text="Autor").pack(side="left")
        self.entry_autor = ttk.Entry(linha1, textvariable=self.f_autor)
        self.entry_autor.pack(side="left", fill="x", expand=True, padx=(4, 0))

        linha2 = ttk.Frame(barra)
        linha2.pack(fill="x", expand=True, pady=(6, 0))
        ttk.Label(linha2, text="Instituição").pack(side="left")
        self.entry_inst = ttk.Entry(linha2, textvariable=self.f_instituicao)
        self.entry_inst.pack(side="left", fill="x", expand=True, padx=(4, 12))
        ttk.Label(linha2, text="Ano").pack(side="left")
        self.combo_ano = ttk.Combobox(linha2, textvariable=self.f_ano,
                                      state="readonly", width=10)
        self.combo_ano.pack(side="left", padx=(4, 12))
        ttk.Label(linha2, text="Veículo").pack(side="left")
        self.combo_venue = ttk.Combobox(linha2, textvariable=self.f_venue,
                                        state="readonly", width=18)
        self.combo_venue.pack(side="left", padx=(4, 8))
        ttk.Button(linha2, text="Limpar", command=self._limpar_filtros).pack(side="left")

        for entry in (self.entry_titulo, self.entry_autor, self.entry_inst):
            entry.bind("<KeyRelease>", self._agendar_filtro)
        self.combo_ano.bind("<<ComboboxSelected>>", lambda e: self._refrescar())
        self.combo_venue.bind("<<ComboboxSelected>>", lambda e: self._refrescar())

    def _agendar_filtro(self, _event=None):
        if self._filtro_job is not None:
            self.after_cancel(self._filtro_job)
        self._filtro_job = self.after(400, self._refrescar)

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
        self._refrescar()

    def _refrescar(self):
        """Aplica os filtros e atualiza cartões, gráficos e tabela (em thread)."""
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
            filetypes=[("Exportações do Scholar", "*.bib *.ris *.csv"),
                       ("BibTeX", "*.bib"), ("RIS", "*.ris"), ("CSV", "*.csv"),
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
        self._info_export = (f" · HTML: {output}"
                             + (f" · {png_count} PNGs exportados" if png_count else ""))
        self.combo_ano["values"] = ["Todos"] + [str(a) for a in anos_disponiveis(refs)]
        self.combo_ano.set("Todos")
        self.combo_venue["values"] = ["Todos"] + venues_disponiveis(refs)
        self.combo_venue.set("Todos")
        self._refrescar()

    def _renderizar_graficos(self, refs):
        """Salva uma cópia de cada gráfico em PNG para exibição na janela."""
        images = []
        for title, slug, builder in CHART_BUILDERS:
            fig = builder(refs)
            if fig is None:
                continue
            path = os.path.join(self._temp_dir, slug + ".png")
            fig.savefig(path, format="png", dpi=75, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            images.append((title, path))
        return images

    def _on_refresco(self, filtradas, stats, images, seq):
        if seq != self._filtro_seq:
            return  # uma filtragem mais recente já foi aplicada

        periodo = (f'{stats["ano_inicial"]}–{stats["ano_final"]}'
                   if stats["ano_inicial"] else "—")
        citacoes = stats["citacoes_total"] if stats["citacoes_total"] is not None else "—"
        self._stats_labels["total"].config(text=str(stats["total"]))
        self._stats_labels["autores"].config(text=str(stats["autores"]))
        self._stats_labels["periodo"].config(text=periodo)
        self._stats_labels["citacoes"].config(text=str(citacoes))

        for widget in self.graficos_inner.winfo_children():
            widget.destroy()
        self._chart_images = []
        if not filtradas:
            tk.Label(self.graficos_inner,
                     text="Nenhuma referência corresponde aos filtros.",
                     bg=COR_FUNDO, fg=COR_TEXTO_SUAVE, font=(FONTE, 11)).pack(pady=40)
        for title, path in images:
            card = tk.Frame(self.graficos_inner, bg="white")
            card.pack(fill="x", padx=4, pady=(0, 12))
            tk.Label(card, text=title, bg="white", fg=COR_TEXTO,
                     font=(FONTE, 11, "bold")).pack(anchor="w", padx=14, pady=(10, 4))
            img = tk.PhotoImage(file=path)
            self._chart_images.append(img)
            tk.Label(card, image=img, bg="white").pack(padx=10, pady=(0, 10))

        for item in self.tree.get_children():
            self.tree.delete(item)
        ordenadas = sorted(filtradas, key=lambda r: (r.year or 0), reverse=True)
        for idx, r in enumerate(ordenadas):
            self.tree.insert("", "end", values=(
                r.title, ", ".join(r.authors), r.year or "", r.venue,
                r.citations if r.citations is not None else "",
            ), tags=("par",) if idx % 2 else ())

        self.status.config(
            text=f"Mostrando {len(filtradas)} de {len(self._refs)} referências"
                 f"{self._info_export}")

    # ---------------------------------------------------------------- abas
    def _construir_aba_graficos(self, notebook):
        self.graficos_tab = ttk.Frame(notebook)
        self.canvas_graficos = tk.Canvas(self.graficos_tab, bg=COR_FUNDO,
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

        self.graficos_inner = tk.Frame(self.canvas_graficos, bg=COR_FUNDO)
        self.canvas_graficos.create_window((0, 0), window=self.graficos_inner, anchor="nw")
        self.graficos_inner.bind(
            "<Configure>",
            lambda e: self.canvas_graficos.configure(
                scrollregion=self.canvas_graficos.bbox("all")))
        self.canvas_graficos.bind("<MouseWheel>", self._rolar)
        self.canvas_graficos.bind("<Button-4>",
                                  lambda e: self.canvas_graficos.yview_scroll(-1, "units"))
        self.canvas_graficos.bind("<Button-5>",
                                  lambda e: self.canvas_graficos.yview_scroll(1, "units"))

    def _rolar(self, event):
        self.canvas_graficos.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _construir_aba_tabela(self, notebook):
        self.tabela_tab = ttk.Frame(notebook)
        colunas = ("titulo", "autores", "ano", "local", "citacoes")
        self.tree = ttk.Treeview(self.tabela_tab, columns=colunas, show="headings")
        self.tree.heading("titulo", text="Título")
        self.tree.heading("autores", text="Autores")
        self.tree.heading("ano", text="Ano")
        self.tree.heading("local", text="Local")
        self.tree.heading("citacoes", text="Citações")
        self.tree.column("titulo", width=360)
        self.tree.column("autores", width=230)
        self.tree.column("ano", width=60, anchor="center")
        self.tree.column("local", width=210)
        self.tree.column("citacoes", width=80, anchor="center")
        vsb = ttk.Scrollbar(self.tabela_tab, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self.tabela_tab, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tabela_tab.rowconfigure(0, weight=1)
        self.tabela_tab.columnconfigure(0, weight=1)
        self.tree.tag_configure("par", background="#f8fafc")

    def _mostrar_estado_inicial(self):
        tk.Label(
            self.graficos_inner,
            text="Selecione uma biblioteca exportada ao lado e clique em\n"
                 "“Gerar visualizações” para ver os gráficos aqui.\n\n"
                 "Use a barra de filtros para refinar por título, autor,\n"
                 "instituição, ano ou veículo.",
            bg=COR_FUNDO, fg=COR_TEXTO_SUAVE, font=(FONTE, 12),
        ).pack(padx=40, pady=60)

    def _on_error(self, exc):
        self.status.config(text="Falha ao gerar as visualizações.")
        messagebox.showerror("Erro", str(exc))
