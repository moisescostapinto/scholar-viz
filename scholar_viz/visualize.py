"""Visualizações da biblioteca de referências (matplotlib, backend Agg — sem tela necessária).

Cada builder retorna uma figura matplotlib (ou None quando não há dados suficentes).
A partir das figuras geramos:
- imagens em base64 para o relatório HTML (build_charts)
- arquivos PNG individuais (export_charts_png)
"""
import base64
import io
import os
import re
from collections import Counter

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import networkx as nx

from .models import Reference

STOPWORDS = set("""
a o e ou de da do das dos em um uma uns umas para por com sem sob sobre entre como mais
mas também sendo são foi são esta estes essas esses ese esa aos às ao à pels pelas.num
the a an and or of in on for with to from by at as is are was were be been being that
this these those it its into not no than then so such
""".split())

COR_PRIMARIA = "#2563eb"
COR_SECUNDARIA = "#7c3aed"


def _fig_to_base64(fig) -> str:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=110, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _barh(names: list, values: list, title: str, color=COR_PRIMARIA):
    fig, ax = plt.subplots(figsize=(8, max(2.5, 0.42 * len(names) + 1)))
    ax.barh(names[::-1], values[::-1], color=color)
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xlabel("Quantidade")
    ax.spines[["top", "right"]].set_visible(False)
    fig.patch.set_facecolor("white")
    return fig


def chart_publications_per_year(refs: list):
    years = [r.year for r in refs if r.year]
    if not years:
        return None
    counts = Counter(years)
    ordered = sorted(counts.items())
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar([str(y) for y, _ in ordered], [c for _, c in ordered], color=COR_PRIMARIA)
    ax.set_title("Publicações por ano", fontsize=13, fontweight="bold")
    ax.set_ylabel("Nº de publicações")
    ax.spines[["top", "right"]].set_visible(False)
    fig.patch.set_facecolor("white")
    return fig


def chart_top_authors(refs: list, n: int = 10):
    counts = Counter(a for r in refs for a in r.authors)
    if not counts:
        return None
    top = counts.most_common(n)
    return _barh([a for a, _ in top], [c for _, c in top], f"Top {n} autores")


def chart_keywords(refs: list, n: int = 15):
    counts = Counter()
    has_keywords = any(r.keywords for r in refs)
    for r in refs:
        if has_keywords:
            counts.update(k.lower() for k in r.keywords)
        else:
            # Sem keywords no arquivo: extrai termos significativos dos títulos
            for word in re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.title.lower()):
                if word not in STOPWORDS:
                    counts[word] += 1
    top = counts.most_common(n)
    if not top:
        top = [("sem dados", 0)]
    return _barh([t for t, _ in top], [c for _, c in top],
                 "Termos frequentes" + ("" if has_keywords else " (extraídos dos títulos)"),
                 COR_SECUNDARIA)


def chart_top_venues(refs: list, n: int = 10):
    counts = Counter(r.venue for r in refs if r.venue)
    if not counts:
        return None
    top = counts.most_common(n)
    return _barh([v for v, _ in top], [c for _, c in top],
                 f"Periódicos e eventos ({'top ' + str(n) if len(top) > n else 'todos'})")


def chart_top_cited(refs: list, n: int = 10):
    cited = [(r.citations, r.title) for r in refs if r.citations]
    if not cited:
        return None
    cited.sort(reverse=True)
    top = cited[:n]
    labels = [(t[:45] + "…") if len(t) > 45 else t for _, t in top]
    return _barh(labels, [c for c, _ in top], "Mais citadas", "#059669")


def chart_coauthorship_network(refs: list, max_authors: int = 15):
    counts = Counter(a for r in refs for a in r.authors)
    if len(counts) < 2:
        return None
    top = [a for a, _ in counts.most_common(max_authors)]
    top_set = set(top)
    graph = nx.Graph()
    graph.add_nodes_from(top)
    for r in refs:
        authors = [a for a in r.authors if a in top_set]
        for i in range(len(authors)):
            for j in range(i + 1, len(authors)):
                if graph.has_edge(authors[i], authors[j]):
                    graph[authors[i]][authors[j]]["weight"] += 1
                else:
                    graph.add_edge(authors[i], authors[j], weight=1)
    if graph.number_of_edges() == 0:
        return None
    pos = nx.spring_layout(graph, seed=42, k=0.55)
    labels = {a: a.split()[-1] for a in graph.nodes}  # sobrenome no grafo
    fig, ax = plt.subplots(figsize=(8, 6))
    nx.draw_networkx_edges(graph, pos, ax=ax, edge_color="#94a3b8", width=1.2)
    nx.draw_networkx_nodes(graph, pos, ax=ax, node_size=900, node_color=COR_PRIMARIA)
    nx.draw_networkx_labels(graph, pos, labels, font_size=8, font_color="white",
                            font_weight="bold", ax=ax)
    ax.set_title("Rede de coautoria (autor → sobrenome)", fontsize=13, fontweight="bold")
    ax.axis("off")
    fig.patch.set_facecolor("white")
    return fig


# (título no relatório, nome do arquivo PNG, builder)
CHART_BUILDERS = [
    ("Publicações por ano", "publicacoes_por_ano", chart_publications_per_year),
    ("Autores mais publicados", "autores_mais_publicados", chart_top_authors),
    ("Termos frequentes", "termos_frequentes", chart_keywords),
    ("Periódicos e eventos", "periodicos_e_eventos", chart_top_venues),
    ("Mais citadas", "mais_citadas", chart_top_cited),
    ("Rede de coautoria", "rede_de_coautoria", chart_coauthorship_network),
]


def build_charts(refs: list) -> dict:
    """Gera todos os gráficos aplicáveis e retorna {título: imagem_base64}."""
    charts = {}
    for title, _slug, builder in CHART_BUILDERS:
        fig = builder(refs)
        if fig is not None:
            charts[title] = _fig_to_base64(fig)
    return charts


def export_charts_png(refs: list, folder: str) -> list:
    """Salva cada gráfico aplicável como arquivo PNG individual na pasta informada.

    Retorna a lista de caminhos dos arquivos criados.
    """
    os.makedirs(folder, exist_ok=True)
    saved = []
    for index, (title, slug, builder) in enumerate(CHART_BUILDERS, start=1):
        fig = builder(refs)
        if fig is None:
            continue
        path = os.path.join(folder, f"{index:02d}_{slug}.png")
        fig.savefig(path, format="png", dpi=150, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        saved.append(path)
    return saved


def compute_stats(refs: list) -> dict:
    years = [r.year for r in refs if r.year]
    citations = [r.citations for r in refs if r.citations is not None]
    authors = {a for r in refs for a in r.authors}
    venues = {r.venue for r in refs if r.venue}
    return {
        "total": len(refs),
        "autores": len(authors),
        "periodicos_eventos": len(venues),
        "ano_inicial": min(years) if years else None,
        "ano_final": max(years) if years else None,
        "citacoes_total": sum(citations) if citations else None,
        "media_citacoes": round(sum(citations) / len(citations), 1) if citations else None,
    }
