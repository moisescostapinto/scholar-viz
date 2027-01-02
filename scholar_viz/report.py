"""Gerador do relatório HTML autocontido (gráficos em base64 e SVG inline, sem dependências externas)."""
import html
import urllib.parse
from datetime import datetime

from . import visualize
from .visualize import build_charts, compute_stats

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0%" stop-color="#1D4ED8"/><stop offset="100%" stop-color="#5B46E8"/>'
    '</linearGradient></defs>'
    '<rect x="2" y="2" width="96" height="96" rx="22" fill="url(#g)"/>'
    '<g transform="translate(50 50) scale(0.84) translate(-50 -50)" stroke-linecap="round">'
    '<path d="M16 55.5C16 52.8 18.1 51.3 20.6 52.3L47.4 63.8C48.2 64.2 48.6 64.9 48.6 65.8V77.2C48.6 79.3 46.5 80.5 44.6 79.6L19.6 68.4C17.4 67.4 16 65.2 16 62.8Z" fill="#fff"/>'
    '<path d="M84 55.5C84 52.8 81.9 51.3 79.4 52.3L52.6 63.8C51.8 64.2 51.4 64.9 51.4 65.8V77.2C51.4 79.3 53.5 80.5 55.4 79.6L80.4 68.4C82.6 67.4 84 65.2 84 62.8Z" fill="#E0E7FF"/>'
    '<line x1="29" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="29" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<circle cx="29" cy="36.5" r="6.2" fill="#38BDF8"/>'
    '<circle cx="71" cy="36.5" r="6.2" fill="#C4B5FD"/>'
    '<circle cx="50" cy="49.5" r="5.6" fill="#fff"/>'
    '<circle cx="50" cy="23.5" r="7.4" fill="#FBBF24"/>'
    '</g></svg>'
)

_LOGO_HEADER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="44" height="44" aria-hidden="true">'
    '<g stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M16 55.5C16 52.8 18.1 51.3 20.6 52.3L47.4 63.8C48.2 64.2 48.6 64.9 48.6 65.8V77.2C48.6 79.3 46.5 80.5 44.6 79.6L19.6 68.4C17.4 67.4 16 65.2 16 62.8Z" fill="#FFFFFF"/>'
    '<path d="M84 55.5C84 52.8 81.9 51.3 79.4 52.3L52.6 63.8C51.8 64.2 51.4 64.9 51.4 65.8V77.2C51.4 79.3 53.5 80.5 55.4 79.6L80.4 68.4C82.6 67.4 84 65.2 84 62.8Z" fill="#E0E7FF"/>'
    '<line x1="29" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="29" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="50" y1="23.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.0"/>'
    '<circle cx="50" cy="23.5" r="11.2" fill="none" stroke="#FCD34D" stroke-width="2.2" opacity="0.5"/>'
    '<circle cx="29" cy="36.5" r="6.2" fill="#38BDF8"/>'
    '<circle cx="71" cy="36.5" r="6.2" fill="#C4B5FD"/>'
    '<circle cx="50" cy="49.5" r="5.6" fill="#FFFFFF"/>'
    '<circle cx="50" cy="23.5" r="7.4" fill="#FBBF24"/>'
    '</g></svg>'
)

_CSS = """
* { box-sizing: border-box; }
body {
  font-family: 'Plus Jakarta Sans', 'DM Sans', 'Segoe UI', Arial, sans-serif;
  margin: 0; background: #F4F6FA; color: #0F172A; line-height: 1.45;
}
header {
  background: linear-gradient(135deg, #1D4ED8 0%, #3B47E0 56%, #5B46E8 100%);
  color: #FFFFFF; padding: 28px 24px;
  border-bottom: 1px solid rgba(255,255,255,0.16);
}
.head-inner {
  max-width: 1120px; margin: 0 auto;
  display: flex; align-items: center; gap: 16px;
}
header h1 { margin: 0 0 4px; font-size: 25px; letter-spacing: -0.4px; }
header h1 span { font-weight: 500; opacity: 0.9; }
header p { margin: 0; opacity: 0.88; font-size: 13.5px; }
main { max-width: 1120px; margin: 0 auto; padding: 24px; }
.cards {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(156px, 1fr));
  gap: 12px; margin-bottom: 22px;
}
.card {
  background: #FFFFFF; border: 1px solid #DCE3EE; border-radius: 12px;
  padding: 15px 16px; border-top: 3px solid #1D4ED8;
  box-shadow: 0 1px 2px rgba(15,23,42,0.04); min-width: 0;
}
.card.c-cyan { border-top-color: #0EA5E9; }
.card.c-indigo { border-top-color: #5B46E8; }
.card.c-amber { border-top-color: #D97706; }
.card.c-amber .numero { color: #D97706; }
.card.c-teal { border-top-color: #0D9488; }
.card .numero {
  font-size: 21px; font-weight: 800; color: #1D4ED8;
  letter-spacing: -0.4px; white-space: nowrap;
}
.card.c-cyan .numero { color: #0284C7; }
.card.c-indigo .numero { color: #5B46E8; }
.card.c-teal .numero { color: #0F766E; }
.card .rotulo {
  font-size: 10.5px; color: #475569; text-transform: uppercase;
  letter-spacing: 0.45px; font-weight: 600; margin-top: 3px;
  overflow-wrap: anywhere;
}
section {
  background: #FFFFFF; border: 1px solid #DCE3EE; border-radius: 12px;
  padding: 20px 22px; margin-bottom: 18px;
  box-shadow: 0 1px 2px rgba(15,23,42,0.04);
}
section h2 {
  margin: 0 0 12px; font-size: 17px; color: #0F172A;
  padding-bottom: 8px; border-bottom: 1px solid #E2E8F0;
}
section img { max-width: 100%; display: block; margin: 0 auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid #E2E8F0; vertical-align: top; }
th { background: #F4F6FA; color: #334155; font-weight: 700; font-size: 12px; }
tbody tr:nth-child(even) td { background: #F8FAFC; }
tbody tr:hover td { background: #EFF6FF; }
footer { text-align: center; color: #64748B; font-size: 12px; padding: 20px 16px 28px; }
@media print {
  body { background: #FFFFFF; }
  header { -webkit-print-color-adjust: exact; print-color-adjust: exact; padding: 18px 20px; }
  main { max-width: 100%; padding: 14px 16px; }
  .card, section { box-shadow: none; break-inside: avoid; page-break-inside: avoid; }
  .cards { grid-template-columns: repeat(3, 1fr); }
}
"""


def _stat_card(numero, rotulo, extra_cls: str = "") -> str:
    numero_html = html.escape(str(numero)) if numero is not None else "-"
    cls = f"card {extra_cls}".strip()
    return (f'<div class="{cls}"><div class="numero">{numero_html}</div>'
            f'<div class="rotulo">{html.escape(rotulo)}</div></div>')


def generate_report(refs: list, output_path: str, source_name: str = "") -> str:
    """Gera o relatório HTML e retorna o caminho do arquivo criado.

    O HTML é sempre gerado em tema claro, para facilitar compartilhamento e impressão,
    independente do tema ativo na interface.
    """
    modo_anterior = visualize.dark_mode_ativo()
    visualize.set_dark_mode(False)
    try:
        charts = build_charts(refs)
    finally:
        visualize.set_dark_mode(modo_anterior)
    stats = compute_stats(refs)
    date_str = datetime.now().strftime("%d/%m/%Y %H:%M")

    cards = "".join([
        _stat_card(stats["total"], "Referências"),
        _stat_card(stats["autores"], "Autores", "c-cyan"),
        _stat_card(stats["periodicos_eventos"], "Veículos", "c-indigo"),
        _stat_card(
            f'{stats["ano_inicial"]}-{stats["ano_final"]}'
            if stats["ano_inicial"] else None, "Período", "c-indigo"),
        _stat_card(stats["citacoes_total"], "Citações no total", "c-amber"),
        _stat_card(stats["media_citacoes"], "Média de citações", "c-teal"),
    ])

    sections = "".join(
        f"<section><h2>{html.escape(title)}</h2>"
        f'<img src="data:image/png;base64,{img}" alt="{html.escape(title)}"></section>'
        for title, img in charts.items()
    )

    rows = "".join(
        "<tr>"
        f"<td>{html.escape(r.title)}</td>"
        f"<td>{html.escape(', '.join(r.authors))}</td>"
        f"<td>{r.year or ''}</td>"
        f"<td>{html.escape(r.venue)}</td>"
        f"<td>{r.citations if r.citations is not None else ''}</td>"
        "</tr>"
        for r in sorted(refs, key=lambda r: (r.year or 0), reverse=True)
    )
    table = f"""
    <section><h2>Referências ({len(refs)})</h2>
    <table>
      <thead><tr><th>Título</th><th>Autores</th><th>Ano</th><th>Local</th><th>Citações</th></tr></thead>
      <tbody>{rows}</tbody>
    </table></section>"""

    favicon_uri = "data:image/svg+xml," + urllib.parse.quote(_FAVICON_SVG)
    source_html = f" Fonte: {html.escape(source_name)}." if source_name else ""
    doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="{favicon_uri}">
<title>Scholar Viz: Relatório da biblioteca</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <div class="head-inner">
    {_LOGO_HEADER_SVG}
    <div>
      <h1>Scholar <span>Viz</span>: Relatório da biblioteca</h1>
      <p>Gerado em {date_str}.{source_html}</p>
    </div>
  </div>
</header>
<main>
  <div class="cards">{cards}</div>
  {sections}
  {table}
</main>
<footer>Scholar Viz · visualizações offline a partir de dados exportados manualmente do Google Acadêmico, Zotero ou Mendeley</footer>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(doc)
    return output_path
