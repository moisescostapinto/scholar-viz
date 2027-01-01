"""Interface de linha de comando do Scholar Viz.

Uso:
    python cli.py bibliografia.bib -o relatorio.html
    python cli.py bibliografia.csv --png-dir graficos/
"""
import argparse
import os
import sys

from scholar_viz.parsers import load_references
from scholar_viz.report import generate_report
from scholar_viz.visualize import export_charts_png


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera um relatório com visualizações a partir de uma biblioteca "
                    "exportada manualmente do Google Acadêmico (.bib, .ris ou .csv)."
    )
    parser.add_argument("entrada", help="Arquivo .bib, .ris ou .csv exportado do Google Acadêmico")
    parser.add_argument("-o", "--saida",
                        help="Caminho do relatório HTML de saída "
                             "(padrão: <nome>_relatorio.html junto ao arquivo de entrada)")
    parser.add_argument("--png-dir", metavar="PASTA",
                        help="Também exporta cada gráfico como arquivo PNG individual nesta pasta")
    args = parser.parse_args()

    output = args.saida or os.path.splitext(args.entrada)[0] + "_relatorio.html"
    try:
        refs = load_references(args.entrada)
        generate_report(refs, output, source_name=os.path.basename(args.entrada))
        print(f"{len(refs)} referências processadas.")
        print(f"Relatório gerado: {os.path.abspath(output)}")
        if args.png_dir:
            saved = export_charts_png(refs, args.png_dir)
            print(f"{len(saved)} gráficos exportados em PNG para: {os.path.abspath(args.png_dir)}")
            for path in saved:
                print(f"  - {os.path.basename(path)}")
    except (ValueError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
