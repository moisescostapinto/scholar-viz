"""Rede de coautoria interativa desenhada em Tkinter Canvas.

Recursos:
- Nós proporcionais ao total de citações do autor (ou nº de publicações,
  quando não há dado de citações); arestas com espessura ∝ colaborações
- **Hover**: mostra o nome completo do autor e a afilhiação abaixo do nome
- **Clique no nó**: expande ou recolhe as colaborações diretas desse autor
- Cores suiviam o tema claro/escuro ativo

Sem dependências além de Tkinter e networkx — funciona no aplicativo, no
pacote .deb e nos executáveis.
"""
import sys
import tkinter as tk
from collections import Counter
from tkinter import ttk

import networkx as nx

from .visualize import cor

FONTE = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


class NetworkCanvas(ttk.Frame):
    MAX_INICIAIS = 12  # autores exibidos antes de qualquer expansão

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, bg=cor("painel"), highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        ttk.Label(
            self,
            text="Passe o mouse sobre um nó para ver nome completo e afilhiação · "
                 "clique no nó para expandir ou recolher as colaborações do autor.",
            wraplength=760,
        ).pack(fill="x", padx=8, pady=6)

        self._refs = []
        self._foco = set()        # autores com cluster expandido
        self._nos = {}            # nome -> (x, y, raio)
        self._afiliacoes = {}     # nome -> conjunto de instituições
        self._tooltip_ids = []
        self._hover = None

        self.canvas.bind("<Configure>", lambda e: self.desenhar())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<Button-1>", self._on_click)

    def set_refs(self, refs: list):
        self._refs = refs
        self._foco = set()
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
        self._tooltip_ids = []
        self._hover = None
        if not self._refs:
            return

        grafo, contagens, citacoes, afiliacoes = self._construir_dados()
        self._afiliacoes = afiliacoes
        if grafo.number_of_edges() == 0:
            self._mensagem("Rede indisponível: nenhuma coautoria encontrada nos dados.")
            return

        visiveis = {a for a, _ in contagens.most_common(self.MAX_INICIAIS)}
        for fok in list(self._foco):
            visiveis.add(fok)
            visiveis.update(grafo.neighbors(fok))  # expande um salto de colaboração
        sub = grafo.subgraph(visiveis)
        if sub.number_of_nodes() < 2:
            self._mensagem("Adicione autores para visualizar a rede de coautoria.")
            return

        pos = nx.spring_layout(sub, seed=42, k=0.9, iterations=200)
        w = max(self.canvas.winfo_width(), 420)
        h = max(self.canvas.winfo_height(), 320)
        margem = 70
        xs = [p[0] for p in pos.values()]
        ys = [p[1] for p in pos.values()]
        minx, maxx = min(xs), max(xs)
        miny, maxy = min(ys), max(ys)
        dx = (maxx - minx) or 1
        dy = (maxy - miny) or 1
        pontos = {
            nome: (margem + (px - minx) / dx * (w - 2 * margem),
                   margem + (py - miny) / dy * (h - 2 * margem))
            for nome, (px, py) in pos.items()
        }

        max_cit = max(citacoes.values()) if citacoes else 0
        for nome, (x, y) in pontos.items():
            if max_cit:
                raio = 20 + 22 * (citacoes[nome] / max_cit)
            else:
                raio = 20 + 6 * contagens[nome]
            self._nos[nome] = (x, y, raio)

        # Arestas primeiro (ficam atrás dos nós), espessura ∝ colaborações
        for u, v, dados in sub.edges(data=True):
            x1, y1, _ = self._nos[u]
            x2, y2, _ = self._nos[v]
            self.canvas.create_line(x1, y1, x2, y2, fill=cor("arestas"),
                                    width=1.5 + dados["weight"])

        # Nós: preenchimento primario; autores expandidos em cor mais escura
        for nome, (x, y, raio) in self._nos.items():
            preenchimento = cor("primaria_escuro") if nome in self._foco else cor("primaria")
            self.canvas.create_oval(x - raio, y - raio, x + raio, y + raio,
                                    fill=preenchimento, outline=cor("borda_no"), width=2)
            self.canvas.create_text(x, y, text=nome.split()[-1], fill="white",
                                    font=(FONTE, 9, "bold"))

    def _mensagem(self, texto):
        self.canvas.create_text(16, 16, anchor="nw", text=texto,
                                fill=cor("texto_suave"), font=(FONTE, 11))

    # ---------------------------------------------------------- interação
    def _no_sobre(self, x, y):
        for nome, (nx_, ny_, raio) in self._nos.items():
            if (x - nx_) ** 2 + (y - ny_) ** 2 <= (raio + 4) ** 2:
                return nome
        return None

    def _on_motion(self, event):
        nome = self._no_sobre(event.x, event.y)
        if nome == self._hover:
            return
        self._hover = nome
        self._apagar_tooltip()
        if nome:
            self._mostrar_tooltip(nome)

    def _on_leave(self, _event):
        self._hover = None
        self._apagar_tooltip()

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
        linhas = [nome] + sorted(self._afiliacoes.get(nome, set()))
        if len(linhas) == 1:
            linhas.append("Afiliação não informada")
        largest = max(len(l) for l in linhas)
        larg = max(170, 7.5 * largest + 24)
        alt = 26 * len(linhas) + 12
        w = self.canvas.winfo_width()
        tx = min(max(x - larg / 2, 4), max(w - larg - 4, 4))
        ty = y - raio - alt - 10
        if ty < 4:  # sem espaço acima: mostra abaixo do nó
            ty = y + raio + 10
        ret = self.canvas.create_rectangle(tx, ty, tx + larg, ty + alt,
                                           fill=cor("card"), outline=cor("grade"), width=1)
        self._tooltip_ids.append(ret)
        for i, linha in enumerate(linhas):
            fonte = (FONTE, 10, "bold") if i == 0 else (FONTE, 9)
            cor_txt = cor("texto") if i == 0 else cor("texto_suave")
            item = self.canvas.create_text(tx + 12, ty + 16 + i * 25, anchor="w",
                                           text=linha, fill=cor_txt, font=fonte)
            self._tooltip_ids.append(item)
