"""Exportação de relatório bibliométrico em PDF multipágina (matplotlib PdfPages).

Sem dependências extras: usa apenas matplotlib (PdfPages) e Pillow/numpy já
presentes no projeto, mantendo compatibilidade total com PyInstaller.

Estrutura:
- Página 1: capa executiva com os 5 indicadores gerais (Referências, Autores,
  Período, Citações, Média cit.) e as 5 métricas avançadas (Índice h, i10,
  Méd. autores, Coautoria e Crescimento/CAGR), além do resumo do recorte.
- Páginas seguintes: 1 gráfico por página com sua respectiva análise
  contextual por IA logo abaixo (criando página de continuação se o texto
  for muito longo, sem nunca cortar conteúdo).
"""
import io
import textwrap
from datetime import datetime

import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch

from . import __version__
from .visualize import (ADVANCED_CHART_BUILDERS, CHART_BUILDERS,
                        CITATION_CHART_BUILDERS, compute_stats,
                        dark_mode_ativo, set_dark_mode)

# A4 paisagem (polegadas)
PAGE_W = 11.69
PAGE_H = 8.27


def _draw_kpi_card(ax, x, y, w, h, label, value, accent, bg="#FFFFFF", border="#DCE3EE"):
    card = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.014",
        facecolor=bg, edgecolor=border, linewidth=1.1, transform=ax.transAxes,
    )
    ax.add_patch(card)
    stripe = FancyBboxPatch(
        (x + 0.004, y + h - 0.012), w - 0.008, 0.010,
        boxstyle="round,pad=0.0,rounding_size=0.004",
        facecolor=accent, edgecolor="none", transform=ax.transAxes,
    )
    ax.add_patch(stripe)
    val_str = str(value)
    if len(val_str) >= 11:
        fsize = 13.5
    elif len(val_str) >= 8:
        fsize = 15.5
    else:
        fsize = 19.5
    ax.text(x + 0.015, y + h * 0.56, val_str, fontsize=fsize, fontweight="bold",
            color=accent, ha="left", va="center", transform=ax.transAxes)
    ax.text(x + 0.015, y + h * 0.22, label.upper(), fontsize=8.5, fontweight="bold",
            color="#475569", ha="left", va="center", transform=ax.transAxes)


def _render_cover_page(pdf: PdfPages, stats: dict, source_name: str,
                       chart_titles: list[str], active_filters: list[str] | None,
                       ai_count: int):
    fig = plt.figure(figsize=(PAGE_W, PAGE_H), facecolor="#F4F6FA")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")

    # Faixa de cabeçalho oficial
    header = FancyBboxPatch(
        (0.0, 0.80), 1.0, 0.20, boxstyle="square,pad=0",
        facecolor="#1D4ED8", edgecolor="none", transform=ax.transAxes,
    )
    ax.add_patch(header)
    accent_bar = FancyBboxPatch(
        (0.0, 0.793), 1.0, 0.007, boxstyle="square,pad=0",
        facecolor="#5B46E8", edgecolor="none", transform=ax.transAxes,
    )
    ax.add_patch(accent_bar)

    ax.text(0.05, 0.915, "Scholar Viz", fontsize=28, fontweight="bold",
            color="#FFFFFF", ha="left", va="center", transform=ax.transAxes)
    ax.text(0.05, 0.858, "Relatório Bibliométrico Completo", fontsize=14,
            color="#DBEAFE", ha="left", va="center", transform=ax.transAxes)
    meta_r = f"Gerado em {datetime.now().strftime('%d/%m/%Y às %H:%M')}\nVersão {__version__}"
    ax.text(0.95, 0.89, meta_r, fontsize=10.5, color="#E0E7FF",
            ha="right", va="center", transform=ax.transAxes)

    if source_name:
        src_txt = source_name if len(source_name) <= 95 else source_name[:92] + "..."
        ax.text(0.05, 0.745, f"Fonte: {src_txt}", fontsize=10.5, fontweight="bold",
                color="#0F172A", ha="left", va="center", transform=ax.transAxes)

    # Linha 1: Indicadores gerais (5 cards)
    ax.text(0.05, 0.695, "Indicadores Gerais", fontsize=12.5, fontweight="bold",
            color="#0F172A", ha="left", va="center", transform=ax.transAxes)

    periodo = f"{stats['ano_inicial']}-{stats['ano_final']}" if stats["ano_inicial"] else "-"
    cit_tot = stats["citacoes_total"] if stats["citacoes_total"] is not None else "-"
    med_cit = stats["media_citacoes"] if stats["media_citacoes"] is not None else "-"

    kpis_1 = [
        ("Referências", stats["total"], "#1D4ED8"),
        ("Autores", stats["autores"], "#0EA5E9"),
        ("Período", periodo, "#5B46E8"),
        ("Citações", cit_tot, "#D97706"),
        ("Média cit.", med_cit, "#0D9488"),
    ]
    cw = 0.164
    gap = 0.020
    x0 = 0.05
    for idx, (lbl, val, acc) in enumerate(kpis_1):
        _draw_kpi_card(ax, x0 + idx * (cw + gap), 0.525, cw, 0.145, lbl, val, acc)

    # Linha 2: Métricas bibliométricas avançadas (5 cards)
    ax.text(0.05, 0.465, "Métricas Bibliométricas", fontsize=12.5, fontweight="bold",
            color="#0F172A", ha="left", va="center", transform=ax.transAxes)

    h_val = stats["h_index"] if stats["h_index"] is not None else "-"
    i10_val = stats["i10_index"] if stats["i10_index"] is not None else "-"
    cagr_val = f"{stats['cagr']:+.1f}%/ano" if stats["cagr"] is not None else "-"
    kpis_2 = [
        ("Índice h", h_val, "#5B46E8"),
        ("i10", i10_val, "#0EA5E9"),
        ("Méd. autores", stats["media_autores"], "#1D4ED8"),
        ("Coautoria", f"{stats['pct_coautoria']}%", "#0D9488"),
        ("Crescimento", cagr_val, "#D97706"),
    ]
    for idx, (lbl, val, acc) in enumerate(kpis_2):
        _draw_kpi_card(ax, x0 + idx * (cw + gap), 0.295, cw, 0.145, lbl, val, acc)

    # Caixa de resumo / sumário
    box = FancyBboxPatch(
        (0.05, 0.068), 0.90, 0.198, boxstyle="round,pad=0.005,rounding_size=0.012",
        facecolor="#FFFFFF", edgecolor="#DCE3EE", linewidth=1.0, transform=ax.transAxes,
    )
    ax.add_patch(box)
    ax.text(0.068, 0.238, "Resumo do relatório", fontsize=11, fontweight="bold",
            color="#0F172A", ha="left", va="center", transform=ax.transAxes)

    filt_txt = ", ".join(active_filters) if active_filters else "Nenhum filtro ativo (biblioteca completa)"
    filt_wrap = textwrap.fill(f"Filtros aplicados: {filt_txt}", width=124)
    ai_line = (
        f"Análises contextuais por IA incluídas: {ai_count} de {len(chart_titles)} gráfico(s)."
        if ai_count > 0 else "Análises por IA: nenhuma incluída neste relatório."
    )
    charts_line = textwrap.fill(
        f"Gráficos gerados ({len(chart_titles)}, um por página): " + "; ".join(chart_titles),
        width=124,
    )
    summary_text = f"{filt_wrap}\n{ai_line}\n{charts_line}"
    ax.text(0.068, 0.205, summary_text, fontsize=8.4, color="#334155",
            ha="left", va="top", linespacing=1.42, transform=ax.transAxes)

    ax.text(0.50, 0.032, "Scholar Viz · Análise bibliométrica e visualização científica",
            fontsize=8.5, color="#64748B", ha="center", va="center", transform=ax.transAxes)

    pdf.savefig(fig, facecolor=fig.get_facecolor())
    plt.close(fig)


def _wrap_paragraphs(text: str, width: int = 128) -> list[str]:
    lines = []
    for para in (text or "").splitlines():
        p = para.strip()
        if not p:
            lines.append("")
            continue
        lines.extend(textwrap.wrap(p, width=width))
    return lines


def _render_chart_page(pdf: PdfPages, idx: int, total_charts: int, title: str,
                       chart_fig, analysis_entry: dict | None, include_ai: bool):
    # Salva o gráfico em PNG de alta resolução em memória para posicionamento preciso
    buf = io.BytesIO()
    chart_fig.savefig(buf, format="png", dpi=180, bbox_inches="tight",
                      facecolor=chart_fig.get_facecolor())
    plt.close(chart_fig)
    buf.seek(0)
    img = mpimg.imread(buf, format="png")

    fig = plt.figure(figsize=(PAGE_W, PAGE_H), facecolor="#FFFFFF")
    bg_ax = fig.add_axes([0, 0, 1, 1])
    bg_ax.axis("off")

    # Cabeçalho discreto da página
    hdr = FancyBboxPatch(
        (0.0, 0.915), 1.0, 0.085, boxstyle="square,pad=0",
        facecolor="#F4F6FA", edgecolor="none", transform=bg_ax.transAxes,
    )
    bg_ax.add_patch(hdr)
    bg_ax.plot([0, 1], [0.915, 0.915], color="#DCE3EE", linewidth=1.2, transform=bg_ax.transAxes)
    bg_ax.text(0.045, 0.957, f"{idx}. {title}", fontsize=15, fontweight="bold",
               color="#0F172A", ha="left", va="center", transform=bg_ax.transAxes)
    bg_ax.text(0.955, 0.957, f"Gráfico {idx} de {total_charts}", fontsize=9.5,
               fontweight="bold", color="#1D4ED8", ha="right", va="center",
               transform=bg_ax.transAxes)

    # Área da imagem do gráfico (preserva proporção)
    img_ax = fig.add_axes([0.045, 0.295, 0.91, 0.595])
    img_ax.imshow(img)
    img_ax.axis("off")

    # Bloco de análise abaixo do gráfico
    box = FancyBboxPatch(
        (0.045, 0.055), 0.91, 0.215, boxstyle="round,pad=0.008,rounding_size=0.012",
        facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=1.0, transform=bg_ax.transAxes,
    )
    bg_ax.add_patch(box)

    if include_ai and analysis_entry and analysis_entry.get("text"):
        prov = analysis_entry.get("provider_label") or analysis_entry.get("provider") or "IA"
        mod = analysis_entry.get("model") or ""
        badge = f"Análise por IA ({prov}" + (f" · {mod})" if mod else ")")
        bg_ax.text(0.062, 0.246, badge, fontsize=9.5, fontweight="bold",
                   color="#1D4ED8", ha="left", va="center", transform=bg_ax.transAxes)
        all_lines = _wrap_paragraphs(analysis_entry["text"], width=128)
        first_chunk = all_lines[:9]
        overflow = all_lines[9:]
        text_body = "\n".join(first_chunk)
        if overflow:
            text_body += "\n(continua na próxima página...)"
        bg_ax.text(0.062, 0.220, text_body, fontsize=8.8, color="#1E293B",
                   ha="left", va="top", linespacing=1.42, transform=bg_ax.transAxes)
    else:
        overflow = []
        bg_ax.text(0.062, 0.236, "Análise do gráfico", fontsize=9.5, fontweight="bold",
                   color="#475569", ha="left", va="center", transform=bg_ax.transAxes)
        nota = (
            "Nenhuma análise por IA foi gerada para este gráfico antes da exportação. "
            "No Scholar Viz, conecte uma API de IA (OpenAI, Claude, Gemini, DeepSeek, Qwen, Maritaca AI etc.) "
            "e clique em 'Analisar com IA' abaixo do gráfico para incluí-la automaticamente neste PDF."
        )
        bg_ax.text(0.062, 0.198, textwrap.fill(nota, width=122), fontsize=8.8,
                   color="#64748B", ha="left", va="top", linespacing=1.45,
                   transform=bg_ax.transAxes)

    bg_ax.text(0.50, 0.025, f"Scholar Viz v{__version__} · Relatório Bibliométrico",
               fontsize=8, color="#94A3B8", ha="center", va="center", transform=bg_ax.transAxes)

    pdf.savefig(fig, facecolor="#FFFFFF")
    plt.close(fig)

    # Página de continuação se o texto da IA for muito longo
    chunk_size = 38
    while overflow:
        chunk = overflow[:chunk_size]
        overflow = overflow[chunk_size:]
        cfig = plt.figure(figsize=(PAGE_W, PAGE_H), facecolor="#FFFFFF")
        cax = cfig.add_axes([0, 0, 1, 1])
        cax.axis("off")
        cax.text(0.055, 0.94, f"{idx}. {title} (continuação da análise)",
                 fontsize=13.5, fontweight="bold", color="#0F172A",
                 ha="left", va="center", transform=cax.transAxes)
        cax.plot([0.055, 0.945], [0.91, 0.91], color="#DCE3EE", linewidth=1.1,
                 transform=cax.transAxes)
        cax.text(0.055, 0.875, "\n".join(chunk), fontsize=9.8, color="#1E293B",
                 ha="left", va="top", linespacing=1.55, transform=cax.transAxes)
        cax.text(0.50, 0.025, f"Scholar Viz v{__version__} · Relatório Bibliométrico",
                 fontsize=8, color="#94A3B8", ha="center", va="center", transform=cax.transAxes)
        pdf.savefig(cfig, facecolor="#FFFFFF")
        plt.close(cfig)


def generate_pdf_report(
    refs: list,
    output_path: str,
    source_name: str = "",
    ai_analyses: dict | None = None,
    include_ai: bool = True,
    include_advanced: bool = True,
    incluir_resumo: bool = False,
    active_filters: list[str] | None = None,
) -> str:
    """Gera o relatório PDF completo (capa KPIs + 1 página por gráfico com análise)."""
    if not refs:
        raise ValueError("Nenhuma referência disponível para gerar o relatório PDF.")

    analyses = ai_analyses or {}
    stats = compute_stats(refs)
    pool = CHART_BUILDERS + CITATION_CHART_BUILDERS + (ADVANCED_CHART_BUILDERS if include_advanced else [])

    # Gera sempre no tema claro para leitura e impressão nítida no PDF
    prev_dark = dark_mode_ativo()
    set_dark_mode(False)
    generated_charts = []
    try:
        for title, slug, builder in pool:
            fig = builder(refs, incluir_resumo=incluir_resumo)
            if fig is not None:
                generated_charts.append((title, slug, fig))

        titles = [t for t, _s, _f in generated_charts]
        ai_count = sum(
            1 for _t, s, _f in generated_charts
            if include_ai and analyses.get(s) and analyses[s].get("text")
        )

        with PdfPages(output_path) as pdf:
            _render_cover_page(
                pdf, stats, source_name, titles, active_filters, ai_count
            )
            total = len(generated_charts)
            for idx, (title, slug, fig) in enumerate(generated_charts, start=1):
                _render_chart_page(
                    pdf, idx, total, title, fig,
                    analyses.get(slug), include_ai=include_ai,
                )
    finally:
        # Fecha qualquer figura que tenha ficado aberta em caso de erro
        for _t, _s, fig in generated_charts:
            try:
                if plt.fignum_exists(fig.number):
                    plt.close(fig)
            except Exception:
                pass
        set_dark_mode(prev_dark)

    return output_path
