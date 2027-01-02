"""Cartões de gráfico interativos embutidos no Tkinter (zero dependência de ImageTk).

Usa Matplotlib Agg -> PNG em memória -> tk.PhotoImage(data=...) com mapa exato
de áreas clicáveis (hit-testing em coordenadas de pixels) para garantir:
- Hover tooltip com valor exato, % do total e contexto em QUALQUER sistema
  (mesmo sem o pacote python3-pil.imagetk instalado)
- Cross-filtering por clique (ano, autor, periódico, palavra-chave, artigo ou
  célula autor × ano)
- Controles no cabeçalho: Top N, escala Linear/Log, Tela cheia (com zoom) e
  Baixar PNG (150 DPI)
"""
import io
import math
import tkinter as tk
from tkinter import filedialog, ttk

import matplotlib.pyplot as plt

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    _HAS_TKAGG = True
except Exception:
    _HAS_TKAGG = False

from .visualize import cor, dark_mode_ativo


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
        allow_log: bool = False,
        default_top_n: int = 10,
        incluir_resumo: bool = False,
        font_title: str = "Plus Jakarta Sans",
        font_ui: str = "DM Sans",
        on_status=None,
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
        self.allow_log = allow_log
        self.incluir_resumo = incluir_resumo
        self.font_title = font_title
        self.font_ui = font_ui
        self.on_status = on_status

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

        self._build_chrome()
        self.render()

    def _build_chrome(self):
        self.cab = tk.Frame(self, bg=cor("card"))
        self.cab.pack(fill="x", padx=14, pady=(10, 4))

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
            cb = ttk.Combobox(
                controls, textvariable=self.top_n_var, width=4,
                values=("5", "10", "15", "20"), state="readonly"
            )
            cb.pack(side="left", padx=(0, 8))
            cb.bind("<<ComboboxSelected>>", lambda _e: self.render())

        if self.allow_log:
            ttk.Checkbutton(
                controls, text="Escala log", variable=self.log_var,
                command=self.render
            ).pack(side="left", padx=(0, 8))

        ttk.Button(controls, text="Tela cheia", command=self._open_fullscreen).pack(side="left", padx=(0, 5))
        ttk.Button(controls, text="Baixar PNG", command=self._save_png).pack(side="left")

        self._body = tk.Frame(self, bg=cor("card"))
        self._body.pack(fill="both", expand=True, padx=10, pady=(2, 4))

        self._hint_lbl = tk.Label(
            self, text="", bg=cor("card"), fg=cor("texto_suave"),
            font=(self.font_ui, 8)
        )
        self._hint_lbl.pack(anchor="w", padx=14, pady=(0, 8))

    def _build_figure(self, force_top_n=None, force_log=None):
        kwargs = {"incluir_resumo": self.incluir_resumo}
        if self.allow_top_n:
            try:
                kwargs["n"] = int(force_top_n if force_top_n is not None else self.top_n_var.get())
            except ValueError:
                kwargs["n"] = 10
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
            # Fallback sem ImageTk: exibe versão ampliada com botão Salvar PNG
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
        super().destroy()
