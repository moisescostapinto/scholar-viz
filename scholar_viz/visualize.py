"""Visualizações da biblioteca de referências (matplotlib, backend Agg).

Cada builder retorna uma figura matplotlib (ou None quando não há dados
suficientes). A partir das figuras geramos:
- imagens em base64 para o relatório HTML (build_charts)
- arquivos PNG individuais (export_charts_png)
- cópias para exibição dentro da janela do aplicativo

Suporta temas claro e escuro (set_dark_mode) — todos os elementos visuais
seguem a paleta ativa no momento da geração.
"""
import base64
import io
import os
import re
import zlib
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

# -------------------------------------------------------------------- temas
TEMAS = {
    "claro": {
        "card": "#ffffff", "painel": "#f1f5f9", "texto": "#0f172a",
        "texto_suave": "#64748b", "primaria": "#2563eb", "primaria_escuro": "#1d4ed8",
        "secundaria": "#7c3aed", "verde": "#059669", "grade": "#e2e8f0",
        "arestas": "#475569", "borda_no": "#ffffff",
        "nuvem_fundo": "white", "nuvem_cores": ["#2563eb", "#7c3aed", "#059669"],
    },
    "escuro": {
        "card": "#1e293b", "painel": "#0f172a", "texto": "#e2e8f0",
        "texto_suave": "#94a3b8", "primaria": "#3b82f6", "primaria_escuro": "#2563eb",
        "secundaria": "#a78bfa", "verde": "#34d399", "grade": "#334155",
        "arestas": "#cbd5e1", "borda_no": "#0f172a",
        "nuvem_fundo": "#1e293b", "nuvem_cores": ["#60a5fa", "#a78bfa", "#34d399"],
    },
}

_modo_escuro = False


def set_dark_mode(valor: bool):
    """Ativa/desativa o tema escuro para as próximas figuras geradas."""
    global _modo_escuro
    _modo_escuro = bool(valor)


def dark_mode_ativo() -> bool:
    return _modo_escuro


def cor(nome: str) -> str:
    """Cor da paleta ativa."""
    return TEMAS["escuro" if _modo_escuro else "claro"][nome]


# ------------------------------------------------------------------ helpers
def _novo_fig(figsize):
    fig, ax = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor(cor("card"))
    ax.set_facecolor(cor("card"))
    return fig, ax


def _estilizar_ax(ax, titulo, xlabel=None, ylabel=None):
    ax.set_title(titulo, fontsize=13, fontweight="bold", color=cor("texto"))
    if xlabel:
        ax.set_xlabel(xlabel, color=cor("texto_suave"))
    if ylabel:
        ax.set_ylabel(ylabel, color=cor("texto_suave"))
    ax.tick_params(colors=cor("texto_suave"))
    for spine in ax.spines.values():
        spine.set_color(cor("grade"))
    ax.spines[["top", "right"]].set_visible(False)


def _fig_to_base64(fig) -> str:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=110, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _barh(names: list, values: list, title: str, color=None):
    color = color or cor("primaria")
    fig, ax = _novo_fig((8, max(2.5, 0.42 * len(names) + 1)))
    bars = ax.barh(names[::-1], values[::-1], color=color)
    if any(values):
        ax.bar_label(bars, padding=3, fontsize=9, color=cor("texto"))
    ax.margins(x=0.18)  # espaço para o rótulo no final de cada barra
    _estilizar_ax(ax, title, xlabel="Quantidade")
    return fig


def _termos_frequentes(refs: list):
    """Termos de keywords do arquivo ou, na falta, extraídos dos títulos."""
    counts = Counter()
    has_keywords = any(r.keywords for r in refs)
    for r in refs:
        if has_keywords:
            counts.update(k.lower() for k in r.keywords)
        else:
            for word in re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.title.lower()):
                if word not in STOPWORDS:
                    counts[word] += 1
    return counts, has_keywords


# ------------------------------------------------------------------ gráficos
def chart_publications_per_year(refs: list):
    years = [r.year for r in refs if r.year]
    if not years:
        return None
    ordered = sorted(Counter(years).items())
    n = len(ordered)
    # Largura cresce com o número de anos; rótulos rotacionados evitam sobreposição
    fig, ax = _novo_fig((max(8, 0.6 * n + 2), 4))
    x = list(range(n))
    bars = ax.bar(x, [c for _, c in ordered], color=cor("primaria"))
    ax.bar_label(bars, padding=2, fontsize=9, color=cor("texto"))
    ax.margins(y=0.18)  # espaço para o total no topo de cada barra
    ax.set_xticks(x)
    labels = [str(y) for y, _ in ordered]
    if n > 6:
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
    else:
        ax.set_xticklabels(labels)
    _estilizar_ax(ax, "Publicações por ano", ylabel="Nº de publicações")
    return fig


def chart_top_authors(refs: list, n: int = 10):
    counts = Counter(a for r in refs for a in r.authors)
    if not counts:
        return None
    top = counts.most_common(n)
    return _barh([a for a, _ in top], [c for _, c in top], f"Top {n} autores")


def chart_keywords(refs: list, n: int = 15):
    counts, has_keywords = _termos_frequentes(refs)
    top = counts.most_common(n) or [("sem dados", 0)]
    return _barh([t for t, _ in top], [c for _, c in top],
                 "Termos frequentes" + ("" if has_keywords else " (extraídos dos títulos)"),
                 cor("secundaria"))


def chart_nuvem_palavras(refs: list):
    """Nuvem de palavras a partir das keywords ou dos títulos."""
    try:
        from wordcloud import WordCloud
    except ImportError:
        return None
    counts, has_keywords = _termos_frequentes(refs)
    if not counts:
        return None
    paleta = cor("nuvem_cores")

    def color_func(word, font_size, position, orientation, font_path, random_state):
        return paleta[zlib.crc32(word.encode("utf-8")) % len(paleta)]

    wc = WordCloud(width=1000, height=500, background_color=cor("nuvem_fundo"),
                   color_func=color_func, collocations=False, min_font_size=10,
                   prefer_horizontal=1.0, random_state=42)
    wc.generate_from_frequencies(counts)
    fig, ax = _novo_fig((10, 5))
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    ax.set_title("Nuvem de palavras" + ("" if has_keywords else " (extraída dos títulos)"),
                 fontsize=13, fontweight="bold", color=cor("texto"))
    return fig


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
    return _barh(labels, [c for c, _ in top], "Mais citadas", cor("verde"))


def chart_coauthorship_network(refs: list, max_authors: int = 15):
    """Rede de coautoria com nós proporcionais às citações e arestas visíveis.

    - tamanho do nó ∝ total de citações dos trabalhos do autor
      (ou nº de publicações, quando não há dado de citações)
    - espessura da aresta ∝ nº de trabalhos em coautoria
    - layout espaçado e cores do tema para as linhas ficarem visíveis
    """
    counts = Counter(a for r in refs for a in r.authors)
    if len(counts) < 2:
        return None
    top = [a for a, _ in counts.most_common(max_authors)]
    top_set = set(top)

    cit_autor = Counter()
    for r in refs:
        if r.citations:
            for a in r.authors:
                if a in top_set:
                    cit_autor[a] += r.citations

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

    pos = nx.spring_layout(graph, seed=42, k=0.9, iterations=200)

    if cit_autor:
        max_cit = max(cit_autor.values()) or 1
        sizes = [700 + 2300 * (cit_autor[n] / max_cit) for n in graph.nodes]
        legenda = "tamanho do nó ∝ citações"
    else:
        sizes = [600 + 350 * counts[n] for n in graph.nodes]
        legenda = "tamanho do nó ∝ nº de publicações"
    larguras = [2.0 + 1.6 * graph[u][v]["weight"] for u, v in graph.edges]

    fig, ax = _novo_fig((9, 6.5))
    # Arestas primeiro, espessas e em cor contrastante — visíveis atrás dos nós
    nx.draw_networkx_edges(graph, pos, ax=ax, edge_color=cor("arestas"),
                           width=larguras, alpha=0.9)
    nx.draw_networkx_nodes(graph, pos, ax=ax, node_size=sizes,
                           node_color=cor("primaria"), edgecolors=cor("borda_no"),
                           linewidths=1.8)
    labels = {a: a.split()[-1] for a in graph.nodes}  # sobrenome no grafo
    nx.draw_networkx_labels(graph, pos, labels, font_size=9, font_color="white",
                            font_weight="bold", ax=ax)
    ax.set_title(f"Rede de coautoria — {legenda} · espessura ∝ colaborações",
                 fontsize=12, fontweight="bold", color=cor("texto"))
    ax.axis("off")
    # Define os limites a partir das posições: sem isso os nós podem ficar
    # fora da área visível (as arestas eram desenhadas, os nós não).
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    mx = (max(xs) - min(xs)) * 0.18 + 0.15
    my = (max(ys) - min(ys)) * 0.18 + 0.15
    ax.set_xlim(min(xs) - mx, max(xs) + mx)
    ax.set_ylim(min(ys) - my, max(ys) + my)
    return fig


# (título no relatório, nome do arquivo PNG, builder)
CHART_BUILDERS = [
    ("Publicações por ano", "publicacoes_por_ano", chart_publications_per_year),
    ("Autores mais publicados", "autores_mais_publicados", chart_top_authors),
    ("Termos frequentes", "termos_frequentes", chart_keywords),
    ("Nuvem de palavras", "nuvem_de_palavras", chart_nuvem_palavras),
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
        fig.savefig(path, format="png", dpi=150, bbox_inches="tight",
                    facecolor=fig.get_facecolor())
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
