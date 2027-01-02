"""Rede interativa avançada desenhada em Tkinter Canvas.

Recursos:
- Três modos: Coautoria, Palavras-chave e Instituições
- Detecção automática de comunidades (greedy modularity via networkx)
- Hierarquia visual Scholar Viz: maior impacto em âmbar, comunidades em
  cobalto/ciano/índigo/teal e anel externo nos clusters expandidos
- Zoom (roda do mouse e botões +/-/Reset), pan (arrastar o fundo) e arraste
  livre de nós
- Busca com destaque e centralização automática
- Slider de peso mínimo das arestas
- Slider temporal + Play/Pause para acompanhar a evolução ano a ano
- Hover com destaque de vizinhos diretos e tooltip informativo
- Clique simples expande/recolhe vizinhança; duplo clique aplica cross-filter
"""
import re
import sys
import tkinter as tk
from collections import Counter
from tkinter import ttk

import networkx as nx

from .visualize import STOPWORDS, cor, dark_mode_ativo

FONTE = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


class NetworkCanvas(ttk.Frame):
    MAX_INICIAIS = 14

    def __init__(self, parent, on_cross_filter=None):
        super().__init__(parent)
        self.on_cross_filter = on_cross_filter

        # --- Barra de controles superior ---
        self.toolbar = tk.Frame(self, bg=cor("card"), highlightbackground=cor("grade"),
                                highlightthickness=1)
        self.toolbar.pack(fill="x", side="top")

        self.modo_var = tk.StringVar(value="Coautoria")
        self.busca_var = tk.StringVar()
        self.min_peso_var = tk.IntVar(value=1)
        self.ano_limite_var = tk.IntVar(value=0)
        self._playing = False
        self._play_job = None
        self._anos_ordenados = []

        self._lbl_modo = tk.Label(self.toolbar, text="Modo:", bg=cor("card"),
                                  fg=cor("texto_suave"), font=(FONTE, 8, "bold"))
        self._lbl_modo.pack(side="left", padx=(10, 4), pady=6)
        self.cb_modo = ttk.Combobox(
            self.toolbar, textvariable=self.modo_var, width=15, state="readonly",
            values=("Coautoria", "Palavras-chave", "Instituições"),
        )
        self.cb_modo.pack(side="left", padx=(0, 10), pady=6)
        self.cb_modo.bind("<<ComboboxSelected>>", lambda _e: self._trocar_modo())

        self._lbl_busca = tk.Label(self.toolbar, text="Buscar:", bg=cor("card"),
                                   fg=cor("texto_suave"), font=(FONTE, 8, "bold"))
        self._lbl_busca.pack(side="left", padx=(0, 4))
        self.entry_busca = ttk.Entry(self.toolbar, textvariable=self.busca_var, width=16)
        self.entry_busca.pack(side="left", padx=(0, 4))
        self.entry_busca.bind("<Return>", lambda _e: self._centralizar_busca())
        self.busca_var.trace_add("write", lambda *_: self._atualizar_destaque_busca())
        self.btn_ir = ttk.Button(self.toolbar, text="Ir", width=4,
                                 command=self._centralizar_busca)
        self.btn_ir.pack(side="left", padx=(0, 10))

        self._lbl_peso = tk.Label(self.toolbar, text="Vínculo mín.:", bg=cor("card"),
                                  fg=cor("texto_suave"), font=(FONTE, 8, "bold"))
        self._lbl_peso.pack(side="left", padx=(0, 4))
        self.spin_peso = ttk.Spinbox(
            self.toolbar, from_=1, to=10, width=3, textvariable=self.min_peso_var,
            command=lambda: self.desenhar(relayout=True)
        )
        self.spin_peso.pack(side="left", padx=(0, 10))
        self.spin_peso.bind("<Return>", lambda _e: self.desenhar(relayout=True))

        # Zoom controls
        z_frame = tk.Frame(self.toolbar, bg=cor("card"))
        z_frame.pack(side="right", padx=8, pady=4)
        self._z_frame = z_frame
        ttk.Button(z_frame, text="−", width=3, command=lambda: self._zoom_by(0.84)).pack(side="left", padx=1)
        ttk.Button(z_frame, text="+", width=3, command=lambda: self._zoom_by(1.18)).pack(side="left", padx=1)
        ttk.Button(z_frame, text="Reset", width=6, command=self.resetar_view).pack(side="left", padx=(4, 0))

        # --- Canvas principal ---
        self.canvas = tk.Canvas(self, bg=cor("painel"), highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        # --- Rodapé com legenda + timeline temporal + recolher ---
        self.footer = tk.Frame(self, bg=cor("card"), highlightbackground=cor("grade"),
                               highlightthickness=1)
        self.footer.pack(fill="x", side="bottom")

        self.legenda_frame = tk.Frame(self.footer, bg=cor("card"))
        self.legenda_frame.pack(side="left", padx=10, pady=6)

        self._legend_items = []
        for cor_chave, texto in [
            ("amber", "Maior impacto"),
            ("primaria", "Comunidades"),
            ("anel_foco", "Expandido"),
        ]:
            dot = tk.Canvas(self.legenda_frame, width=12, height=12,
                            bg=cor("card"), highlightthickness=0)
            dot.pack(side="left", padx=(0, 3))
            lbl = tk.Label(self.legenda_frame, text=texto, bg=cor("card"),
                           fg=cor("texto_suave"), font=(FONTE, 8))
            lbl.pack(side="left", padx=(0, 10))
            self._legend_items.append((dot, lbl, cor_chave))

        self.dica_lbl = tk.Label(
            self.legenda_frame,
            text="Arraste nó ou fundo · scroll=zoom · clique=expandir · duplo clique=filtrar",
            bg=cor("card"), fg=cor("texto_suave"), font=(FONTE, 8),
        )
        self.dica_lbl.pack(side="left")

        right_foot = tk.Frame(self.footer, bg=cor("card"))
        right_foot.pack(side="right", padx=8, pady=4)
        self._right_foot = right_foot

        self.btn_play = ttk.Button(right_foot, text="▶ Evolução", width=11,
                                   command=self.toggle_play)
        self.btn_play.pack(side="left", padx=(0, 4))

        self.lbl_ano_atual = tk.Label(right_foot, text="Todos", bg=cor("card"),
                                      fg=cor("primaria"), font=(FONTE, 8, "bold"), width=6)
        self.lbl_ano_atual.pack(side="left", padx=(0, 4))

        self.scale_ano = ttk.Scale(
            right_foot, from_=0, to=1, orient="horizontal", length=110,
            command=self._on_scale_ano
        )
        self.scale_ano.pack(side="left", padx=(0, 8))

        self.btn_recolher = ttk.Button(
            right_foot, text="Recolher", command=self.recolher_todos, state="disabled"
        )
        self.btn_recolher.pack(side="left")

        # Estado
        self._refs = []
        self._foco = set()
        self._base_pos = {}       # nome -> (bx, by) normalizado 0..1
        self._nos = {}            # nome -> (sx, sy, raio) coordenadas de tela
        self._arestas = []        # (u, v, weight, line_id)
        self._node_meta = {}
        self._afiliacoes = {}
        self._destaque_autor = None
        self._tooltip_ids = []
        self._hover = None
        self._grafo_sub = None
        self._comunidades = {}    # nome -> id da comunidade

        # Transformação de câmera (zoom + pan)
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0

        # Arraste de nó / pan
        self._drag_node = None
        self._drag_moved = False
        self._pan_start = None
        self._press_pos = None

        self._atualizar_legenda_cores()

        self.canvas.bind("<Configure>", lambda e: self.desenhar(relayout=False))
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._zoom_by(1.12, e.x, e.y))
        self.canvas.bind("<Button-5>", lambda e: self._zoom_by(0.89, e.x, e.y))

    def _atualizar_legenda_cores(self):
        bg = cor("card")
        fg = cor("texto_suave")
        self.toolbar.configure(bg=bg, highlightbackground=cor("grade"))
        self._z_frame.configure(bg=bg)
        self._lbl_modo.configure(bg=bg, fg=fg)
        self._lbl_busca.configure(bg=bg, fg=fg)
        self._lbl_peso.configure(bg=bg, fg=fg)
        self.footer.configure(bg=bg, highlightbackground=cor("grade"))
        self.legenda_frame.configure(bg=bg)
        self._right_foot.configure(bg=bg)
        self.dica_lbl.configure(bg=bg, fg=fg)
        self.lbl_ano_atual.configure(bg=bg, fg=cor("primaria"))
        for dot, lbl, chave in self._legend_items:
            dot.configure(bg=bg)
            dot.delete("all")
            if chave == "anel_foco":
                dot.create_oval(2, 2, 10, 10, fill="", outline=cor(chave), width=2)
            else:
                dot.create_oval(2, 2, 10, 10, fill=cor(chave), outline="")
            lbl.configure(bg=bg, fg=fg)

    def aplicar_tema(self):
        self.canvas.configure(bg=cor("painel"))
        self._atualizar_legenda_cores()
        self.desenhar(relayout=False)

    def _trocar_modo(self):
        self._stop_play()
        self._foco = set()
        self._base_pos = {}
        self.resetar_view()

    def resetar_view(self):
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self.desenhar(relayout=True)

    def recolher_todos(self):
        self._foco = set()
        self._base_pos = {}
        self.btn_recolher.config(state="disabled")
        self.desenhar(relayout=True)

    def set_refs(self, refs: list):
        self._stop_play()
        self._refs = list(refs)
        self._foco = set()
        self._base_pos = {}
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0

        self._anos_ordenados = sorted({r.year for r in self._refs if r.year})
        if self._anos_ordenados:
            self.scale_ano.configure(from_=0, to=len(self._anos_ordenados) - 1)
            self.scale_ano.set(len(self._anos_ordenados) - 1)
            self.ano_limite_var.set(self._anos_ordenados[-1])
            self.lbl_ano_atual.config(text=str(self._anos_ordenados[-1]))
            self.btn_play.config(state="normal" if len(self._anos_ordenados) > 1 else "disabled")
        else:
            self.scale_ano.configure(from_=0, to=1)
            self.scale_ano.set(1)
            self.ano_limite_var.set(0)
            self.lbl_ano_atual.config(text="Todos")
            self.btn_play.config(state="disabled")

        self.btn_recolher.config(state="disabled")
        self.desenhar(relayout=True)

    # ------------------------------------------------------- timeline play
    def _on_scale_ano(self, val):
        if not self._anos_ordenados:
            return
        idx = max(0, min(len(self._anos_ordenados) - 1, int(round(float(val)))))
        ano = self._anos_ordenados[idx]
        if ano != self.ano_limite_var.get():
            self.ano_limite_var.set(ano)
            self.lbl_ano_atual.config(text=str(ano))
            self.desenhar(relayout=False)

    def toggle_play(self):
        if self._playing:
            self._stop_play()
            return
        if len(self._anos_ordenados) < 2:
            return
        self._playing = True
        self.btn_play.config(text="⏸ Pausar")
        # Começa do início se já estiver no último ano
        if self.ano_limite_var.get() >= self._anos_ordenados[-1]:
            self.ano_limite_var.set(self._anos_ordenados[0])
            self.scale_ano.set(0)
            self.lbl_ano_atual.config(text=str(self._anos_ordenados[0]))
            self.desenhar(relayout=False)
        self._schedule_play_step()

    def _schedule_play_step(self):
        if not self._playing:
            return
        self._play_job = self.after(950, self._play_step)

    def _play_step(self):
        if not self._playing or not self._anos_ordenados:
            return
        cur = self.ano_limite_var.get()
        try:
            idx = self._anos_ordenados.index(cur)
        except ValueError:
            idx = 0
        if idx >= len(self._anos_ordenados) - 1:
            self._stop_play()
            return
        nxt = idx + 1
        self.ano_limite_var.set(self._anos_ordenados[nxt])
        self.scale_ano.set(nxt)
        self.lbl_ano_atual.config(text=str(self._anos_ordenados[nxt]))
        self.desenhar(relayout=False)
        self._schedule_play_step()

    def _stop_play(self):
        self._playing = False
        if self._play_job is not None:
            try:
                self.after_cancel(self._play_job)
            except tk.TclError:
                pass
            self._play_job = None
        try:
            self.btn_play.config(text="▶ Evolução")
        except tk.TclError:
            pass

    # ------------------------------------------------------------ dados
    def _refs_filtradas_tempo(self):
        lim = self.ano_limite_var.get()
        if lim and self._anos_ordenados and lim < self._anos_ordenados[-1]:
            return [r for r in self._refs if r.year is None or r.year <= lim]
        return self._refs

    def _itens_da_ref(self, r, modo: str) -> list:
        if modo == "Coautoria":
            return list(dict.fromkeys(a.strip() for a in r.authors if a.strip()))
        if modo == "Palavras-chave":
            if r.keywords:
                return list(dict.fromkeys(k.strip().lower() for k in r.keywords if k.strip()))
            return list(dict.fromkeys(
                w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower())
                if w not in STOPWORDS
            ))[:6]
        # Instituições: separa por ';' ou '/' se houver múltiplas
        if r.institution:
            return list(dict.fromkeys(
                p.strip() for p in re.split(r"[;/]", r.institution) if p.strip()
            ))
        return []

    def _construir_dados(self):
        modo = self.modo_var.get()
        refs = self._refs_filtradas_tempo()
        contagens = Counter()
        citacoes = Counter()
        afiliacoes = {}
        grafo = nx.Graph()

        for r in refs:
            itens = self._itens_da_ref(r, modo)
            for it in itens:
                contagens[it] += 1
                if r.citations:
                    citacoes[it] += r.citations
                if modo == "Coautoria" and r.institution:
                    afiliacoes.setdefault(it, set()).add(r.institution)
            for i in range(len(itens)):
                for j in range(i + 1, len(itens)):
                    a, b = itens[i], itens[j]
                    if grafo.has_edge(a, b):
                        grafo[a][b]["weight"] += 1
                    else:
                        grafo.add_edge(a, b, weight=1)

        min_w = max(1, int(self.min_peso_var.get() or 1))
        if min_w > 1:
            to_drop = [(u, v) for u, v, d in grafo.edges(data=True) if d["weight"] < min_w]
            grafo.remove_edges_from(to_drop)
            isolados = [n for n in grafo.nodes if grafo.degree(n) == 0]
            grafo.remove_nodes_from(isolados)
        return grafo, contagens, citacoes, afiliacoes

    def _detectar_comunidades(self, sub: nx.Graph) -> dict:
        if sub.number_of_nodes() < 3 or sub.number_of_edges() == 0:
            return {n: 0 for n in sub.nodes}
        try:
            comms = list(nx.algorithms.community.greedy_modularity_communities(sub))
            mapa = {}
            for cid, grupo in enumerate(comms):
                for n in grupo:
                    mapa[n] = cid
            return mapa
        except Exception:
            return {n: 0 for n in sub.nodes}

    def _to_screen(self, bx: float, by: float, w: int, h: int) -> tuple[float, float]:
        mx, my = 80, 62
        sx = mx + bx * (w - 2 * mx)
        sy = my + by * (h - 2 * my)
        cx, cy = w / 2.0, h / 2.0
        sx = cx + (sx - cx) * self._zoom + self._pan_x
        sy = cy + (sy - cy) * self._zoom + self._pan_y
        return sx, sy

    def _from_screen_delta(self, dx: float, dy: float, w: int, h: int) -> tuple[float, float]:
        span_x = max((w - 160) * self._zoom, 1.0)
        span_y = max((h - 124) * self._zoom, 1.0)
        return dx / span_x, dy / span_y

    # ------------------------------------------------------------ desenho
    def desenhar(self, relayout: bool = True):
        self.canvas.delete("all")
        self._nos = {}
        self._arestas = []
        self._node_meta = {}
        self._tooltip_ids = []
        self._hover = None
        self._grafo_sub = None
        self._destaque_autor = None

        self.btn_recolher.config(state="normal" if self._foco else "disabled")
        if not self._refs:
            return

        grafo, contagens, citacoes, afiliacoes = self._construir_dados()
        self._afiliacoes = afiliacoes
        modo = self.modo_var.get()
        if grafo.number_of_edges() == 0:
            self._mensagem(
                f"Sem vínculos suficientes no modo '{modo}' "
                f"(tente reduzir 'Vínculo mín.' ou ampliar o filtro)."
            )
            return

        visiveis = {a for a, _ in contagens.most_common(self.MAX_INICIAIS) if a in grafo}
        for fok in list(self._foco):
            if fok in grafo:
                visiveis.add(fok)
                visiveis.update(grafo.neighbors(fok))
        sub = grafo.subgraph(visiveis)
        if sub.number_of_nodes() < 2:
            self._mensagem(f"Adicione mais dados para visualizar a rede de {modo.lower()}.")
            return
        self._grafo_sub = sub
        self._comunidades = self._detectar_comunidades(sub)

        if relayout or not all(n in self._base_pos for n in sub.nodes):
            raw_pos = nx.spring_layout(sub, seed=42, k=0.95, iterations=180)
            xs = [p[0] for p in raw_pos.values()]
            ys = [p[1] for p in raw_pos.values()]
            minx, maxx = min(xs), max(xs)
            miny, maxy = min(ys), max(ys)
            dx = (maxx - minx) or 1.0
            dy = (maxy - miny) or 1.0
            for nome, (px, py) in raw_pos.items():
                if relayout or nome not in self._base_pos:
                    self._base_pos[nome] = ((px - minx) / dx, (py - miny) / dy)

        w = max(self.canvas.winfo_width(), 440)
        h = max(self.canvas.winfo_height(), 320)

        max_cit = max((citacoes[n] for n in sub.nodes), default=0)
        metrica = citacoes if max_cit else contagens
        destaque = max(sub.nodes, key=lambda n: metrica[n])
        self._destaque_autor = destaque

        serie_base = [cor("primaria"), cor("destaque"), cor("secundaria"), cor("teal")]
        busca = self.busca_var.get().strip().lower()

        for nome in sub.nodes:
            bx, by = self._base_pos[nome]
            sx, sy = self._to_screen(bx, by, w, h)
            if max_cit:
                raio = (16 + 22 * (citacoes[nome] / max_cit)) * min(max(self._zoom, 0.72), 1.45)
            else:
                raio = (16 + 5 * contagens[nome]) * min(max(self._zoom, 0.72), 1.45)
            self._nos[nome] = (sx, sy, min(raio, 54))

        for u, v, dados in sub.edges(data=True):
            x1, y1, _ = self._nos[u]
            x2, y2, _ = self._nos[v]
            line_id = self.canvas.create_line(
                x1, y1, x2, y2,
                fill=cor("arestas"),
                width=1.4 + min(dados["weight"], 5) * 0.85,
            )
            self._arestas.append((u, v, dados["weight"], line_id))

        for nome, (x, y, raio) in self._nos.items():
            eh_destaque = nome == destaque
            eh_foco = nome in self._foco
            eh_match = bool(busca and busca in nome.lower())
            cid = self._comunidades.get(nome, 0)
            fill = cor("amber") if eh_destaque else serie_base[cid % len(serie_base)]

            halo_id = None
            if eh_match or eh_foco or eh_destaque:
                anel_r = raio + (8 if eh_match else 6)
                anel_cor = "#EF4444" if eh_match else (cor("anel_foco") if eh_foco else cor("anel_amber"))
                halo_id = self.canvas.create_oval(
                    x - anel_r, y - anel_r, x + anel_r, y + anel_r,
                    fill="", outline=anel_cor, width=3.0 if eh_match else (2.4 if eh_foco else 1.8),
                )

            oval_id = self.canvas.create_oval(
                x - raio, y - raio, x + raio, y + raio,
                fill=fill, outline=cor("borda_no"), width=2.2,
            )

            label_full = nome.split()[-1] if modo == "Coautoria" else nome
            cabe_dentro = raio >= 25 and len(label_full) * 6.4 <= (raio * 1.85)
            label_bg_id = None
            if cabe_dentro:
                txt_cor = "#0F172A" if (eh_destaque and dark_mode_ativo()) else "#FFFFFF"
                text_id = self.canvas.create_text(
                    x, y, text=label_full, fill=txt_cor, font=(FONTE, 9, "bold")
                )
            else:
                curto = label_full if len(label_full) <= 15 else label_full[:14] + "…"
                ty = y + raio + 11
                text_id = self.canvas.create_text(
                    x, ty, text=curto, fill=cor("texto"), font=(FONTE, 8, "bold")
                )
                bbox = self.canvas.bbox(text_id)
                if bbox:
                    label_bg_id = self.canvas.create_rectangle(
                        bbox[0] - 4, bbox[1] - 1, bbox[2] + 4, bbox[3] + 1,
                        fill=cor("painel"), outline="",
                    )
                    self.canvas.tag_lower(label_bg_id, text_id)

            self._node_meta[nome] = {
                "pubs": contagens[nome],
                "cit": citacoes[nome],
                "comm": cid + 1,
                "fill": fill,
                "eh_destaque": eh_destaque,
                "oval_id": oval_id,
                "halo_id": halo_id,
                "text_id": text_id,
                "label_bg_id": label_bg_id,
            }

    def _atualizar_destaque_busca(self):
        if self._grafo_sub:
            self.desenhar(relayout=False)

    def _centralizar_busca(self):
        termo = self.busca_var.get().strip().lower()
        if not termo or not self._nos:
            return
        alvo = next((n for n in self._nos if termo in n.lower()), None)
        if not alvo:
            return
        w = max(self.canvas.winfo_width(), 440)
        h = max(self.canvas.winfo_height(), 320)
        sx, sy, _ = self._nos[alvo]
        self._pan_x += (w / 2.0 - sx)
        self._pan_y += (h / 2.0 - sy)
        self.desenhar(relayout=False)
        self._hover = alvo
        self._aplicar_destaque_hover(alvo)
        self._mostrar_tooltip(alvo)

    def _mensagem(self, texto):
        self.canvas.create_text(
            24, 24, anchor="nw", text=texto,
            fill=cor("texto_suave"), font=(FONTE, 11),
        )

    # ---------------------------------------------------------- interação
    def _no_sobre(self, x, y):
        for nome, (nx_, ny_, raio) in self._nos.items():
            if (x - nx_) ** 2 + (y - ny_) ** 2 <= (raio + 5) ** 2:
                return nome
        return None

    def _zoom_by(self, factor: float, cx=None, cy=None):
        new_zoom = min(max(self._zoom * factor, 0.5), 3.2)
        if abs(new_zoom - self._zoom) < 1e-4:
            return
        self._zoom = new_zoom
        self.desenhar(relayout=False)

    def _on_wheel(self, event):
        factor = 1.12 if event.delta > 0 else 0.89
        self._zoom_by(factor, event.x, event.y)

    def _aplicar_destaque_hover(self, alvo):
        if not self._grafo_sub:
            return
        if alvo is None:
            for _u, _v, weight, line_id in self._arestas:
                self.canvas.itemconfig(line_id, fill=cor("arestas"),
                                       width=1.4 + min(weight, 5) * 0.85)
            for meta in self._node_meta.values():
                self.canvas.itemconfig(meta["oval_id"], fill=meta["fill"],
                                       outline=cor("borda_no"), width=2.2)
            return

        vizinhos = set(self._grafo_sub.neighbors(alvo)) | {alvo}
        for u, v, weight, line_id in self._arestas:
            if alvo in (u, v):
                self.canvas.itemconfig(line_id, fill=cor("destaque"),
                                       width=2.4 + min(weight, 5) * 1.0)
            else:
                self.canvas.itemconfig(line_id, fill=cor("grade"), width=1.0)
        for nome, meta in self._node_meta.items():
            if nome == alvo:
                self.canvas.itemconfig(meta["oval_id"], fill=meta["fill"],
                                       outline=cor("texto"), width=2.8)
            elif nome in vizinhos:
                self.canvas.itemconfig(meta["oval_id"], fill=meta["fill"],
                                       outline=cor("borda_no"), width=2.2)
            else:
                self.canvas.itemconfig(meta["oval_id"], fill=cor("grade"),
                                       outline=cor("borda_no"), width=1.4)

    def _on_motion(self, event):
        if self._drag_node or self._pan_start:
            return
        nome = self._no_sobre(event.x, event.y)
        self.canvas.config(cursor="hand2" if nome else "fleur")
        if nome == self._hover:
            return
        self._hover = nome
        self._apagar_tooltip()
        self._aplicar_destaque_hover(nome)
        if nome:
            self._mostrar_tooltip(nome)

    def _on_leave(self, _event):
        if self._drag_node or self._pan_start:
            return
        self._hover = None
        self.canvas.config(cursor="")
        self._apagar_tooltip()
        self._aplicar_destaque_hover(None)

    def _on_press(self, event):
        self._press_pos = (event.x, event.y)
        self._drag_moved = False
        nome = self._no_sobre(event.x, event.y)
        if nome:
            self._drag_node = nome
            self._pan_start = None
        else:
            self._drag_node = None
            self._pan_start = (event.x, event.y, self._pan_x, self._pan_y)

    def _on_drag(self, event):
        if not self._press_pos:
            return
        if abs(event.x - self._press_pos[0]) + abs(event.y - self._press_pos[1]) > 4:
            self._drag_moved = True
        w = max(self.canvas.winfo_width(), 440)
        h = max(self.canvas.winfo_height(), 320)
        if self._drag_node and self._drag_moved:
            dx = event.x - self._press_pos[0]
            dy = event.y - self._press_pos[1]
            dbx, dby = self._from_screen_delta(dx, dy, w, h)
            bx, by = self._base_pos[self._drag_node]
            self._base_pos[self._drag_node] = (bx + dbx, by + dby)
            self._press_pos = (event.x, event.y)
            self.desenhar(relayout=False)
        elif self._pan_start and self._drag_moved:
            sx, sy, opx, opy = self._pan_start
            self._pan_x = opx + (event.x - sx)
            self._pan_y = opy + (event.y - sy)
            self.desenhar(relayout=False)

    def _on_release(self, event):
        was_moved = self._drag_moved
        dragged = self._drag_node
        self._drag_node = None
        self._pan_start = None
        self._press_pos = None
        if not was_moved and dragged:
            self._toggle_expand_node(dragged)

    def _on_click(self, event):
        """Mantido para compatibilidade com chamadas/testes diretos."""
        nome = self._no_sobre(event.x, event.y)
        if nome:
            self._toggle_expand_node(nome)

    def _toggle_expand_node(self, nome):
        if nome in self._foco:
            self._foco.discard(nome)
        else:
            self._foco.add(nome)
        self.desenhar(relayout=True)

    def _on_double_click(self, event):
        nome = self._no_sobre(event.x, event.y)
        if not nome or not self.on_cross_filter:
            return
        modo = self.modo_var.get()
        if modo == "Coautoria":
            self.on_cross_filter({"autor": nome})
        elif modo == "Palavras-chave":
            self.on_cross_filter({"palavra_chave": nome})
        else:
            self.on_cross_filter({"instituicao": nome})

    def _apagar_tooltip(self):
        for item in self._tooltip_ids:
            self.canvas.delete(item)
        self._tooltip_ids = []

    def _mostrar_tooltip(self, nome):
        if nome not in self._nos:
            return
        x, y, raio = self._nos[nome]
        meta = self._node_meta.get(nome, {})
        modo = self.modo_var.get()
        linhas = [nome]
        if modo == "Coautoria":
            afils = sorted(self._afiliacoes.get(nome, set()))
            linhas.extend(afils if afils else ["Afiliação não informada"])
        metrica = f"{meta.get('pubs', 0)} pub. · Comunidade {meta.get('comm', 1)}"
        if meta.get("cit"):
            metrica += f" · {meta['cit']} citações"
        linhas.append(metrica)
        linhas.append("Duplo clique para filtrar o painel")

        largest = max(len(l) for l in linhas)
        larg = max(210, int(7.2 * largest + 28))
        alt = 20 * len(linhas) + 20
        w = max(self.canvas.winfo_width(), 440)
        tx = min(max(x - larg / 2, 8), max(w - larg - 8, 8))
        ty = y - raio - alt - 12
        if ty < 8:
            ty = y + raio + 12

        cor_barra = cor("amber") if meta.get("eh_destaque") else cor("primaria")
        ret = self.canvas.create_rectangle(
            tx, ty, tx + larg, ty + alt,
            fill=cor("card"), outline=cor("grade"), width=1.2,
        )
        bar = self.canvas.create_rectangle(
            tx, ty, tx + larg, ty + 4, fill=cor_barra, outline=""
        )
        self._tooltip_ids.extend([ret, bar])
        for i, linha in enumerate(linhas):
            if i == 0:
                fonte = (FONTE, 10, "bold")
                cor_txt = cor("texto")
            elif i == len(linhas) - 2:
                fonte = (FONTE, 8, "bold")
                cor_txt = cor("amber") if meta.get("eh_destaque") else cor("destaque")
            else:
                fonte = (FONTE, 8)
                cor_txt = cor("texto_suave")
            item = self.canvas.create_text(
                tx + 12, ty + 16 + i * 20, anchor="w",
                text=linha, fill=cor_txt, font=fonte,
            )
            self._tooltip_ids.append(item)

    def destroy(self):
        self._stop_play()
        super().destroy()
