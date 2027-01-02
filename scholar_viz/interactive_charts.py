"""Cartões de gráfico interativos embutidos no Tkinter (zero dependência de ImageTk).

Usa Matplotlib Agg -> PNG em memória -> tk.PhotoImage(data=...) com mapa exato
de áreas clicáveis (hit-testing em coordenadas de pixels) para garantir:
- Hover tooltip com valor exato, % do total e contexto em QUALQUER sistema
  (mesmo sem o pacote python3-pil.imagetk instalado)
- Cross-filtering por clique (ano, autor, periódico, palavra-chave, artigo ou
  célula autor x ano)
- Controles no cabeçalho: Top N (com opção "Tudo" em Publicações por ano),
  escala Linear/Log, Tela cheia (com zoom), Baixar PNG (150 DPI) e Exportar
  .txt (na Nuvem de palavras, formato "palavra, numero")
- Bloco de Análise por IA embaixo de cada gráfico com botão "Analisar com IA",
  "Copiar texto" e truncamento em 3 linhas com "Leia mais" / "Mostrar menos"
"""
import io
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, ttk

import matplotlib.pyplot as plt

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    _HAS_TKAGG = True
except Exception:
    _HAS_TKAGG = False

from .countries import point_in_ring
from .visualize import cor, dark_mode_ativo, get_word_frequencies


def _wrap_text_lines(text: str, font_obj: tkfont.Font, max_px: int) -> list[str]:
    """Quebra o texto em linhas reais conforme a largura em pixels da fonte."""
    max_px = max(max_px, 220)
    lines = []
    for raw_para in (text or "").splitlines():
        para = raw_para.strip()
        if not para:
            lines.append("")
            continue
        words = para.split()
        cur = ""
        for w in words:
            cand = w if not cur else f"{cur} {w}"
            if font_obj.measure(cand) <= max_px:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


class InteractiveChartCard(tk.Frame):
    def __init__(
        self,
        parent,
        title: str,
        slug: str,
        builder,
        refs: list,
        on_cross_filter=None,
        on_select_ref=None,
        allow_top_n: bool = True,
        allow_all_option: bool = False,
        allow_log: bool = False,
        allow_export_txt: bool = False,
        default_top_n: int | str = 10,
        incluir_resumo: bool = False,
        font_title: str = "Plus Jakarta Sans",
        font_ui: str = "DM Sans",
        on_status=None,
        ai_entry: dict | None = None,
        on_request_ai=None,
    ):
        super().__init__(parent, bg=cor("card"), highlightbackground=cor("grade"),
                         highlightthickness=1, bd=0)
        self.title_text = title
        self.slug = slug
        self.builder = builder
        self.refs = refs
        self.on_cross_filter = on_cross_filter
        self.on_select_ref = on_select_ref
        self.allow_top_n = allow_top_n
        self.allow_all_option = allow_all_option
        self.allow_log = allow_log
        self.allow_export_txt = allow_export_txt
        self.incluir_resumo = incluir_resumo
        self.font_title = font_title
        self.font_ui = font_ui
        self.on_status = on_status
        self.on_request_ai = on_request_ai

        self._ai_entry = dict(ai_entry) if ai_entry else None
        self._ai_loading = False
        self._ai_error = ""
        self._ai_expanded = False
        self._ai_last_width = 760
        self._copy_reset_job = None

        self.top_n_var = tk.StringVar(value=str(default_top_n))
        self.log_var = tk.BooleanVar(value=False)

        self._photo_ref = None
        self._img_label = None
        self._hitboxes = []       # [(kind, coords, payload, tooltip_text)]
        self._tooltip_win = None
        self._render_ok = False
        self._meta_kind = None
        self._hint_lbl = None
        self._body = None

        self._ai_font = tkfont.Font(family=self.font_ui, size=9)
        self._build_chrome()
        self.render()
        self._refresh_ai_panel()

    def _build_chrome(self):
        self.cab = tk.Frame(self, bg=cor("card"))
        self.cab.pack(fill="x", padx=16, pady=(12, 6))

        self.lbl_title = tk.Label(
            self.cab, text=self.title_text, bg=cor("card"), fg=cor("texto"),
            font=(self.font_title, 11, "bold")
        )
        self.lbl_title.pack(side="left")

        controls = tk.Frame(self.cab, bg=cor("card"))
        controls.pack(side="right")

        if self.allow_top_n:
            tk.Label(controls, text="Top:", bg=cor("card"), fg=cor("texto_suave"),
                     font=(self.font_ui, 8)).pack(side="left", padx=(0, 3))
            vals = ("Tudo", "5", "10", "15", "20") if self.allow_all_option else ("5", "10", "15", "20")
            cb = ttk.Combobox(
                controls, textvariable=self.top_n_var, width=5 if self.allow_all_option else 4,
                values=vals, state="readonly"
            )
            cb.pack(side="left", padx=(0, 8))
            cb.bind("<<ComboboxSelected>>", lambda _e: self.render())

        if self.allow_log:
            ttk.Checkbutton(
                controls, text="Escala log", variable=self.log_var,
                command=self.render
            ).pack(side="left", padx=(0, 8))

        ttk.Button(controls, text="Tela cheia", command=self._open_fullscreen).pack(side="left", padx=(0, 5))
        if self.allow_export_txt:
            ttk.Button(controls, text="Exportar .txt", command=self._export_txt).pack(side="left", padx=(0, 5))
        ttk.Button(controls, text="Baixar PNG", command=self._save_png).pack(side="left")

        self._body = tk.Frame(self, bg=cor("card"))
        self._body.pack(fill="both", expand=True, padx=10, pady=(2, 4))

        self._hint_lbl = tk.Label(
            self, text="", bg=cor("card"), fg=cor("texto_suave"),
            font=(self.font_ui, 8)
        )
        self._hint_lbl.pack(anchor="w", padx=14, pady=(0, 6))

        # Painel de Análise por IA logo abaixo do gráfico
        self._ai_divider = tk.Frame(self, bg=cor("grade"), height=1)
        self._ai_divider.pack(fill="x", padx=14, pady=(0, 0))

        self._ai_box = tk.Frame(self, bg=cor("painel"), highlightbackground=cor("grade"),
                                highlightthickness=1, bd=0)
        self._ai_box.pack(fill="x", padx=14, pady=(8, 12))

        ai_head = tk.Frame(self._ai_box, bg=cor("painel"))
        ai_head.pack(fill="x", padx=10, pady=(7, 3))

        left_h = tk.Frame(ai_head, bg=cor("painel"))
        left_h.pack(side="left", fill="x", expand=True)
        self._ai_title_lbl = tk.Label(
            left_h, text="Análise por IA", bg=cor("painel"), fg=cor("primaria"),
            font=(self.font_ui, 9, "bold")
        )
        self._ai_title_lbl.pack(side="left")
        self._ai_badge_lbl = tk.Label(
            left_h, text="", bg=cor("painel"), fg=cor("texto_suave"),
            font=(self.font_ui, 8)
        )
        self._ai_badge_lbl.pack(side="left", padx=(6, 0))

        right_h = tk.Frame(ai_head, bg=cor("painel"))
        right_h.pack(side="right")
        self._ai_btn_copy = ttk.Button(right_h, text="Copiar texto", command=self._copy_ai_text)
        self._ai_btn_copy.pack(side="right", padx=(5, 0))
        self._ai_btn_run = ttk.Button(right_h, text="Analisar com IA", command=self._trigger_ai)
        self._ai_btn_run.pack(side="right")

        self._ai_text_lbl = tk.Label(
            self._ai_box, text="", bg=cor("painel"), fg=cor("texto"),
            font=(self.font_ui, 9), justify="left", anchor="w"
        )
        self._ai_text_lbl.pack(fill="x", padx=10, pady=(0, 4))

        self._ai_more_btn = tk.Label(
            self._ai_box, text="", bg=cor("painel"), fg=cor("primaria"),
            font=(self.font_ui, 8, "bold"), cursor="hand2", anchor="w"
        )
        self._ai_more_btn.bind("<Button-1>", self._toggle_ai_expand)
        self._ai_box.bind("<Configure>", self._on_ai_box_resize)

    def get_current_top_n(self) -> int | None:
        if not self.allow_top_n:
            return None
        raw = (self.top_n_var.get() or "").strip().lower()
        if raw in ("", "tudo", "todos", "all"):
            return None
        try:
            return int(raw)
        except ValueError:
            return 10

    def _build_figure(self, force_top_n="UNSET", force_log=None):
        kwargs = {"incluir_resumo": self.incluir_resumo}
        if self.allow_top_n:
            kwargs["n"] = self.get_current_top_n() if force_top_n == "UNSET" else force_top_n
        if self.allow_log:
            kwargs["log_scale"] = bool(self.log_var.get() if force_log is None else force_log)
        return self.builder(self.refs, **kwargs)

    def _extract_hitboxes(self, fig, dpi: float):
        """Converte barras, pontos e células Matplotlib em hitboxes em pixels."""
        meta = getattr(fig, "_sv_meta", None)
        if not meta or not fig.axes:
            return []
        ax = fig.axes[0]
        fig_h_px = fig.get_figheight() * dpi
        kind = meta.get("kind")
        self._meta_kind = kind
        boxes = []

        if kind in ("bar_v", "bar_h"):
            bars = meta.get("bars") or []
            tot = max(meta.get("total", 1), 1)
            unit = meta.get("unit", "publicação(ões)")
            fk = meta.get("filter_key")
            for idx, bar in enumerate(bars):
                bb = bar.get_window_extent(fig.canvas.get_renderer())
                x1, x2 = bb.x0, bb.x1
                y1, y2 = fig_h_px - bb.y1, fig_h_px - bb.y0
                lbl = meta["labels"][idx]
                val = meta["values"][idx]
                pct = 100.0 * val / tot
                short = (str(lbl)[:48] + "…") if len(str(lbl)) > 48 else str(lbl)
                acao = "Clique para abrir detalhes" if fk == "ref" else "Clique para filtrar"
                tip = f"{short}\n{val} {unit} ({pct:.1f}%)\n{acao}"
                payload = ("ref", meta["refs"][idx]) if fk == "ref" else ("filter", {fk: lbl})
                boxes.append(("rect", (x1 - 2, y1 - 2, x2 + 2, y2 + 2), payload, tip))

        elif kind == "scatter":
            xs = meta.get("xs") or []
            ys = meta.get("ys") or []
            refs = meta.get("refs") or []
            pts_disp = ax.transData.transform(list(zip(xs, ys))) if xs else []
            for idx, (px, py) in enumerate(pts_disp):
                cx = float(px)
                cy = float(fig_h_px - py)
                r = refs[idx]
                short = (r.title[:48] + "…") if len(r.title) > 48 else r.title
                auth = r.authors[0] if r.authors else "Sem autor"
                tip = f"{short}\n{auth} · {r.year}\n{r.citations} citações · Clique para detalhes"
                boxes.append(("circle", (cx, cy, 13.0), ("ref", r), tip))

        elif kind == "heatmap":
            grid = meta.get("grid")
            authors = meta.get("authors") or []
            years = meta.get("years") or []
            if grid is not None:
                nrows, ncols = grid.shape
                for row in range(nrows):
                    for col in range(ncols):
                        p0 = ax.transData.transform((col - 0.5, row - 0.5))
                        p1 = ax.transData.transform((col + 0.5, row + 0.5))
                        x1, x2 = min(p0[0], p1[0]), max(p0[0], p1[0])
                        y1, y2 = fig_h_px - max(p0[1], p1[1]), fig_h_px - min(p0[1], p1[1])
                        val = int(grid[row, col])
                        tip = f"{authors[row]}\n{years[col]}: {val} publicação(ões)\nClique para filtrar"
                        boxes.append(("rect", (x1, y1, x2, y2),
                                      ("filter", {"autor": authors[row], "ano": years[col]}), tip))

        elif kind == "world_map":
            polys = meta.get("polygons") or []
            tot = max(meta.get("total", 1), 1)
            for _iso3, name_pt, proj_ring, entry in polys:
                disp_pts = ax.transData.transform(proj_ring)
                ring_px = [(float(px), float(fig_h_px - py)) for px, py in disp_pts]
                xs = [p[0] for p in ring_px]
                ys = [p[1] for p in ring_px]
                bbox = (min(xs), min(ys), max(xs), max(ys))
                if entry and entry.get("citations", 0) > 0:
                    cits = entry["citations"]
                    pct = 100.0 * cits / tot
                    top_t = entry.get("top_title", "")
                    if len(top_t) > 54:
                        top_t = top_t[:53] + "…"
                    top_a = entry.get("top_author", "Autor não informado")
                    tip = (
                        f"{name_pt}\n"
                        f"Citações: {cits} ({pct:.1f}%) · {entry.get('papers', 0)} trabalho(s)\n"
                        f"Mais citado: {top_t}\n"
                        f"Autor: {top_a}\n"
                        "Clique para abrir detalhes"
                    )
                    payload = ("ref", entry.get("top_ref"))
                else:
                    tip = f"{name_pt}\nSem citações registradas no recorte"
                    payload = None
                boxes.append(("poly", (bbox, ring_px), payload, tip))
        return boxes

    def render(self):
        self._hide_tooltip()
        for child in self._body.winfo_children():
            child.destroy()
        self._hitboxes = []
        self._meta_kind = None

        fig = self._build_figure()
        if fig is None:
            self._render_ok = False
            return

        self._render_ok = True
        dpi = 105.0
        fig.set_dpi(dpi)
        fig.subplots_adjust(left=0.14 if fig.axes else 0.04, right=0.96, top=0.86, bottom=0.16)
        try:
            fig.tight_layout(pad=1.2)
        except Exception:
            pass
        fig.canvas.draw()

        meta = getattr(fig, "_sv_meta", None)
        if meta:
            self._hitboxes = self._extract_hitboxes(fig, dpi)
            fk = meta.get("filter_key")
            k = meta.get("kind")
            if k in ("bar_v", "bar_h"):
                hint = ("Passe o mouse · Clique em uma barra para abrir detalhes"
                        if fk == "ref" else "Passe o mouse · Clique em uma barra para filtrar")
            elif k == "scatter":
                hint = "Passe o mouse · Clique em uma bolha para ver o artigo"
            elif k == "heatmap":
                hint = "Passe o mouse · Clique em uma célula para filtrar Autor + Ano"
            elif k == "world_map":
                hint = "Passe o mouse sobre um país para ver citações, trabalho mais citado e autor · Clique para abrir detalhes"
            else:
                hint = "Use 'Tela cheia' para ampliar este gráfico"
        else:
            hint = "Use 'Tela cheia' para ampliar este gráfico"
        self._hint_lbl.config(text=hint)

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, facecolor=fig.get_facecolor())
        plt.close(fig)

        self._photo_ref = tk.PhotoImage(data=buf.getvalue())
        lbl = tk.Label(self._body, image=self._photo_ref, bg=cor("card"), bd=0, highlightthickness=0)
        lbl.pack(anchor="center")
        self._img_label = lbl

        if self._hitboxes:
            lbl.bind("<Motion>", self._on_motion)
            lbl.bind("<Leave>", lambda _e: self._hide_tooltip())
            lbl.bind("<Button-1>", self._on_click)

    def has_data(self) -> bool:
        return self._render_ok

    # ------------------------------------------------------------ IA no card
    def set_ai_loading(self, loading: bool):
        self._ai_loading = bool(loading)
        if loading:
            self._ai_error = ""
        self._refresh_ai_panel()

    def set_ai_analysis(self, entry: dict | None):
        self._ai_loading = False
        self._ai_error = ""
        self._ai_entry = dict(entry) if entry else None
        self._ai_expanded = False
        self._refresh_ai_panel()

    def set_ai_error(self, message: str):
        self._ai_loading = False
        self._ai_error = str(message or "")
        self._refresh_ai_panel()

    def _trigger_ai(self):
        if self.on_request_ai:
            self.on_request_ai(self)

    def _copy_ai_text(self):
        text = (self._ai_entry or {}).get("text", "").strip()
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._ai_btn_copy.config(text="Copiado!")
        if self.on_status:
            self.on_status(f"Análise de '{self.title_text}' copiada para a área de transferência.")
        if self._copy_reset_job is not None:
            try:
                self.after_cancel(self._copy_reset_job)
            except tk.TclError:
                pass
        self._copy_reset_job = self.after(1400, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self._copy_reset_job = None
        try:
            self._ai_btn_copy.config(text="Copiar texto")
        except tk.TclError:
            pass

    def _toggle_ai_expand(self, _event=None):
        self._ai_expanded = not self._ai_expanded
        self._refresh_ai_panel()

    def _on_ai_box_resize(self, event):
        if event.width > 120 and abs(event.width - self._ai_last_width) >= 18:
            self._ai_last_width = event.width
            if self._ai_entry and self._ai_entry.get("text"):
                self._refresh_ai_panel()

    def _refresh_ai_panel(self):
        if self._ai_loading:
            self._ai_badge_lbl.config(text="Gerando análise contextual…")
            self._ai_btn_run.config(state="disabled", text="Analisando…")
            self._ai_btn_copy.config(state="disabled")
            self._ai_text_lbl.config(
                text="Aguarde: enviando os dados exatos deste gráfico para a IA configurada…",
                fg=cor("texto_suave"),
            )
            self._ai_more_btn.pack_forget()
            return

        self._ai_btn_run.config(state="normal")
        if self._ai_error:
            self._ai_badge_lbl.config(text="Erro")
            self._ai_btn_run.config(text="Tentar novamente")
            self._ai_btn_copy.config(state="disabled")
            self._ai_text_lbl.config(
                text=f"Não foi possível gerar a análise: {self._ai_error}",
                fg="#DC2626" if not dark_mode_ativo() else "#FCA5A5",
            )
            self._ai_more_btn.pack_forget()
            return

        if not self._ai_entry or not self._ai_entry.get("text"):
            self._ai_badge_lbl.config(text="")
            self._ai_btn_run.config(text="Analisar com IA")
            self._ai_btn_copy.config(state="disabled")
            self._ai_text_lbl.config(
                text="Clique em 'Analisar com IA' para gerar uma interpretação contextual deste gráfico.",
                fg=cor("texto_suave"),
            )
            self._ai_more_btn.pack_forget()
            return

        prov = self._ai_entry.get("provider_label") or self._ai_entry.get("provider") or "IA"
        mod = self._ai_entry.get("model") or ""
        badge = f"· {prov}" + (f" ({mod})" if mod else "")
        self._ai_badge_lbl.config(text=badge)
        self._ai_btn_run.config(text="Regerar")
        self._ai_btn_copy.config(state="normal")

        full_text = self._ai_entry["text"].strip()
        avail_w = max(self._ai_last_width - 28, 300)
        lines = _wrap_text_lines(full_text, self._ai_font, avail_w)

        if len(lines) > 3 and not self._ai_expanded:
            preview = lines[:3]
            if preview[-1].endswith("."):
                preview[-1] = preview[-1] + " …"
            else:
                preview[-1] = preview[-1].rstrip(",;:") + "…"
            self._ai_text_lbl.config(text="\n".join(preview), fg=cor("texto"))
            self._ai_more_btn.config(text="Leia mais")
            self._ai_more_btn.pack(anchor="w", padx=10, pady=(0, 7))
        elif len(lines) > 3 and self._ai_expanded:
            self._ai_text_lbl.config(text="\n".join(lines), fg=cor("texto"))
            self._ai_more_btn.config(text="Mostrar menos")
            self._ai_more_btn.pack(anchor="w", padx=10, pady=(0, 7))
        else:
            self._ai_text_lbl.config(text="\n".join(lines), fg=cor("texto"))
            self._ai_more_btn.pack_forget()

    # ------------------------------------------------------------ hit-testing
    def _hit_test(self, x: float, y: float):
        for kind, coords, payload, tip in reversed(self._hitboxes):
            if kind == "rect":
                x1, y1, x2, y2 = coords
                if x1 <= x <= x2 and y1 <= y <= y2:
                    return payload, tip
            elif kind == "circle":
                cx, cy, r = coords
                if (x - cx) ** 2 + (y - cy) ** 2 <= r ** 2:
                    return payload, tip
            elif kind == "poly":
                bbox, ring_px = coords
                x1, y1, x2, y2 = bbox
                if x1 <= x <= x2 and y1 <= y <= y2 and point_in_ring(x, y, ring_px):
                    return payload, tip
        return None, None

    def _on_motion(self, event):
        payload, tip = self._hit_test(event.x, event.y)
        self._img_label.config(cursor="hand2" if payload else "")
        if not tip:
            self._hide_tooltip()
            return
        self._show_tooltip(event.x_root + 14, event.y_root + 14, tip)

    def _on_click(self, event):
        payload, _tip = self._hit_test(event.x, event.y)
        if not payload:
            return
        self._hide_tooltip()
        ptype, data = payload
        if ptype == "ref" and self.on_select_ref:
            self.on_select_ref(data)
        elif ptype == "filter" and self.on_cross_filter:
            self.on_cross_filter(data)

    def _show_tooltip(self, rx: int, ry: int, text: str):
        if self._tooltip_win is None:
            tip = tk.Toplevel(self)
            tip.wm_overrideredirect(True)
            tip.attributes("-topmost", True)
            lbl = tk.Label(
                tip, text=text, justify="left",
                bg="#0F172A" if dark_mode_ativo() else "#1E293B",
                fg="#F8FAFC", font=(self.font_ui, 8, "bold"),
                padx=9, pady=6, relief="solid", bd=1,
            )
            lbl.pack()
            self._tooltip_win = (tip, lbl)
        else:
            tip, lbl = self._tooltip_win
            lbl.config(text=text)
        tip.wm_geometry(f"+{rx}+{ry}")

    def _hide_tooltip(self):
        if self._tooltip_win is not None:
            tip, _lbl = self._tooltip_win
            try:
                tip.destroy()
            except tk.TclError:
                pass
            self._tooltip_win = None

    def _open_fullscreen(self):
        win = tk.Toplevel(self)
        win.title(f"{self.title_text} · Scholar Viz")
        win.geometry("1080x700")
        win.configure(bg=cor("card"))

        fig = self._build_figure()
        if fig is None:
            win.destroy()
            return
        try:
            fig.tight_layout(pad=1.5)
        except Exception:
            pass

        if _HAS_TKAGG:
            canvas = FigureCanvasTkAgg(fig, master=win)
            canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=(8, 0))
            toolbar = NavigationToolbar2Tk(canvas, win)
            toolbar.update()
            toolbar.pack(fill="x", padx=8, pady=(0, 6))
            canvas.draw_idle()

            def _on_close():
                plt.close(fig)
                win.destroy()
            win.protocol("WM_DELETE_WINDOW", _on_close)
        else:
            bar = ttk.Frame(win)
            bar.pack(fill="x", side="bottom", padx=12, pady=8)
            ttk.Button(bar, text="Baixar PNG (alta resolução)", command=self._save_png).pack(side="right")
            ttk.Button(bar, text="Fechar", command=win.destroy).pack(side="right", padx=(0, 6))
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=135, bbox_inches="tight", facecolor=fig.get_facecolor())
            plt.close(fig)
            photo = tk.PhotoImage(data=buf.getvalue())
            lbl = tk.Label(win, image=photo, bg=cor("card"))
            lbl.image = photo
            lbl.pack(fill="both", expand=True, padx=8, pady=8)

    def _export_txt(self):
        freqs = get_word_frequencies(self.refs, incluir_resumo=self.incluir_resumo)
        if not freqs:
            return
        path = filedialog.asksaveasfilename(
            title="Exportar palavras e frequências (.txt)",
            defaultextension=".txt",
            initialfile=f"{self.slug}.txt",
            filetypes=[("Arquivo de texto", "*.txt")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            for palavra, qtd in freqs:
                f.write(f"{palavra}, {qtd}\n")
        if self.on_status:
            self.on_status(f"{len(freqs)} palavra(s) exportada(s) em: {path}")

    def _save_png(self):
        fig = self._build_figure()
        if fig is None:
            return
        path = filedialog.asksaveasfilename(
            title="Baixar gráfico", defaultextension=".png",
            initialfile=f"{self.slug}.png", filetypes=[("Imagem PNG", "*.png")]
        )
        if not path:
            plt.close(fig)
            return
        fig.savefig(path, format="png", dpi=150, bbox_inches="tight",
                    facecolor=fig.get_facecolor())
        plt.close(fig)
        if self.on_status:
            self.on_status(f"Gráfico salvo em: {path}")

    def destroy(self):
        self._hide_tooltip()
        if self._copy_reset_job is not None:
            try:
                self.after_cancel(self._copy_reset_job)
            except tk.TclError:
                pass
        super().destroy()
