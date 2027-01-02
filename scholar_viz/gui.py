"""Interface gráfica moderna do Scholar Viz (Tkinter + ttk).

Todo o resultado aparece **dentro da própria janela**: cartões de estatísticas,
gráficos embutidos, rede de coautoria interativa e tabela de referências.
O navegador não é utilizado.

Recursos:
- Filtros por categoria na barra lateral, acima do botão de gerar (título,
  autor, instituição, ano, veículo), com atualização em tempo real
- Aba **Rede interativa**: nós visíveis, hover com nome completo e afilhiação,
  clique para expandir/recolher os clusters de colaboração de cada autor
- Botão **Baixar gráfico** no canto superior direito de cada gráfico
- Tema claro/escuro (botão no cabeçalho) e título "Versão Beta"
- Upload de .bib, .ris, .csv, .txt, .xlsx e .xls (Google Acadêmico, Zotero, Mendeley)
- Exportação de referências formatadas (ABNT, APA, Chicago, IEEE)
"""
import os
import subprocess
import sys
import tempfile
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .citations import NOMES_FORMATOS, formatar_referencias
from .filters import aplicar_filtros, anos_disponiveis, venues_disponiveis
from .network_view import NetworkCanvas
from .parsers import load_references
from .report import generate_report
from .visualize import (CHART_BUILDERS, compute_stats, cor, dark_mode_ativo,
                        export_charts_png, set_dark_mode)

import matplotlib.pyplot as plt  # backend Agg já definido pelo visualize

FONTE = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


class ScholarVizApp(tk.Tk):
    def __init__(self):
        # className/appname corrigem o WM_CLASS do Tkinter: sem isso o
        # alternador de janelas do Linux mostra "Tk" em vez do nome do app.
        super().__init__(className="Scholarviz")
        self.tk.call("tk", "appname", "Scholar Viz")
        self.title("Scholar Viz — Versão Beta")
        self.geometry("1200x800")
        self.minsize(1100, 620)

        self.escuro = False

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
        self._filtradas_atuais = []  # subconjunto exibido na janela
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
        style.configure("TFrame", background=cor("painel"))
        style.configure("TLabel", background=cor("painel"), foreground=cor("texto"),
                        font=(FONTE, 10))
        style.configure("Secao.TLabel", background=cor("painel"), foreground=cor("texto"),
                        font=(FONTE, 10, "bold"))
        style.configure("Status.TLabel", background=cor("painel"), foreground=cor("primaria"),
                        font=(FONTE, 9))
        style.configure("TCheckbutton", background=cor("painel"), font=(FONTE, 10))
        style.configure("TEntry", font=(FONTE, 10), fieldbackground=cor("card"))
        style.configure("TCombobox", font=(FONTE, 10), fieldbackground=cor("card"))
        style.configure("TButton", font=(FONTE, 10), padding=6)
        style.configure("Primary.TButton", background=cor("primaria"), foreground="white",
                        font=(FONTE, 11, "bold"), padding=10)
        style.map("Primary.TButton",
                  background=[("active", cor("primaria_escuro")),
                              ("pressed", cor("primaria_escuro"))])
        style.configure("Card.TFrame", background=cor("card"))
        style.configure("CardNumero.TLabel", background=cor("card"), foreground=cor("primaria"),
                        font=(FONTE, 20, "bold"))
        style.configure("CardRotulo.TLabel", background=cor("card"),
                        foreground=cor("texto_suave"), font=(FONTE, 8))
        style.configure("TNotebook", background=cor("painel"))
        style.configure("TNotebook.Tab", font=(FONTE, 10), padding=[16, 8])
        style.configure("Treeview", font=(FONTE, 9), rowheight=28,
                        background=cor("card"), fieldbackground=cor("card"),
                        foreground=cor("texto"))
        style.configure("Treeview.Heading", font=(FONTE, 9, "bold"),
                        background=cor("grade"), foreground=cor("texto"))
        style.map("Treeview", background=[("selected", cor("primaria"))],
                  foreground=[("selected", "white")])

    # -------------------------------------------------------------- interface
    def _construir_interface(self):
        header = tk.Frame(self, bg=cor("primaria"), height=74)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="Scholar Viz", bg=cor("primaria"), fg="white",
                 font=(FONTE, 20, "bold")).pack(side="left", padx=(20, 10), pady=14)
        tk.Label(header, text="Versão Beta", bg=cor("primaria"), fg="white",
                 font=(FONTE, 9, "bold")).pack(side="left", padx=(0, 12), pady=14)
        tk.Label(header, text="Visualizações da sua biblioteca de referências",
                 bg=cor("primaria"), fg="#dbeafe", font=(FONTE, 10)).pack(side="left", pady=14)
        tk.Button(header, text="Modo claro" if self.escuro else "Modo escuro",
                  command=self.alternar_tema, bg=cor("primaria_escuro"), fg="white",
                  bd=0, padx=12, pady=6, font=(FONTE, 9, "bold"),
                  cursor="hand2", activebackground=cor("primaria"),
                  activeforeground="white").pack(side="right", padx=16)

        body = ttk.Frame(self)
        body.pack(side="top", fill="both", expand=True)
        self._construir_sidebar(body)

        main = ttk.Frame(body)
        main.pack(side="left", fill="both", expand=True, padx=12, pady=12)
        self._construir_area_principal(main)
        self._construir_menu()
        self.bind("<Control-n>", lambda e: self._nova_janela())

    # ------------------------------------------------------------------ menu
    def _construir_menu(self):
        menubar = tk.Menu(self)
        menu_arquivo = tk.Menu(menubar, tearoff=0)
        menu_arquivo.add_command(label="Nova aba", accelerator="Ctrl+N",
                                 command=self._nova_janela)
        menu_arquivo.add_separator()
        menu_arquivo.add_command(label="Sair", command=self.destroy)
        menubar.add_cascade(label="Arquivo", menu=menu_arquivo)

        menu_ajuda = tk.Menu(menubar, tearoff=0)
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
            f"Scholar Viz — Versão Beta\nVersão {__version__}\n\n"
            "Visualizações para bibliotecas de referências "
            "(Google Acadêmico, Zotero e Mendeley).\n\n"
            "Contribuído por: Moisés Costa Pinto (@moisescostapinto)\n"
            "Licença: MIT",
            parent=self)

    def alternar_tema(self):
        """Alterna claro/escuro reconstruindo a interface e os gráficos."""
        self.escuro = not self.escuro
        set_dark_mode(self.escuro)
        self._filtro_seq += 1  # invalida atualizações pendentes
        for widget in self.winfo_children():
            widget.destroy()
        self._stats_labels = {}
        self._chart_images = []
        self._configurar_estilo()
        self._construir_interface()
        if self._refs:
            self._refrescar()
        else:
            self._mostrar_estado_inicial()

    # ------------------------------------------------------- barra lateral
    def _construir_sidebar(self, parent):
        # Sidebar rolável: em janelas baixas nenhum controle fica cortado
        container = ttk.Frame(parent, width=320)
        container.pack(side="left", fill="y", padx=(12, 0), pady=12)
        container.pack_propagate(False)
        canvas = tk.Canvas(container, bg=cor("painel"), highlightthickness=0)
        scroll = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        inner = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(item, width=e.width))
        canvas.bind("<MouseWheel>",
                    lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        canvas.bind("<Button-4>", lambda e: canvas.yview_scroll(-1, "units"))
        canvas.bind("<Button-5>", lambda e: canvas.yview_scroll(1, "units"))
        parent = inner  # a partir daqui, os widgets vão para o conteúdo rolável

        ttk.Label(parent, text="1. Biblioteca exportada", style="Secao.TLabel").pack(
            anchor="w", padx=4)
        ttk.Entry(parent, textvariable=self.input_path).pack(fill="x", padx=4, pady=(4, 4))
        ttk.Button(parent, text="Procurar arquivo…", command=self._choose_input).pack(
            fill="x", padx=4, pady=(0, 10))

        ttk.Label(parent, text="2. Relatório HTML (salvo em disco)", style="Secao.TLabel").pack(
            anchor="w", padx=4)
        ttk.Entry(parent, textvariable=self.output_path).pack(fill="x", padx=4, pady=(4, 4))
        ttk.Button(parent, text="Escolher destino…", command=self._choose_output).pack(
            fill="x", padx=4, pady=(0, 10))

        ttk.Checkbutton(parent, text="Exportar gráficos em PNG também",
                        variable=self.export_png, command=self._toggle_png_dir).pack(
            anchor="w", padx=4)
        self.png_entry = ttk.Entry(parent, textvariable=self.png_dir, state="disabled")
        self.png_entry.pack(fill="x", padx=4, pady=(4, 4))
        self.png_button = ttk.Button(parent, text="Escolher pasta…",
                                     command=self._choose_png_dir, state="disabled")
        self.png_button.pack(fill="x", padx=4, pady=(0, 8))

        self._construir_filtros(parent)

        ttk.Button(parent, text="Gerar visualizações", style="Primary.TButton",
                   command=self._generate).pack(fill="x", padx=4, pady=4, ipady=6)
        ttk.Button(parent, text="Exportar citações (ABNT, APA…)",
                   command=self._exportar_citacoes).pack(fill="x", padx=4, pady=(0, 4))

        self.status = ttk.Label(parent, text="", style="Status.TLabel", wraplength=290)
        self.status.pack(anchor="w", padx=4, pady=(10, 0))

        # Rola a sidebar com o mouse em QUALQUER widget dela (entries, botões…),
        # não apenas sobre o canvas — essencial para rolar em janelas baixas.
        def rolar(e):
            para_cima = (getattr(e, "num", None) == 4) or (getattr(e, "delta", 0) > 0)
            canvas.yview_scroll(-1 if para_cima else 1, "units")

        def _vincular(widget):
            widget.bind("<MouseWheel>", rolar)
            widget.bind("<Button-4>", rolar)
            widget.bind("<Button-5>", rolar)
            for filho in widget.winfo_children():
                _vincular(filho)

        _vincular(inner)

    # ---------------------------------------------------------------- filtros
    def _construir_filtros(self, parent):
        ttk.Label(parent, text="Filtrar por:", style="Secao.TLabel").pack(
            anchor="w", padx=4, pady=(6, 2))
        for rotulo, var in [("Título", self.f_titulo), ("Autor", self.f_autor),
                            ("Instituição", self.f_instituicao)]:
            ttk.Label(parent, text=rotulo).pack(anchor="w", padx=4)
            entry = ttk.Entry(parent, textvariable=var)
            entry.pack(fill="x", padx=4, pady=(2, 4))
            entry.bind("<KeyRelease>", self._agendar_filtro)
        ttk.Label(parent, text="Ano").pack(anchor="w", padx=4)
        self.combo_ano = ttk.Combobox(parent, textvariable=self.f_ano, state="readonly")
        self.combo_ano.pack(fill="x", padx=4, pady=(2, 4))
        self.combo_ano.bind("<<ComboboxSelected>>", lambda e: self._refrescar())
        ttk.Label(parent, text="Veículo").pack(anchor="w", padx=4)
        self.combo_venue = ttk.Combobox(parent, textvariable=self.f_venue, state="readonly")
        self.combo_venue.pack(fill="x", padx=4, pady=(2, 4))
        self.combo_venue.bind("<<ComboboxSelected>>", lambda e: self._refrescar())
        ttk.Button(parent, text="Limpar filtros", command=self._limpar_filtros).pack(
            fill="x", padx=4, pady=(2, 8))
        if self._refs:  # valores recriados ao alternar o tema
            self.combo_ano["values"] = ["Todos"] + [str(a) for a in anos_disponiveis(self._refs)]
            self.combo_venue["values"] = ["Todos"] + venues_disponiveis(self._refs)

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
        """Aplica os filtros e atualiza cartões, gráficos, rede e tabela."""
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
        dialogo.geometry("680x520")
        dialogo.transient(self)

        topo = ttk.Frame(dialogo)
        topo.pack(fill="x", padx=12, pady=(12, 6))
        ttk.Label(topo, text="Formato:").pack(side="left")
        var_formato = tk.StringVar(value="ABNT")
        combo = ttk.Combobox(topo, textvariable=var_formato, state="readonly", width=12,
                             values=list(NOMES_FORMATOS.values()))
        combo.pack(side="left", padx=(6, 12))

        area = ttk.Frame(dialogo)
        area.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        texto = tk.Text(area, wrap="word", font=(FONTE, 10),
                        bg=cor("card"), fg=cor("texto"), insertbackground=cor("texto"))
        scroll = ttk.Scrollbar(area, orient="vertical", command=texto.yview)
        texto.configure(yscrollcommand=scroll.set)
        texto.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        def salvar():
            self._salvar_citacoes(dialogo, var_formato, texto)

        ttk.Button(topo, text="Salvar como…", command=salvar).pack(side="right")

        def atualizar_preview(*_):
            chave = [k for k, v in NOMES_FORMATOS.items() if v == var_formato.get()][0]
            conteudo = formatar_referencias(self._refs, chave)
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
        self._info_export = (f" · HTML: {output}"
                             + (f" · {png_count} PNGs exportados" if png_count else ""))
        self.combo_ano["values"] = ["Todos"] + [str(a) for a in anos_disponiveis(refs)]
        self.combo_ano.set("Todos")
        self.combo_venue["values"] = ["Todos"] + venues_disponiveis(refs)
        self.combo_venue.set("Todos")
        self._refrescar()

    def _renderizar_graficos(self, refs):
        """Salva cópias em PNG dos gráficos para exibição na janela.

        Retorna lista de (título, slug, caminho_do_arquivo).
        """
        images = []
        for title, slug, builder in CHART_BUILDERS:
            fig = builder(refs)
            if fig is None:
                continue
            path = os.path.join(self._temp_dir, slug + ".png")
            fig.savefig(path, format="png", dpi=75, bbox_inches="tight",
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
            return  # uma filtragem mais recente (ou troca de tema) já foi aplicada
        try:
            self._filtradas_atuais = filtradas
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
                         bg=cor("painel"), fg=cor("texto_suave"),
                         font=(FONTE, 11)).pack(pady=40)
            for title, slug, path in images:
                card = tk.Frame(self.graficos_inner, bg=cor("card"))
                card.pack(fill="x", padx=4, pady=(0, 12))
                cab = tk.Frame(card, bg=cor("card"))
                cab.pack(fill="x", padx=14, pady=(10, 4))
                tk.Label(cab, text=title, bg=cor("card"), fg=cor("texto"),
                         font=(FONTE, 11, "bold")).pack(side="left")
                ttk.Button(cab, text="Baixar gráfico",
                           command=lambda s=slug: self._baixar_grafico(s)).pack(side="right")
                img = tk.PhotoImage(file=path)
                self._chart_images.append(img)
                tk.Label(card, image=img, bg=cor("card")).pack(padx=10, pady=(0, 10))

            for item in self.tree.get_children():
                self.tree.delete(item)
            ordenadas = sorted(filtradas, key=lambda r: (r.year or 0), reverse=True)
            for idx, r in enumerate(ordenadas):
                self.tree.insert("", "end", values=(
                    r.title, ", ".join(r.authors), r.year or "", r.venue,
                    r.citations if r.citations is not None else "",
                ), tags=("par",) if idx % 2 else ())

            self.network_view.set_refs(filtradas)

            self.status.config(
                text=f"Mostrando {len(filtradas)} de {len(self._refs)} referências"
                     f"{self._info_export}")
        except tk.TclError:
            pass  # interface reconstruída durante a atualização (troca de tema)

    # ---------------------------------------------------------------- abas
    def _construir_area_principal(self, parent):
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
        self._construir_aba_rede(notebook)
        self._construir_aba_tabela(notebook)
        notebook.add(self.graficos_tab, text="  Gráficos  ")
        notebook.add(self.rede_tab, text="  Rede interativa  ")
        notebook.add(self.tabela_tab, text="  Referências  ")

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

    def _construir_aba_rede(self, notebook):
        self.rede_tab = ttk.Frame(notebook)
        self.network_view = NetworkCanvas(self.rede_tab)
        self.network_view.pack(fill="both", expand=True)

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
        self.tree.tag_configure("par", background=cor("painel"))

    def _mostrar_estado_inicial(self):
        tk.Label(
            self.graficos_inner,
            text="Selecione uma biblioteca exportada na barra lateral e clique em\n"
                 "“Gerar visualizações”.\n\n"
                 "Os filtros ficam na barra lateral, acima do botão de gerar.\n"
                 "Na aba “Rede interativa”, passe o mouse sobre um autor para ver\n"
                 "nome e afiliação e clique no nó para expandir as colaborações.",
            bg=cor("painel"), fg=cor("texto_suave"), font=(FONTE, 12),
        ).pack(padx=40, pady=60)

    def _on_error(self, exc):
        try:
            self.status.config(text="Falha ao gerar as visualizações.")
            messagebox.showerror("Erro", str(exc))
        except tk.TclError:
            pass
