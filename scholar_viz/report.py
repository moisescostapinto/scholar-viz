"""Gerador do relatório HTML autocontido (gráficos em base64, sem dependências externas)."""
import html
from datetime import datetime

from . import visualize
from .visualize import build_charts, compute_stats

_CSS = """
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', Arial, sans-serif; margin: 0; background: #f1f5f9; color: #0f172a; }
header { background: linear-gradient(135deg, #2563eb, #7c3aed); color: white; padding: 32px 24px; }
header h1 { margin: 0 0 6px; font-size: 26px; }
header p { margin: 0; opacity: .85; font-size: 14px; }
main { max-width: 1000px; margin: 0 auto; padding: 24px; }
.cards { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; }
.card { background: white; border-radius: 10px; padding: 16px 20px; flex: 1; min-width: 140px;
        box-shadow: 0 1px 3px rgba(0,0,0,.08); }
.card .numero { font-size: 26px; font-weight: bold; color: #2563eb; }
.card .rotulo { font-size: 12px; color: #64748b; text-transform: uppercase; letter-spacing: .5px; }
section { background: white; border-radius: 10px; padding: 20px; margin-bottom: 20px;
          box-shadow: 0 1px 3px rgba(0,0,0,.08); }
section h2 { margin-top: 0; font-size: 18px; color: #1e293b; }
section img { max-width: 100%; display: block; margin: 0 auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 8px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
th { background: #f8fafc; color: #475569; }
tr:hover td { background: #f8fafc; }
footer { text-align: center; color: #94a3b8; font-size: 12px; padding: 20px; }
"""


def _stat_card(numero, rotulo) -> str:
    numero_html = html.escape(str(numero)) if numero is not None else "—"
    return (f'<div class="card"><div class="numero">{numero_html}</div>'
            f'<div class="rotulo">{html.escape(rotulo)}</div></div>')


def generate_report(refs: list, output_path: str, source_name: str = "") -> str:
    """Gera o relatório HTML e retorna o caminho do arquivo criado.

    O HTML é sempre gerado em tema claro, para facilitar compartilhamento,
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
        _stat_card(stats["autores"], "Autores"),
        _stat_card(stats["periodicos_eventos"], "Periódicos/eventos"),
        _stat_card(
            f'{stats["ano_inicial"]}–{stats["ano_final"]}'
            if stats["ano_inicial"] else None, "Período"),
        _stat_card(stats["citacoes_total"], "Citações no total"),
        _stat_card(stats["media_citacoes"], "Média de citações"),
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
      <tr><th>Título</th><th>Autores</th><th>Ano</th><th>Local</th><th>Citações</th></tr>
      {rows}
    </table></section>"""

    source_html = f" Fonte: {html.escape(source_name)}" if source_name else ""
    doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scholar Viz — Relatório da biblioteca</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <h1>Scholar Viz — Relatório da biblioteca</h1>
  <p>Gerado em {date_str}.{source_html}</p>
</header>
<main>
  <div class="cards">{cards}</div>
  {sections}
  {table}
</main>
<footer>Scholar Viz · visualizações a partir de dados exportados manualmente do Google Acadêmico</footer>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(doc)
    return output_path
