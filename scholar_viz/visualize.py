"""Visualizações bibliométricas do Scholar Viz (matplotlib, backend Agg).

Inclui gráficos principais, análises avançadas (Dispersão Citações x Ano,
Evolução Temática, Heatmap Autor x Ano, Lei de Bradford, Lei de Lotka,
Rede de coocorrência de palavras-chave e Nuvem comparativa), métricas
avançadas (Índice h, i10, taxa de coautoria e CAGR) e metadados de
interação (tooltips e cross-filtering) usados pela interface desktop.
"""
import base64
import io
import math
import os
import re
import zlib
from collections import Counter, defaultdict

import matplotlib

matplotlib.use("Agg")

from matplotlib.collections import PatchCollection
from matplotlib.colors import Normalize, PowerNorm
from matplotlib.patches import Polygon as MplPolygon
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np

from .countries import (aggregate_citations_by_country, equal_earth_outline,
                        equal_earth_project, load_world_countries)
from .models import Reference

STOPWORDS = set("""
a o e ou de da do das dos em um uma uns umas para por com sem sob sobre entre como mais
mas também sendo são foi esta estes essas esses ese esa aos às ao à pels pelas num numa
pelo pela pelos pelas que seu sua seus suas dos das nos nas isto isso aquilo este esse
the a an and or of in on for with to from by at as is are was were be been being that
this these those it its into not no than then so such can may will also via using based
study paper analysis results method data approach research
""".split())

# -------------------------------------------------------------------- temas
# Tokens oficiais: assets/brand/tokens-identidade-scholar-viz.json
TEMAS = {
    "claro": {
        "card": "#FFFFFF",
        "painel": "#F6F8FC",
        "texto": "#0F172A",
        "texto_suave": "#64748B",
        "primaria": "#2563EB",
        "primaria_escuro": "#1D4ED8",
        "secundaria": "#5B46E8",
        "destaque": "#0EA5E9",
        "amber": "#D97706",
        "teal": "#0D9488",
        "verde": "#0D9488",
        "grade": "#E2E8F0",
        "arestas": "#64748B",
        "borda_no": "#FFFFFF",
        "anel_foco": "#93C5FD",
        "anel_amber": "#FCD34D",
        "cabecalho_inicio": "#1E40AF",
        "cabecalho_meio": "#2563EB",
        "cabecalho_fim": "#4F46E5",
        "serie": ["#2563EB", "#0EA5E9", "#5B46E8", "#0D9488", "#D97706", "#64748B"],
        "nuvem_fundo": "#FFFFFF",
        "nuvem_cores": ["#2563EB", "#0EA5E9", "#5B46E8", "#0D9488", "#D97706"],
        "heat_cmap": "Blues",
    },
    "escuro": {
        "card": "#151F35",
        "painel": "#0D1424",
        "texto": "#F1F5F9",
        "texto_suave": "#94A3B8",
        "primaria": "#3B82F6",
        "primaria_escuro": "#2563EB",
        "secundaria": "#818CF8",
        "destaque": "#38BDF8",
        "amber": "#F59E0B",
        "teal": "#14B8A6",
        "verde": "#14B8A6",
        "grade": "#26334D",
        "arestas": "#64748B",
        "borda_no": "#0D1424",
        "anel_foco": "#60A5FA",
        "anel_amber": "#F59E0B",
        "cabecalho_inicio": "#172554",
        "cabecalho_meio": "#1E3A8A",
        "cabecalho_fim": "#3730A3",
        "serie": ["#3B82F6", "#38BDF8", "#818CF8", "#2DD4BF", "#F59E0B", "#94A3B8"],
        "nuvem_fundo": "#151F35",
        "nuvem_cores": ["#60A5FA", "#38BDF8", "#818CF8", "#2DD4BF", "#F59E0B"],
        "heat_cmap": "YlGnBu",
    },
}

_modo_escuro = False


def set_dark_mode(valor: bool):
    """Ativa/desativa o tema escuro para as próximas figuras geradas."""
    global _modo_escuro
    _modo_escuro = bool(valor)


def dark_mode_ativo() -> bool:
    return _modo_escuro


def cor(nome: str):
    """Cor da paleta ativa."""
    return TEMAS["escuro" if _modo_escuro else "claro"][nome]


# ------------------------------------------------------------------ helpers
def _novo_fig(figsize):
    fig, ax = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor(cor("card"))
    ax.set_facecolor(cor("card"))
    return fig, ax


def _estilizar_ax(ax, titulo, xlabel=None, ylabel=None, grid_axis=None):
    ax.set_title(titulo, fontsize=12.0, fontweight="bold", color=cor("texto"), pad=12, loc="left")
    if xlabel:
        ax.set_xlabel(xlabel, color=cor("texto_suave"), fontsize=9.2, labelpad=6)
    if ylabel:
        ax.set_ylabel(ylabel, color=cor("texto_suave"), fontsize=9.2, labelpad=6)
    ax.tick_params(colors=cor("texto_suave"), labelsize=8.6, length=0, pad=5)
    for spine in ax.spines.values():
        spine.set_color(cor("grade"))
        spine.set_linewidth(0.8)
    ax.spines[["top", "right"]].set_visible(False)
    if grid_axis:
        ax.grid(axis=grid_axis, linestyle="-", linewidth=0.65,
                alpha=0.55, color=cor("grade"))
        ax.set_axisbelow(True)


def _fig_to_base64(fig) -> str:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=120, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _barh(names: list, values: list, title: str, color=None, highlight_top: bool = False):
    if color is None:
        cores = [cor("primaria")] * len(names)
    elif isinstance(color, list):
        cores = color
    else:
        cores = [color] * len(names)
    if highlight_top and cores:
        cores = [cor("amber")] + [c for c in cores[1:]]
    fig, ax = _novo_fig((8.2, max(2.8, 0.42 * len(names) + 1.0)))
    bars = ax.barh(names[::-1], values[::-1], color=cores[::-1], height=0.66)
    if any(values):
        ax.bar_label(bars, padding=4, fontsize=8.8, fontweight="bold", color=cor("texto"))
    ax.margins(x=0.18)
    _estilizar_ax(ax, title, xlabel="Quantidade", grid_axis="x")
    return fig


def _termos_frequentes(refs: list, incluir_resumo: bool = False):
    """Termos de keywords do arquivo ou extraídos dos títulos (e opcionalmente resumos)."""
    counts = Counter()
    has_keywords = any(r.keywords for r in refs)
    for r in refs:
        if has_keywords and r.keywords:
            counts.update(k.lower() for k in r.keywords if k.strip())
        else:
            for word in re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower()):
                if word not in STOPWORDS:
                    counts[word] += 1
        if incluir_resumo and getattr(r, "abstract", ""):
            for word in re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.abstract.lower()):
                if word not in STOPWORDS:
                    counts[word] += 1
    return counts, has_keywords


def get_word_frequencies(refs: list, incluir_resumo: bool = False,
                         limit: int | None = None) -> list[tuple[str, int]]:
    """Retorna [(palavra, numero_de_aparicoes)] ordenado da maior para a menor frequência."""
    counts, _has_kw = _termos_frequentes(refs, incluir_resumo=incluir_resumo)
    return counts.most_common(limit) if limit else counts.most_common()


# ----------------------------------------------------------- gráficos principais
def chart_publications_per_year(refs: list, n: int | None = None, log_scale: bool = False,
                                incluir_resumo: bool = False):
    years = [r.year for r in refs if r.year]
    if not years:
        return None
    ordered = sorted(Counter(years).items())
    if n and len(ordered) > n:
        ordered = ordered[-n:]
    cnt = len(ordered)
    vals = [c for _, c in ordered]
    pico = max(vals) if vals else 0
    cores = [cor("amber") if (c == pico and cnt > 1) else cor("primaria") for c in vals]
    fig, ax = _novo_fig((max(8.0, 0.58 * cnt + 2), 3.9))
    x = list(range(cnt))
    bars = ax.bar(x, vals, color=cores, width=0.66)
    ax.bar_label(bars, padding=3, fontsize=8.8, fontweight="bold", color=cor("texto"))
    ax.margins(y=0.18)
    ax.set_xticks(x)
    labels = [str(y) for y, _ in ordered]
    if cnt > 6:
        ax.set_xticklabels(labels, rotation=42, ha="right", fontsize=8.8)
    else:
        ax.set_xticklabels(labels)
    _estilizar_ax(ax, "Publicações por ano", ylabel="Nº de publicações", grid_axis="y")
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    total = sum(vals) or 1
    fig._sv_meta = {
        "kind": "bar_v",
        "filter_key": "ano",
        "labels": [y for y, _ in ordered],
        "display_labels": labels,
        "values": vals,
        "total": total,
        "bars": list(bars),
    }
    return fig


def chart_top_authors(refs: list, n: int = 10, log_scale: bool = False,
                      incluir_resumo: bool = False):
    counts = Counter(a for r in refs for a in r.authors)
    if not counts:
        return None
    top = counts.most_common(n)
    names = [a for a, _ in top]
    vals = [c for _, c in top]
    fig = _barh(names, vals, f"Top {len(top)} autores", color=cor("primaria"), highlight_top=False)
    bars = list(fig.axes[0].containers[0]) if fig.axes[0].containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "autor",
        "labels": names[::-1],
        "display_labels": names[::-1],
        "values": vals[::-1],
        "total": len(refs) or 1,
        "bars": bars,
        "unit": "artigo(s)",
    }
    return fig


def chart_keywords(refs: list, n: int = 15, log_scale: bool = False,
                   incluir_resumo: bool = False):
    counts, has_keywords = _termos_frequentes(refs, incluir_resumo=incluir_resumo)
    top = counts.most_common(n)
    if not top:
        return None
    names = [t for t, _ in top]
    vals = [c for _, c in top]
    sufixo = "" if has_keywords else " (títulos)"
    if incluir_resumo:
        sufixo = " (incl. resumos)"
    fig = _barh(names, vals, f"Termos frequentes{sufixo}", color=cor("secundaria"))
    bars = list(fig.axes[0].containers[0]) if fig.axes[0].containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "palavra_chave",
        "labels": names[::-1],
        "display_labels": names[::-1],
        "values": vals[::-1],
        "total": sum(counts.values()) or 1,
        "bars": bars,
        "unit": "ocorrência(s)",
    }
    return fig


def chart_nuvem_palavras(refs: list, n: int | None = None, log_scale: bool = False,
                         incluir_resumo: bool = False):
    """Nuvem de palavras a partir das keywords ou dos títulos/resumos."""
    try:
        from wordcloud import WordCloud
    except ImportError:
        return None
    counts, has_keywords = _termos_frequentes(refs, incluir_resumo=incluir_resumo)
    if not counts:
        return None
    if n:
        counts = Counter(dict(counts.most_common(n * 4)))
    paleta = cor("nuvem_cores")

    def color_func(word, font_size, position, orientation, font_path, random_state):
        return paleta[zlib.crc32(word.encode("utf-8")) % len(paleta)]

    wc = WordCloud(width=1000, height=460, background_color=cor("nuvem_fundo"),
                   color_func=color_func, collocations=False, min_font_size=10,
                   prefer_horizontal=1.0, random_state=42)
    wc.generate_from_frequencies(counts)
    fig, ax = _novo_fig((9.4, 4.4))
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    sufixo = " (incl. resumos)" if incluir_resumo else ("" if has_keywords else " (títulos)")
    ax.set_title(f"Nuvem de palavras{sufixo}",
                 fontsize=12.5, fontweight="bold", color=cor("texto"), pad=10)
    return fig


def chart_top_venues(refs: list, n: int = 10, log_scale: bool = False,
                     incluir_resumo: bool = False):
    counts = Counter(r.venue for r in refs if r.venue)
    if not counts:
        return None
    top = counts.most_common(n)
    names = [v for v, _ in top]
    vals = [c for _, c in top]
    serie = cor("serie")
    cores = [serie[i % len(serie)] for i in range(len(top))]
    fig = _barh(names, vals, f"Periódicos e eventos (top {len(top)})", color=cores)
    bars = list(fig.axes[0].containers[0]) if fig.axes[0].containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "venue",
        "labels": names[::-1],
        "display_labels": names[::-1],
        "values": vals[::-1],
        "total": len(refs) or 1,
        "bars": bars,
        "unit": "artigo(s)",
    }
    return fig


def chart_top_cited(refs: list, n: int = 10, log_scale: bool = False,
                    incluir_resumo: bool = False):
    cited = [r for r in refs if r.citations]
    if not cited:
        return None
    cited.sort(key=lambda r: r.citations or 0, reverse=True)
    top = cited[:n]
    labels = [(r.title[:44] + "…") if len(r.title) > 44 else r.title for r in top]
    vals = [r.citations for r in top]
    fig = _barh(labels, vals, "Mais citadas", color=cor("destaque"), highlight_top=True)
    ax = fig.axes[0]
    if log_scale and max(vals) > 0:
        ax.set_xscale("log")
        ax.set_xlabel("Citações (escala log)", color=cor("texto_suave"), fontsize=9.5)
    bars = list(ax.containers[0]) if ax.containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "ref",
        "refs": top[::-1],
        "labels": [r.title for r in top[::-1]],
        "display_labels": labels[::-1],
        "values": vals[::-1],
        "total": sum(vals) or 1,
        "bars": bars,
        "unit": "citações",
    }
    return fig


def chart_coauthorship_network(refs: list, max_authors: int = 15, n: int | None = None,
                               log_scale: bool = False, incluir_resumo: bool = False):
    """Rede de coautoria estática (PNG/HTML)."""
    limit = n or max_authors
    counts = Counter(a for r in refs for a in r.authors)
    if len(counts) < 2:
        return None
    top = [a for a, _ in counts.most_common(limit)]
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
    destaque_autor = max(graph.nodes, key=lambda nd: metrica[nd])
    serie_base = [cor("primaria"), cor("destaque"), cor("secundaria"), cor("teal")]

    if cit_autor:
        max_cit = max(cit_autor.values()) or 1
        sizes = [720 + 2300 * (cit_autor[nd] / max_cit) for nd in graph.nodes]
        legenda = "tamanho proporcional a citações"
    else:
        sizes = [620 + 360 * counts[nd] for nd in graph.nodes]
        legenda = "tamanho proporcional a publicações"

    node_colors = [
        cor("amber") if nd == destaque_autor else serie_base[idx % len(serie_base)]
        for idx, nd in enumerate(graph.nodes)
    ]
    larguras = [2.0 + 1.5 * graph[u][v]["weight"] for u, v in graph.edges]

    fig, ax = _novo_fig((8.8, 5.8))
    nx.draw_networkx_edges(graph, pos, ax=ax, edge_color=cor("arestas"),
                           width=larguras, alpha=0.6)
    nx.draw_networkx_nodes(
        graph, pos, nodelist=[destaque_autor], ax=ax,
        node_size=[sizes[list(graph.nodes).index(destaque_autor)] * 1.42],
        node_color="none", edgecolors=cor("anel_amber"), linewidths=2.6, alpha=0.65,
    )
    nx.draw_networkx_nodes(graph, pos, ax=ax, node_size=sizes,
                           node_color=node_colors, edgecolors=cor("borda_no"),
                           linewidths=1.8)
    for author in graph.nodes:
        label = author.split()[-1]
        if len(label) > 12:
            label = label[:11] + "…"
        px, py = pos[author]
        cor_lbl = "#0F172A" if (author == destaque_autor and dark_mode_ativo()) else "#FFFFFF"
        fsize = 7.5 if len(label) > 7 else 8.5
        ax.text(px, py, label, fontsize=fsize, fontweight="bold",
                color=cor_lbl, ha="center", va="center", zorder=5)

    ax.set_title(f"Rede de coautoria ({legenda} · âmbar = maior impacto)",
                 fontsize=11.8, fontweight="bold", color=cor("texto"), pad=10)
    ax.axis("off")
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    mx = (max(xs) - min(xs)) * 0.2 + 0.16
    my = (max(ys) - min(ys)) * 0.2 + 0.16
    ax.set_xlim(min(xs) - mx, max(xs) + mx)
    ax.set_ylim(min(ys) - my, max(ys) + my)
    return fig


# ----------------------------------------------------------- gráficos avançados
def chart_citations_vs_year(refs: list, n: int | None = None, log_scale: bool = False,
                            incluir_resumo: bool = False):
    """Dispersão de bolhas Citações x Ano (identifica clássicos e recentes virais)."""
    valid = [r for r in refs if r.year is not None and r.citations is not None]
    if not valid:
        return None
    xs = [r.year for r in valid]
    ys = [r.citations for r in valid]
    max_cit = max(ys) or 1
    sizes = [70 + 520 * math.sqrt(c / max_cit) for c in ys]
    median_year = float(np.median(xs))
    median_cit = float(np.median(ys))

    colors = []
    for r in valid:
        if r.citations >= median_cit and r.year <= median_year:
            colors.append(cor("amber"))      # clássico de alto impacto
        elif r.citations >= median_cit and r.year > median_year:
            colors.append(cor("destaque"))   # recente de alto impacto
        else:
            colors.append(cor("primaria"))

    fig, ax = _novo_fig((8.6, 4.6))
    sc = ax.scatter(xs, ys, s=sizes, c=colors, alpha=0.80,
                    edgecolors=cor("borda_no"), linewidths=1.2)
    # Linhas guia discretas nas medianas
    ax.axvline(median_year, linestyle="--", linewidth=0.9, color=cor("grade"), alpha=0.9)
    ax.axhline(median_cit, linestyle="--", linewidth=0.9, color=cor("grade"), alpha=0.9)

    # Anotar os top 3 artigos mais citados (evitando cortar na borda direita)
    for r in sorted(valid, key=lambda x: x.citations, reverse=True)[:3]:
        lbl = (r.title[:28] + "…") if len(r.title) > 28 else r.title
        na_direita = r.year > median_year
        ax.annotate(lbl, (r.year, r.citations),
                    xytext=(-8 if na_direita else 8, 7),
                    ha="right" if na_direita else "left",
                    textcoords="offset points", fontsize=7.8,
                    color=cor("texto"), fontweight="bold")
    ax.margins(x=0.14, y=0.14)

    if log_scale:
        ax.set_yscale("symlog", linthresh=1)
        ylabel = "Citações (escala log)"
    else:
        ylabel = "Citações"
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    _estilizar_ax(ax, "Dispersão Citações × Ano (âmbar = clássico · ciano = recente em alta)",
                  xlabel="Ano de publicação", ylabel=ylabel, grid_axis="y")
    fig._sv_meta = {
        "kind": "scatter",
        "filter_key": "ref",
        "refs": valid,
        "scatter": sc,
        "xs": xs,
        "ys": ys,
    }
    return fig


def chart_topic_evolution(refs: list, n: int = 6, log_scale: bool = False,
                          incluir_resumo: bool = False):
    """Evolução temporal (área empilhada) dos principais termos/palavras-chave."""
    dated = [r for r in refs if r.year]
    if len(set(r.year for r in dated)) < 2:
        return None
    limit = min(max(n or 6, 3), 8)
    counts, has_kw = _termos_frequentes(dated, incluir_resumo=incluir_resumo)
    top_terms = [t for t, _ in counts.most_common(limit)]
    if not top_terms:
        return None
    years = sorted({r.year for r in dated})
    series_map = {t: [0] * len(years) for t in top_terms}
    y_index = {y: i for i, y in enumerate(years)}

    for r in dated:
        yi = y_index[r.year]
        if has_kw and r.keywords:
            bag = {k.lower() for k in r.keywords}
        else:
            bag = set(re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower()))
        if incluir_resumo and r.abstract:
            bag |= set(re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.abstract.lower()))
        for t in top_terms:
            if t in bag:
                series_map[t][yi] += 1

    matrix = [series_map[t] for t in top_terms]
    if sum(sum(row) for row in matrix) == 0:
        return None

    serie_cor = cor("serie")
    cores = [serie_cor[i % len(serie_cor)] for i in range(len(top_terms))]
    fig, ax = _novo_fig((8.6, 4.4))
    ax.stackplot(years, *matrix, labels=top_terms, colors=cores, alpha=0.82,
                 edgecolor=cor("card"), linewidth=0.8)
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.legend(loc="upper left", frameon=True, facecolor=cor("card"),
              edgecolor=cor("grade"), labelcolor=cor("texto"), fontsize=8.3, ncol=2)
    _estilizar_ax(ax, "Evolução temática por ano", xlabel="Ano",
                  ylabel="Nº de artigos com o termo", grid_axis="y")
    return fig


def chart_author_heatmap(refs: list, n: int = 10, log_scale: bool = False,
                         incluir_resumo: bool = False):
    """Heatmap Autor × Ano mostrando intensidade e continuidade produtiva."""
    dated = [r for r in refs if r.year and r.authors]
    if not dated:
        return None
    years = sorted({r.year for r in dated})
    if len(years) < 2:
        return None
    author_counts = Counter(a for r in dated for a in r.authors)
    top_authors = [a for a, _ in author_counts.most_common(n or 10)]
    if not top_authors:
        return None
    grid = np.zeros((len(top_authors), len(years)), dtype=int)
    a_idx = {a: i for i, a in enumerate(top_authors)}
    y_idx = {y: j for j, y in enumerate(years)}
    for r in dated:
        j = y_idx[r.year]
        for a in r.authors:
            if a in a_idx:
                grid[a_idx[a], j] += 1

    fig, ax = _novo_fig((max(8.0, 0.58 * len(years) + 3.2), max(3.4, 0.42 * len(top_authors) + 1.4)))
    cmap = cor("heat_cmap")
    im = ax.imshow(grid, aspect="auto", cmap=cmap)
    ax.set_xticks(range(len(years)))
    ax.set_xticklabels([str(y) for y in years], rotation=40 if len(years) > 8 else 0,
                       ha="right" if len(years) > 8 else "center", fontsize=8.5)
    ax.set_yticks(range(len(top_authors)))
    short_names = [(a[:24] + "…") if len(a) > 24 else a for a in top_authors]
    ax.set_yticklabels(short_names, fontsize=8.6)
    vmax = int(grid.max()) or 1
    for i in range(len(top_authors)):
        for j in range(len(years)):
            v = int(grid[i, j])
            if v > 0:
                if dark_mode_ativo():
                    txt_col = "#FFFFFF" if v >= vmax * 0.45 else "#0F172A"
                else:
                    txt_col = "#FFFFFF" if v >= vmax * 0.55 else cor("texto")
                ax.text(j, i, str(v), ha="center", va="center",
                        fontsize=8.2, fontweight="bold", color=txt_col)
    cbar = fig.colorbar(im, ax=ax, shrink=0.82, pad=0.02)
    cbar.ax.tick_params(colors=cor("texto_suave"), labelsize=8)
    cbar.set_label("Publicações", color=cor("texto_suave"), fontsize=8.5)
    _estilizar_ax(ax, "Heatmap de produtividade (Autor × Ano)")
    fig._sv_meta = {
        "kind": "heatmap",
        "authors": top_authors,
        "years": years,
        "grid": grid,
    }
    return fig


def chart_bradford(refs: list, n: int | None = None, log_scale: bool = False,
                   incluir_resumo: bool = False):
    """Lei de Bradford: concentração acumulada de artigos por periódico."""
    counts = Counter(r.venue for r in refs if r.venue)
    if len(counts) < 3:
        return None
    ordered = counts.most_common()
    ranks = list(range(1, len(ordered) + 1))
    cum = np.cumsum([c for _, c in ordered])
    total = int(cum[-1])
    z1 = total / 3.0
    z2 = 2 * total / 3.0

    fig, ax = _novo_fig((8.4, 4.3))
    ax.plot(ranks, cum, marker="o", color=cor("primaria"), linewidth=2.2,
            markersize=5.5, label="Artigos acumulados")
    ax.set_xscale("log")
    if len(ranks) <= 12:
        ax.set_xticks(ranks)
        ax.get_xaxis().set_major_formatter(plt.ScalarFormatter())
        ax.xaxis.set_minor_formatter(plt.NullFormatter())
    ax.axhline(z1, linestyle="--", color=cor("amber"), linewidth=1.1, label="Limite Zona 1 (núcleo)")
    ax.axhline(z2, linestyle="--", color=cor("teal"), linewidth=1.1, label="Limite Zona 2")
    ax.fill_between(ranks, 0, np.minimum(cum, z1), color=cor("amber"), alpha=0.10)
    ax.legend(loc="lower right", frameon=True, facecolor=cor("card"),
              edgecolor=cor("grade"), labelcolor=cor("texto"), fontsize=8.3)
    _estilizar_ax(ax, "Lei de Bradford (núcleo de periódicos/eventos)",
                  xlabel="Ranking de veículos (escala log)",
                  ylabel="Publicações acumuladas", grid_axis="y")
    return fig


def chart_lotka(refs: list, n: int | None = None, log_scale: bool = False,
                incluir_resumo: bool = False):
    """Lei de Lotka: número de autores por quantidade de publicações vs 1/n²."""
    author_pubs = Counter(a for r in refs for a in r.authors)
    if len(author_pubs) < 3:
        return None
    dist = Counter(author_pubs.values())
    xs = sorted(dist.keys())
    obs = [dist[x] for x in xs]
    c1 = dist.get(1, max(obs))
    theo = [c1 / (x ** 2) for x in xs]

    fig, ax = _novo_fig((8.2, 4.2))
    width = 0.52
    ax.bar([str(x) for x in xs], obs, width=width, color=cor("primaria"),
           alpha=0.88, label="Observado")
    ax.plot([str(x) for x in xs], theo, marker="o", color=cor("amber"),
            linewidth=2.0, markersize=6, label="Teórico (Lotka: C/n²)")
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.legend(frameon=True, facecolor=cor("card"),
              edgecolor=cor("grade"), labelcolor=cor("texto"), fontsize=8.5)
    _estilizar_ax(ax, "Lei de Lotka (produtividade de autores)",
                  xlabel="Publicações por autor (n)",
                  ylabel="Nº de autores", grid_axis="y")
    return fig


def chart_keyword_cooccurrence(refs: list, n: int = 16, log_scale: bool = False,
                               incluir_resumo: bool = False):
    """Rede estática de coocorrência de palavras-chave."""
    term_freq = Counter()
    pair_freq = Counter()
    has_kw = any(r.keywords for r in refs)
    for r in refs:
        if has_kw and r.keywords:
            bag = sorted({k.lower().strip() for k in r.keywords if k.strip()})
        else:
            bag = sorted({w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower())
                          if w not in STOPWORDS})[:8]
        term_freq.update(bag)
        for i in range(len(bag)):
            for j in range(i + 1, len(bag)):
                pair_freq[(bag[i], bag[j])] += 1

    if len(term_freq) < 3 or not pair_freq:
        return None
    top_terms = {t for t, _ in term_freq.most_common(n or 16)}
    graph = nx.Graph()
    for (u, v), w in pair_freq.items():
        if u in top_terms and v in top_terms:
            graph.add_edge(u, v, weight=w)
    if graph.number_of_edges() == 0:
        return None

    # Layout com espaçamento generoso mesmo quando há componentes desconexos
    comps = list(nx.connected_components(graph))
    pos = {}
    if len(comps) > 1:
        cols = math.ceil(math.sqrt(len(comps)))
        for idx, comp in enumerate(sorted(comps, key=len, reverse=True)):
            sub = graph.subgraph(comp)
            local = nx.spring_layout(sub, seed=42, k=1.8, iterations=220) if len(comp) > 1 else {next(iter(comp)): (0.0, 0.0)}
            cx = (idx % cols) * 3.1
            cy = -(idx // cols) * 2.7
            for nd, (lx, ly) in local.items():
                pos[nd] = (cx + lx * 0.95, cy + ly * 0.95)
    else:
        pos = nx.spring_layout(graph, seed=42, k=2.1, iterations=220)

    max_f = max(term_freq[nd] for nd in graph.nodes) or 1
    sizes = [240 + 780 * (term_freq[nd] / max_f) for nd in graph.nodes]
    serie = [cor("primaria"), cor("destaque"), cor("secundaria"), cor("teal"), cor("amber")]
    colors = [serie[i % len(serie)] for i in range(len(graph.nodes))]
    widths = [1.0 + 1.2 * graph[u][v]["weight"] for u, v in graph.edges]

    fig, ax = _novo_fig((9.2, 5.6))
    nx.draw_networkx_edges(graph, pos, ax=ax, edge_color=cor("arestas"), width=widths, alpha=0.55)
    nx.draw_networkx_nodes(graph, pos, ax=ax, node_size=sizes, node_color=colors,
                           edgecolors=cor("borda_no"), linewidths=1.5)
    for nd in graph.nodes:
        px, py = pos[nd]
        ax.text(px, py + 0.14, nd[:15], fontsize=7.8, fontweight="bold",
                color=cor("texto"), ha="center", va="bottom",
                bbox=dict(boxstyle="round,pad=0.16", facecolor=cor("card"),
                          edgecolor="none", alpha=0.82))
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    pad_x = max((max(xs) - min(xs)) * 0.16, 0.55)
    pad_y = max((max(ys) - min(ys)) * 0.20, 0.55)
    ax.set_xlim(min(xs) - pad_x, max(xs) + pad_x)
    ax.set_ylim(min(ys) - pad_y, max(ys) + pad_y)
    ax.set_title("Coocorrência de palavras-chave", fontsize=12.2,
                 fontweight="bold", color=cor("texto"), pad=10)
    ax.axis("off")
    return fig


def chart_wordcloud_compare(refs: list, n: int | None = None, log_scale: bool = False,
                            incluir_resumo: bool = False):
    """Nuvem comparativa: primeira metade vs segunda metade do período."""
    try:
        from wordcloud import WordCloud
    except ImportError:
        return None
    dated = [r for r in refs if r.year]
    years = sorted({r.year for r in dated})
    if len(years) < 2:
        return None
    mid = years[len(years) // 2]
    g1 = [r for r in dated if r.year < mid]
    g2 = [r for r in dated if r.year >= mid]
    if not g1 or not g2:
        return None
    c1, _ = _termos_frequentes(g1, incluir_resumo=incluir_resumo)
    c2, _ = _termos_frequentes(g2, incluir_resumo=incluir_resumo)
    if not c1 or not c2:
        return None

    paleta1 = [cor("primaria"), cor("secundaria"), cor("arestas")]
    paleta2 = [cor("amber"), cor("destaque"), cor("teal")]

    def mk_cf(pal):
        return lambda word, *args, **kwargs: pal[zlib.crc32(word.encode("utf-8")) % len(pal)]

    wc1 = WordCloud(width=520, height=340, background_color=cor("nuvem_fundo"),
                    color_func=mk_cf(paleta1), collocations=False, random_state=42)
    wc2 = WordCloud(width=520, height=340, background_color=cor("nuvem_fundo"),
                    color_func=mk_cf(paleta2), collocations=False, random_state=42)
    wc1.generate_from_frequencies(c1)
    wc2.generate_from_frequencies(c2)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.2))
    fig.patch.set_facecolor(cor("card"))
    for ax, wc, tit in (
        (ax1, wc1, f"Período inicial ({min(r.year for r in g1)}–{max(r.year for r in g1)})"),
        (ax2, wc2, f"Período recente ({min(r.year for r in g2)}–{max(r.year for r in g2)})"),
    ):
        ax.set_facecolor(cor("card"))
        ax.imshow(wc, interpolation="bilinear")
        ax.axis("off")
        ax.set_title(tit, fontsize=11.5, fontweight="bold", color=cor("texto"), pad=8)
    fig.suptitle("Nuvem comparativa entre períodos", fontsize=12.8,
                 fontweight="bold", color=cor("texto"), y=1.02)
    plt.tight_layout()
    return fig


# ----------------------------------------------------------- gráficos de citações
def chart_most_cited_authors(refs: list, n: int = 10, log_scale: bool = False,
                             incluir_resumo: bool = False):
    """Soma de citações por autor (top N)."""
    cit_autor = Counter()
    for r in refs:
        if r.citations:
            for a in r.authors:
                cit_autor[a] += r.citations
    if not cit_autor:
        return None
    top = cit_autor.most_common(n or 10)
    names = [a for a, _ in top]
    vals = [c for _, c in top]
    fig = _barh(names, vals, f"Autores mais citados (top {len(top)})",
                color=cor("primaria"), highlight_top=True)
    ax = fig.axes[0]
    if log_scale and max(vals) > 0:
        ax.set_xscale("log")
        ax.set_xlabel("Citações (escala log)", color=cor("texto_suave"), fontsize=9.5)
    else:
        ax.set_xlabel("Citações acumuladas", color=cor("texto_suave"), fontsize=9.5)
    bars = list(ax.containers[0]) if ax.containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "autor",
        "labels": names[::-1],
        "display_labels": names[::-1],
        "values": vals[::-1],
        "total": sum(cit_autor.values()) or 1,
        "bars": bars,
        "unit": "citações",
    }
    return fig


def chart_citations_per_year(refs: list, n: int | None = None, log_scale: bool = False,
                             incluir_resumo: bool = False):
    """Total de citações acumuladas por ano de publicação."""
    by_year = Counter()
    has_any = False
    for r in refs:
        if r.year and r.citations is not None:
            by_year[r.year] += r.citations
            has_any = True
    if not has_any or sum(by_year.values()) == 0:
        return None
    ordered = sorted(by_year.items())
    if n and len(ordered) > n:
        ordered = ordered[-n:]
    cnt = len(ordered)
    vals = [c for _, c in ordered]
    pico = max(vals) if vals else 0
    cores = [cor("amber") if (c == pico and cnt > 1) else cor("destaque") for c in vals]
    fig, ax = _novo_fig((max(8.0, 0.58 * cnt + 2), 3.9))
    x = list(range(cnt))
    bars = ax.bar(x, vals, color=cores, width=0.66)
    ax.bar_label(bars, padding=3, fontsize=8.6, fontweight="bold", color=cor("texto"))
    ax.margins(y=0.18)
    ax.set_xticks(x)
    labels = [str(y) for y, _ in ordered]
    if cnt > 6:
        ax.set_xticklabels(labels, rotation=42, ha="right", fontsize=8.8)
    else:
        ax.set_xticklabels(labels)
    if log_scale and max(vals) > 0:
        ax.set_yscale("symlog", linthresh=1)
        ylabel = "Citações (escala log)"
    else:
        ylabel = "Total de citações"
    _estilizar_ax(ax, "Citações por ano de publicação", ylabel=ylabel, grid_axis="y")
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    fig._sv_meta = {
        "kind": "bar_v",
        "filter_key": "ano",
        "labels": [y for y, _ in ordered],
        "display_labels": labels,
        "values": vals,
        "total": sum(vals) or 1,
        "bars": list(bars),
        "unit": "citações",
    }
    return fig


def chart_citations_by_country(refs: list, n: int = 12, log_scale: bool = False,
                               incluir_resumo: bool = False):
    """Total de citações por país identificado (a partir de país/instituição)."""
    agg, identified, total_refs = aggregate_citations_by_country(refs)
    if not agg:
        return None
    ordered = sorted(agg.values(), key=lambda x: x["citations"], reverse=True)
    if not any(x["citations"] > 0 for x in ordered):
        return None
    top = ordered[: (n or 12)]
    names = [e["name"] for e in top]
    vals = [e["citations"] for e in top]
    fig = _barh(names, vals, f"Citações por país ({identified} de {total_refs} com país)",
                color=cor("teal"), highlight_top=True)
    ax = fig.axes[0]
    if log_scale and max(vals) > 0:
        ax.set_xscale("log")
        ax.set_xlabel("Citações (escala log)", color=cor("texto_suave"), fontsize=9.5)
    else:
        ax.set_xlabel("Citações acumuladas", color=cor("texto_suave"), fontsize=9.5)
    bars = list(ax.containers[0]) if ax.containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "ref",
        "refs": [e["top_ref"] for e in top[::-1]],
        "labels": [
            f"{e['name']} ({e['papers']} trab. · topo: {e['top_title'][:34]})"
            for e in top[::-1]
        ],
        "display_labels": names[::-1],
        "values": vals[::-1],
        "total": sum(e["citations"] for e in ordered) or 1,
        "bars": bars,
        "unit": "citações",
    }
    return fig


def chart_citations_world_map(refs: list, n: int | None = None, log_scale: bool = False,
                              incluir_resumo: bool = False):
    """Mapa-múndi coroplético na projeção Equal Earth (Terra Igual) por citações."""
    agg, identified, total_refs = aggregate_citations_by_country(refs)
    if not agg or not any(e["citations"] > 0 for e in agg.values()):
        return None

    world = load_world_countries()
    vmax = max(e["citations"] for e in agg.values()) or 1
    cmap_name = "YlGnBu" if dark_mode_ativo() else "YlOrRd"
    cmap_base = matplotlib.colormaps[cmap_name]
    # Trunca o início quase branco para manter contraste visível mesmo com poucas citações
    cmap = matplotlib.colors.ListedColormap(cmap_base(np.linspace(0.18, 1.0, 256)))
    norm = PowerNorm(gamma=0.6, vmin=0, vmax=vmax) if not log_scale else Normalize(vmin=0, vmax=math.log1p(vmax))

    ocean_bg = "#0F1B30" if dark_mode_ativo() else "#EBF2FA"
    land_empty = "#1E293B" if dark_mode_ativo() else "#E2E8F0"
    border_col = "#334155" if dark_mode_ativo() else "#94A3B8"
    grat_col = "#1E3352" if dark_mode_ativo() else "#CBD5E1"

    fig, ax = _novo_fig((10.0, 5.3))
    # Silhueta do globo Equal Earth
    ox, oy = equal_earth_outline(steps=90)
    globe = MplPolygon(list(zip(ox, oy)), closed=True, facecolor=ocean_bg,
                       edgecolor=border_col, linewidth=1.0, zorder=0)
    ax.add_patch(globe)

    # Grade sutil de meridianos e paralelos
    for lat in (-60, -30, 0, 30, 60):
        pts = [equal_earth_project(lon, lat) for lon in range(-180, 181, 4)]
        ax.plot([p[0] for p in pts], [p[1] for p in pts],
                color=grat_col, linewidth=0.45, alpha=0.65, zorder=1)
    for lon in (-120, -60, 0, 60, 120):
        pts = [equal_earth_project(lon, lat) for lat in range(-90, 91, 4)]
        ax.plot([p[0] for p in pts], [p[1] for p in pts],
                color=grat_col, linewidth=0.45, alpha=0.65, zorder=1)

    poly_meta = []  # lista para hit-testing interativo (ring projetado + iso3)
    patches = []
    facecolors = []
    edgecolors = []
    for c in world:
        iso3 = c["iso3"]
        entry = agg.get(iso3)
        cits = entry["citations"] if entry else 0
        if cits > 0:
            val_norm = math.log1p(cits) if log_scale else cits
            t = max(0.0, min(1.0, float(norm(val_norm))))
            fc = cmap(t)
            ec = "#F8FAFC" if dark_mode_ativo() else "#475569"
        else:
            fc = land_empty
            ec = border_col

        for ring in c["rings"]:
            proj = [equal_earth_project(lon, lat) for lon, lat in ring]
            patches.append(MplPolygon(proj, closed=True))
            facecolors.append(fc)
            edgecolors.append(ec)
            poly_meta.append((iso3, c["name_pt"], proj, entry))

    col = PatchCollection(patches, facecolors=facecolors, edgecolors=edgecolors,
                          linewidths=0.45, zorder=2)
    ax.add_collection(col)

    ax.set_xlim(min(ox) * 1.03, max(ox) * 1.03)
    ax.set_ylim(min(oy) * 1.05, max(oy) * 1.05)
    ax.set_aspect("equal")
    ax.axis("off")

    sm_norm = PowerNorm(gamma=0.6, vmin=0, vmax=vmax) if not log_scale else Normalize(vmin=0, vmax=vmax)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=sm_norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.046,
                        pad=0.03, shrink=0.52, aspect=28)
    cbar.ax.tick_params(colors=cor("texto_suave"), labelsize=8.2)
    cbar.outline.set_edgecolor(cor("grade"))
    cbar.set_label(
        "Citações acumuladas por país" + (" (escala log)" if log_scale else ""),
        color=cor("texto_suave"), fontsize=8.8
    )

    ax.set_title(
        f"Mapa de citações por país · Equal Earth ({identified} de {total_refs} com país)",
        fontsize=12.2, fontweight="bold", color=cor("texto"), pad=10
    )
    total_cit = sum(e["citations"] for e in agg.values()) or 1
    fig._sv_meta = {
        "kind": "world_map",
        "polygons": poly_meta,
        "total": total_cit,
    }
    return fig


def chart_most_cited_terms(refs: list, n: int = 15, log_scale: bool = False,
                           incluir_resumo: bool = False):
    """Termos/palavras-chave somando as citações dos trabalhos onde ocorrem."""
    has_keywords = any(r.keywords for r in refs)
    term_cit = Counter()
    for r in refs:
        if not r.citations:
            continue
        if has_keywords and r.keywords:
            bag = {k.lower().strip() for k in r.keywords if k.strip()}
        else:
            bag = {w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower())
                   if w not in STOPWORDS}
        if incluir_resumo and getattr(r, "abstract", ""):
            bag |= {w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.abstract.lower())
                    if w not in STOPWORDS}
        for t in bag:
            term_cit[t] += r.citations
    if not term_cit:
        return None
    top = term_cit.most_common(n or 15)
    names = [t for t, _ in top]
    vals = [c for _, c in top]
    sufixo = " (incl. resumos)" if incluir_resumo else ("" if has_keywords else " (títulos)")
    fig = _barh(names, vals, f"Termos mais citados{sufixo}",
                color=cor("secundaria"), highlight_top=True)
    ax = fig.axes[0]
    if log_scale and max(vals) > 0:
        ax.set_xscale("log")
        ax.set_xlabel("Citações (escala log)", color=cor("texto_suave"), fontsize=9.5)
    else:
        ax.set_xlabel("Citações somadas", color=cor("texto_suave"), fontsize=9.5)
    bars = list(ax.containers[0]) if ax.containers else []
    fig._sv_meta = {
        "kind": "bar_h",
        "filter_key": "palavra_chave",
        "labels": names[::-1],
        "display_labels": names[::-1],
        "values": vals[::-1],
        "total": sum(term_cit.values()) or 1,
        "bars": bars,
        "unit": "citações",
    }
    return fig


# (título no relatório, nome do arquivo PNG, builder)
CHART_BUILDERS = [
    ("Publicações por ano", "publicacoes_por_ano", chart_publications_per_year),
    ("Autores mais publicados", "autores_mais_publicados", chart_top_authors),
    ("Termos frequentes", "termos_frequentes", chart_keywords),
    ("Nuvem de palavras", "nuvem_de_palavras", chart_nuvem_palavras),
    ("Periódicos e eventos", "periodicos_e_eventos", chart_top_venues),
]

CITATION_CHART_BUILDERS = [
    ("Mais citadas", "mais_citadas", chart_top_cited),
    ("Autores mais citados", "autores_mais_citados", chart_most_cited_authors),
    ("Citações por ano", "citacoes_por_ano", chart_citations_per_year),
    ("Citações por país", "citacoes_por_pais", chart_citations_by_country),
    ("Mapa de citações por país", "mapa_citacoes_pais", chart_citations_world_map),
    ("Termos mais citados", "termos_mais_citados", chart_most_cited_terms),
]

ADVANCED_CHART_BUILDERS = [
    ("Dispersão Citações × Ano", "citacoes_vs_ano", chart_citations_vs_year),
    ("Evolução temática por ano", "evolucao_tematica", chart_topic_evolution),
    ("Heatmap Autor × Ano", "heatmap_autor_ano", chart_author_heatmap),
    ("Lei de Bradford (periódicos)", "lei_de_bradford", chart_bradford),
    ("Lei de Lotka (produtividade)", "lei_de_lotka", chart_lotka),
    ("Coocorrência de palavras-chave", "coocorrencia_palavras", chart_keyword_cooccurrence),
    ("Nuvem comparativa de períodos", "nuvem_comparativa", chart_wordcloud_compare),
]


def build_charts(refs: list, include_advanced: bool = True) -> dict:
    """Gera gráficos aplicáveis e retorna {título: imagem_base64}."""
    charts = {}
    pool = CHART_BUILDERS + CITATION_CHART_BUILDERS + (ADVANCED_CHART_BUILDERS if include_advanced else [])
    for title, _slug, builder in pool:
        fig = builder(refs)
        if fig is not None:
            charts[title] = _fig_to_base64(fig)
    return charts


def export_charts_png(refs: list, folder: str, include_advanced: bool = True) -> list:
    """Salva cada gráfico aplicável como PNG individual na pasta informada."""
    os.makedirs(folder, exist_ok=True)
    saved = []
    pool = CHART_BUILDERS + CITATION_CHART_BUILDERS + (ADVANCED_CHART_BUILDERS if include_advanced else [])
    for index, (title, slug, builder) in enumerate(pool, start=1):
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

    # Índice h (Hirsch) e índice i10
    sorted_cits = sorted(citations, reverse=True)
    h_index = 0
    for idx, c in enumerate(sorted_cits, start=1):
        if c >= idx:
            h_index = idx
        else:
            break
    i10_index = sum(1 for c in citations if c >= 10)

    # Média de autores e taxa de coautoria
    total_refs = len(refs)
    media_autores = (
        round(sum(len(r.authors) for r in refs) / total_refs, 2) if total_refs else 0.0
    )
    pct_coautoria = (
        round(100.0 * sum(1 for r in refs if len(r.authors) >= 2) / total_refs, 1)
        if total_refs else 0.0
    )

    # CAGR (taxa de crescimento anual composto)
    cagr = None
    if years:
        y_counts = Counter(years)
        y_min, y_max = min(years), max(years)
        span = y_max - y_min
        if span >= 1 and y_counts[y_min] > 0:
            cagr = round(((y_counts[y_max] / y_counts[y_min]) ** (1.0 / span) - 1.0) * 100.0, 1)

    return {
        "total": total_refs,
        "autores": len(authors),
        "periodicos_eventos": len(venues),
        "ano_inicial": min(years) if years else None,
        "ano_final": max(years) if years else None,
        "citacoes_total": sum(citations) if citations else None,
        "media_citacoes": round(sum(citations) / len(citations), 1) if citations else None,
        "h_index": h_index if citations else None,
        "i10_index": i10_index if citations else None,
        "media_autores": media_autores,
        "pct_coautoria": pct_coautoria,
        "cagr": cagr,
    }
