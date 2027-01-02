"""Visualizações da biblioteca de referências (matplotlib, backend Agg).

Cada builder retorna uma figura matplotlib (ou None quando não há dados
suficientes). A partir das figuras geramos:
- imagens em base64 para o relatório HTML (build_charts)
- arquivos PNG individuais (export_charts_png)
- cópias para exibição dentro da janela do aplicativo

Suporta temas claro e escuro (set_dark_mode): todos os elementos visuais
seguem a paleta oficial da identidade Scholar Viz ativa no momento da geração.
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
mas também sendo são foi esta estes essas esses ese esa aos às ao à pels pelas.num
the a an and or of in on for with to from by at as is are was were be been being that
this these those it its into not no than then so such
""".split())

# -------------------------------------------------------------------- temas
# Tokens oficiais: assets/brand/tokens-identidade-scholar-viz.json
TEMAS = {
    "claro": {
        "card": "#FFFFFF",
        "painel": "#F4F6FA",
        "texto": "#0F172A",
        "texto_suave": "#475569",
        "primaria": "#1D4ED8",
        "primaria_escuro": "#1E40AF",
        "secundaria": "#5B46E8",
        "destaque": "#0EA5E9",
        "amber": "#D97706",
        "teal": "#0D9488",
        "verde": "#0D9488",
        "grade": "#DCE3EE",
        "arestas": "#64748B",
        "borda_no": "#FFFFFF",
        "anel_foco": "#93C5FD",
        "anel_amber": "#FCD34D",
        "cabecalho_inicio": "#1D4ED8",
        "cabecalho_meio": "#3B47E0",
        "cabecalho_fim": "#5B46E8",
        "serie": ["#1D4ED8", "#0EA5E9", "#5B46E8", "#0D9488", "#D97706", "#64748B"],
        "nuvem_fundo": "#FFFFFF",
        "nuvem_cores": ["#1D4ED8", "#0EA5E9", "#5B46E8", "#0D9488", "#D97706"],
    },
    "escuro": {
        "card": "#131D31",
        "painel": "#0B1221",
        "texto": "#F1F5F9",
        "texto_suave": "#94A3B8",
        "primaria": "#3B82F6",
        "primaria_escuro": "#1D4ED8",
        "secundaria": "#818CF8",
        "destaque": "#38BDF8",
        "amber": "#F59E0B",
        "teal": "#14B8A6",
        "verde": "#14B8A6",
        "grade": "#24324D",
        "arestas": "#64748B",
        "borda_no": "#0B1221",
        "anel_foco": "#60A5FA",
        "anel_amber": "#F59E0B",
        "cabecalho_inicio": "#1D4ED8",
        "cabecalho_meio": "#3B47E0",
        "cabecalho_fim": "#5B46E8",
        "serie": ["#3B82F6", "#38BDF8", "#818CF8", "#2DD4BF", "#F59E0B", "#94A3B8"],
        "nuvem_fundo": "#131D31",
        "nuvem_cores": ["#60A5FA", "#38BDF8", "#818CF8", "#2DD4BF", "#F59E0B"],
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


def _estilizar_ax(ax, titulo, xlabel=None, ylabel=None, grid_axis=None):
    ax.set_title(titulo, fontsize=13, fontweight="bold", color=cor("texto"), pad=12)
    if xlabel:
        ax.set_xlabel(xlabel, color=cor("texto_suave"), fontsize=9.5)
    if ylabel:
        ax.set_ylabel(ylabel, color=cor("texto_suave"), fontsize=9.5)
    ax.tick_params(colors=cor("texto_suave"), labelsize=9)
    for spine in ax.spines.values():
        spine.set_color(cor("grade"))
    ax.spines[["top", "right"]].set_visible(False)
    if grid_axis:
        ax.grid(axis=grid_axis, linestyle="--", linewidth=0.7,
                alpha=0.65, color=cor("grade"))
        ax.set_axisbelow(True)


def _fig_to_base64(fig) -> str:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=120, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _barh(names: list, values: list, title: str, color=None, highlight_top: bool = False):
    serie = cor("serie")
    if color is None:
        cores = [cor("primaria")] * len(names)
    elif isinstance(color, list):
        cores = color
    else:
        cores = [color] * len(names)
    if highlight_top and cores:
        # O item líder (index 0 antes do reverse) recebe o destaque âmbar
        cores = [cor("amber")] + [c for c in cores[1:]]
    fig, ax = _novo_fig((8.2, max(2.6, 0.44 * len(names) + 1.0)))
    bars = ax.barh(names[::-1], values[::-1], color=cores[::-1], height=0.66)
    if any(values):
        ax.bar_label(bars, padding=4, fontsize=9, fontweight="bold", color=cor("texto"))
    ax.margins(x=0.18)  # espaço para o rótulo no final de cada barra
    _estilizar_ax(ax, title, xlabel="Quantidade", grid_axis="x")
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
    vals = [c for _, c in ordered]
    pico = max(vals) if vals else 0
    cores = [cor("amber") if (c == pico and n > 1) else cor("primaria") for c in vals]
    fig, ax = _novo_fig((max(8.2, 0.62 * n + 2), 4.1))
    x = list(range(n))
    bars = ax.bar(x, vals, color=cores, width=0.66)
    ax.bar_label(bars, padding=3, fontsize=9, fontweight="bold", color=cor("texto"))
    ax.margins(y=0.18)
    ax.set_xticks(x)
    labels = [str(y) for y, _ in ordered]
    if n > 6:
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
    else:
        ax.set_xticklabels(labels)
    _estilizar_ax(ax, "Publicações por ano", ylabel="Nº de publicações", grid_axis="y")
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    return fig


def chart_top_authors(refs: list, n: int = 10):
    counts = Counter(a for r in refs for a in r.authors)
    if not counts:
        return None
    top = counts.most_common(n)
    return _barh([a for a, _ in top], [c for _, c in top], f"Top {n} autores",
                 color=cor("primaria"), highlight_top=False)


def chart_keywords(refs: list, n: int = 15):
    counts, has_keywords = _termos_frequentes(refs)
    top = counts.most_common(n) or [("sem dados", 0)]
    return _barh([t for t, _ in top], [c for _, c in top],
                 "Termos frequentes" + ("" if has_keywords else " (extraídos dos títulos)"),
                 color=cor("secundaria"))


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
                 fontsize=13, fontweight="bold", color=cor("texto"), pad=10)
    return fig


def chart_top_venues(refs: list, n: int = 10):
    counts = Counter(r.venue for r in refs if r.venue)
    if not counts:
        return None
    top = counts.most_common(n)
    serie = cor("serie")
    cores = [serie[i % len(serie)] for i in range(len(top))]
    return _barh([v for v, _ in top], [c for _, c in top],
                 f"Periódicos e eventos ({'top ' + str(n) if len(top) > n else 'todos'})",
                 color=cores)


def chart_top_cited(refs: list, n: int = 10):
    cited = [(r.citations, r.title) for r in refs if r.citations]
    if not cited:
        return None
    cited.sort(reverse=True)
    top = cited[:n]
    labels = [(t[:45] + "…") if len(t) > 45 else t for _, t in top]
    return _barh(labels, [c for c, _ in top], "Mais citadas",
                 color=cor("destaque"), highlight_top=True)


def chart_coauthorship_network(refs: list, max_authors: int = 15):
    """Rede de coautoria com hierarquia cromática oficial do Scholar Viz.

    - autor de maior impacto (mais citações ou maior produção) em âmbar
    - demais nós na sequência cobalto/ciano/índigo/teal
    - espessura da aresta proporcional às colaborações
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

    metrica = cit_autor if cit_autor else counts
    destaque_autor = max(graph.nodes, key=lambda n: metrica[n])
    serie_base = [cor("primaria"), cor("destaque"), cor("secundaria"), cor("teal")]

    if cit_autor:
        max_cit = max(cit_autor.values()) or 1
        sizes = [720 + 2300 * (cit_autor[n] / max_cit) for n in graph.nodes]
        legenda = "tamanho do nó proporcional a citações"
    else:
        sizes = [620 + 360 * counts[n] for n in graph.nodes]
        legenda = "tamanho do nó proporcional a publicações"

    node_colors = [
        cor("amber") if n == destaque_autor else serie_base[idx % len(serie_base)]
        for idx, n in enumerate(graph.nodes)
    ]
    larguras = [2.0 + 1.5 * graph[u][v]["weight"] for u, v in graph.edges]

    fig, ax = _novo_fig((9, 6.5))
    nx.draw_networkx_edges(graph, pos, ax=ax, edge_color=cor("arestas"),
                           width=larguras, alpha=0.6)
    # Anel sutil ao redor do autor destaque (ecoa o vértice âmbar da marca)
    nx.draw_networkx_nodes(
        graph, pos, nodelist=[destaque_autor], ax=ax,
        node_size=[sizes[list(graph.nodes).index(destaque_autor)] * 1.42],
        node_color="none", edgecolors=cor("anel_amber"), linewidths=2.6, alpha=0.65,
    )
    nx.draw_networkx_nodes(graph, pos, ax=ax, node_size=sizes,
                           node_color=node_colors, edgecolors=cor("borda_no"),
                           linewidths=1.8)
    for idx, author in enumerate(graph.nodes):
        label = author.split()[-1]
        if len(label) > 12:
            label = label[:11] + "…"
        px, py = pos[author]
        cor_lbl = "#0F172A" if (author == destaque_autor and dark_mode_ativo()) else "#FFFFFF"
        fsize = 7.5 if len(label) > 7 else 8.5
        ax.text(px, py, label, fontsize=fsize, fontweight="bold",
                color=cor_lbl, ha="center", va="center", zorder=5)

    ax.set_title(f"Rede de coautoria ({legenda} · âmbar = maior impacto)",
                 fontsize=12, fontweight="bold", color=cor("texto"), pad=10)
    ax.axis("off")
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    mx = (max(xs) - min(xs)) * 0.2 + 0.16
    my = (max(ys) - min(ys)) * 0.2 + 0.16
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
