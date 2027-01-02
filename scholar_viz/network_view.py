"""Rede de coautoria interativa desenhada em Tkinter Canvas.

Recursos:
- Nós proporcionais ao total de citações do autor (ou nº de publicações,
  quando não há dado de citações); arestas com espessura proporcional às colaborações
- Hierarquia visual alinhada à identidade Scholar Viz: autor de maior impacto
  em âmbar, demais na paleta cobalto/ciano/índigo/teal e anel externo nos
  clusters expandidos
- **Hover**: destaca arestas e vizinhos diretos, exibe tooltip com nome
  completo, afiliação, nº de publicações e citações
- **Clique no nó**: expande ou recolhe as colaborações diretas desse autor
- Cores seguem o tema claro/escuro ativo sem reconstruir o widget

Sem dependências além de Tkinter e networkx: funciona no aplicativo, no
pacote .deb e nos executáveis.
"""
import sys
import tkinter as tk
from collections import Counter
from tkinter import ttk

import networkx as nx

from .visualize import cor, dark_mode_ativo

FONTE = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


class NetworkCanvas(ttk.Frame):
    MAX_INICIAIS = 12  # autores exibidos antes de qualquer expansão

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, bg=cor("painel"), highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.footer = tk.Frame(self, bg=cor("card"), highlightbackground=cor("grade"),
                               highlightthickness=1)
        self.footer.pack(fill="x", side="bottom")

        self.legenda_frame = tk.Frame(self.footer, bg=cor("card"))
        self.legenda_frame.pack(side="left", padx=12, pady=7)

        self._legend_items = []
        for cor_chave, texto in [
            ("amber", "Maior impacto"),
            ("primaria", "Coautor"),
            ("anel_foco", "Cluster expandido"),
        ]:
            dot = tk.Canvas(self.legenda_frame, width=12, height=12,
                            bg=cor("card"), highlightthickness=0)
            dot.pack(side="left", padx=(0, 4))
            lbl = tk.Label(self.legenda_frame, text=texto, bg=cor("card"),
                           fg=cor("texto_suave"), font=(FONTE, 8))
            lbl.pack(side="left", padx=(0, 12))
            self._legend_items.append((dot, lbl, cor_chave))

        self.dica_lbl = tk.Label(
            self.legenda_frame,
            text="Tamanho = citações · espessura = coautorias · clique no nó para expandir",
            bg=cor("card"), fg=cor("texto_suave"), font=(FONTE, 8),
        )
        self.dica_lbl.pack(side="left")

        self.btn_recolher = ttk.Button(
            self.footer, text="Recolher todos", command=self.recolher_todos, state="disabled"
        )
        self.btn_recolher.pack(side="right", padx=10, pady=5)

        self._refs = []
        self._foco = set()        # autores com cluster expandido
        self._nos = {}            # nome -> (x, y, raio)
        self._arestas = []        # lista de (u, v, weight, line_id)
        self._node_meta = {}      # nome -> dict(pubs, cit, cor_fill, oval_id, halo_id, text_id, label_bg_id)
        self._afiliacoes = {}     # nome -> conjunto de instituições
        self._destaque_autor = None
        self._tooltip_ids = []
        self._hover = None
        self._grafo_sub = None

        self._atualizar_legenda_cores()

        self.canvas.bind("<Configure>", lambda e: self.desenhar())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<Button-1>", self._on_click)

    def _atualizar_legenda_cores(self):
        bg = cor("card")
        fg = cor("texto_suave")
        self.footer.configure(bg=bg, highlightbackground=cor("grade"))
        self.legenda_frame.configure(bg=bg)
        self.dica_lbl.configure(bg=bg, fg=fg)
        for dot, lbl, chave in self._legend_items:
            dot.configure(bg=bg)
            dot.delete("all")
            if chave == "anel_foco":
                dot.create_oval(2, 2, 10, 10, fill="", outline=cor(chave), width=2)
            else:
                dot.create_oval(2, 2, 10, 10, fill=cor(chave), outline="")
            lbl.configure(bg=bg, fg=fg)

    def aplicar_tema(self):
        """Atualiza cores do canvas e da barra inferior sem perder o estado."""
        self.canvas.configure(bg=cor("painel"))
        self._atualizar_legenda_cores()
        self.desenhar()

    def recolher_todos(self):
        """Fecha todos os clusters expandidos e volta aos autores principais."""
        self._foco = set()
        self.btn_recolher.config(state="disabled")
        self.desenhar()

    def set_refs(self, refs: list):
        self._refs = refs
        self._foco = set()
        self.btn_recolher.config(state="disabled")
        self.desenhar()

    # ------------------------------------------------------------ dados
    def _construir_dados(self):
        contagens = Counter(a for r in self._refs for a in r.authors)
        citacoes = Counter()
        afiliacoes = {}
        grafo = nx.Graph()
        for r in self._refs:
            for a in r.authors:
                if r.citations:
                    citacoes[a] += r.citations
                if r.institution:
                    afiliacoes.setdefault(a, set()).add(r.institution)
            autores = r.authors
            for i in range(len(autores)):
                for j in range(i + 1, len(autores)):
                    a, b = autores[i], autores[j]
                    if grafo.has_edge(a, b):
                        grafo[a][b]["weight"] += 1
                    else:
                        grafo.add_edge(a, b, weight=1)
        return grafo, contagens, citacoes, afiliacoes

    # ------------------------------------------------------------ desenho
    def desenhar(self):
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
        if grafo.number_of_edges() == 0:
            self._mensagem("Rede indisponível: nenhuma coautoria encontrada nos dados.")
            return

        visiveis = {a for a, _ in contagens.most_common(self.MAX_INICIAIS)}
        for fok in list(self._foco):
            if fok in grafo:
                visiveis.add(fok)
                visiveis.update(grafo.neighbors(fok))  # expande um salto de colaboração
        sub = grafo.subgraph(visiveis)
        if sub.number_of_nodes() < 2:
            self._mensagem("Adicione autores para visualizar a rede de coautoria.")
            return
        self._grafo_sub = sub

        pos = nx.spring_layout(sub, seed=42, k=0.95, iterations=200)
        w = max(self.canvas.winfo_width(), 420)
        h = max(self.canvas.winfo_height(), 320)
        margem_x = 76
        margem_y = 64
        xs = [p[0] for p in pos.values()]
        ys = [p[1] for p in pos.values()]
        minx, maxx = min(xs), max(xs)
        miny, maxy = min(ys), max(ys)
        dx = (maxx - minx) or 1
        dy = (maxy - miny) or 1
        pontos = {
            nome: (
                margem_x + (px - minx) / dx * (w - 2 * margem_x),
                margem_y + (py - miny) / dy * (h - 2 * margem_y),
            )
            for nome, (px, py) in pos.items()
        }

        max_cit = max(citacoes.values()) if citacoes else 0
        metrica = citacoes if max_cit else contagens
        destaque = max(sub.nodes, key=lambda n: metrica[n])
        self._destaque_autor = destaque

        serie_base = [cor("primaria"), cor("destaque"), cor("secundaria"), cor("teal")]

        for nome, (x, y) in pontos.items():
            if max_cit:
                raio = 18 + 23 * (citacoes[nome] / max_cit)
            else:
                raio = 18 + 6 * contagens[nome]
            self._nos[nome] = (x, y, raio)

        # Arestas primeiro (ficam atrás dos nós), espessura proporcional a colaborações
        for u, v, dados in sub.edges(data=True):
            x1, y1, _ = self._nos[u]
            x2, y2, _ = self._nos[v]
            line_id = self.canvas.create_line(
                x1, y1, x2, y2,
                fill=cor("arestas"),
                width=1.4 + min(dados["weight"], 5) * 0.9,
            )
            self._arestas.append((u, v, dados["weight"], line_id))

        # Nós com hierarquia cromática oficial e anel de foco nos expandidos
        for idx, (nome, (x, y, raio)) in enumerate(self._nos.items()):
            eh_destaque = nome == destaque
            eh_foco = nome in self._foco
            fill = cor("amber") if eh_destaque else serie_base[idx % len(serie_base)]

            halo_id = None
            if eh_foco or eh_destaque:
                anel_r = raio + 6
                anel_cor = cor("anel_foco") if eh_foco else cor("anel_amber")
                halo_id = self.canvas.create_oval(
                    x - anel_r, y - anel_r, x + anel_r, y + anel_r,
                    fill="", outline=anel_cor, width=2.4 if eh_foco else 1.8,
                )

            oval_id = self.canvas.create_oval(
                x - raio, y - raio, x + raio, y + raio,
                fill=fill, outline=cor("borda_no"), width=2.2,
            )

            sobrenome = nome.split()[-1]
            cabe_dentro = raio >= 25 and len(sobrenome) * 6.5 <= (raio * 1.85)
            label_bg_id = None
            if cabe_dentro:
                txt_cor = "#0F172A" if (eh_destaque and dark_mode_ativo()) else "#FFFFFF"
                text_id = self.canvas.create_text(
                    x, y, text=sobrenome, fill=txt_cor, font=(FONTE, 9, "bold")
                )
            else:
                curto = sobrenome if len(sobrenome) <= 14 else sobrenome[:13] + "…"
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
                "fill": fill,
                "eh_destaque": eh_destaque,
                "oval_id": oval_id,
                "halo_id": halo_id,
                "text_id": text_id,
                "label_bg_id": label_bg_id,
            }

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

    def _aplicar_destaque_hover(self, alvo):
        if not self._grafo_sub:
            return
        if alvo is None:
            for _u, _v, weight, line_id in self._arestas:
                self.canvas.itemconfig(
                    line_id, fill=cor("arestas"),
                    width=1.4 + min(weight, 5) * 0.9,
                )
            for meta in self._node_meta.values():
                self.canvas.itemconfig(meta["oval_id"], fill=meta["fill"],
                                       outline=cor("borda_no"), width=2.2)
            return

        vizinhos = set(self._grafo_sub.neighbors(alvo)) | {alvo}
        for u, v, weight, line_id in self._arestas:
            if alvo in (u, v):
                self.canvas.itemconfig(
                    line_id, fill=cor("destaque"),
                    width=2.4 + min(weight, 5) * 1.0,
                )
            else:
                self.canvas.itemconfig(
                    line_id, fill=cor("grade"),
                    width=1.0,
                )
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
        nome = self._no_sobre(event.x, event.y)
        self.canvas.config(cursor="hand2" if nome else "")
        if nome == self._hover:
            return
        self._hover = nome
        self._apagar_tooltip()
        self._aplicar_destaque_hover(nome)
        if nome:
            self._mostrar_tooltip(nome)

    def _on_leave(self, _event):
        self._hover = None
        self.canvas.config(cursor="")
        self._apagar_tooltip()
        self._aplicar_destaque_hover(None)

    def _on_click(self, event):
        nome = self._no_sobre(event.x, event.y)
        if not nome:
            return
        if nome in self._foco:
            self._foco.discard(nome)
        else:
            self._foco.add(nome)
        self.desenhar()

    def _apagar_tooltip(self):
        for item in self._tooltip_ids:
            self.canvas.delete(item)
        self._tooltip_ids = []

    def _mostrar_tooltip(self, nome):
        if nome not in self._nos:
            return
        x, y, raio = self._nos[nome]
        meta = self._node_meta.get(nome, {})
        afils = sorted(self._afiliacoes.get(nome, set()))
        sub_af = afils if afils else ["Afiliação não informada"]
        metrica = f"{meta.get('pubs', 0)} pub."
        if meta.get("cit"):
            metrica += f" · {meta['cit']} citações"
        linhas = [nome] + sub_af + [metrica]
        largest = max(len(l) for l in linhas)
        larg = max(195, int(7.3 * largest + 28))
        alt = 21 * len(linhas) + 20
        w = max(self.canvas.winfo_width(), 420)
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
            tx, ty, tx + larg, ty + 4,
            fill=cor_barra, outline="",
        )
        self._tooltip_ids.extend([ret, bar])
        for i, linha in enumerate(linhas):
            if i == 0:
                fonte = (FONTE, 10, "bold")
                cor_txt = cor("texto")
            elif i == len(linhas) - 1:
                fonte = (FONTE, 8, "bold")
                cor_txt = cor("amber") if meta.get("eh_destaque") else cor("destaque")
            else:
                fonte = (FONTE, 8)
                cor_txt = cor("texto_suave")
            item = self.canvas.create_text(
                tx + 12, ty + 16 + i * 21, anchor="w",
                text=linha, fill=cor_txt, font=fonte,
            )
            self._tooltip_ids.append(item)
