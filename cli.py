"""Interface de linha de comando do Scholar Viz.

Uso:
    python cli.py bibliografia.bib -o relatorio.html
    python cli.py bibliografia.csv --png-dir graficos/
    python cli.py biblioteca.csv --autor "maria" --ano 2022
"""
import argparse
import os
import sys

from scholar_viz.citations import formatar_referencias
from scholar_viz.filters import aplicar_filtros
from scholar_viz.parsers import load_references
from scholar_viz.report import generate_report
from scholar_viz.visualize import export_charts_png


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera um relatório com visualizações a partir de uma biblioteca "
                    "exportada de gerenciadores de referências (Google Acadêmico, Zotero, "
                    "Mendeley) nos formatos .bib, .ris, .csv, .txt, .xlsx ou .xls."
    )
    parser.add_argument("entrada", help="Arquivo .bib, .ris, .csv, .txt, .xlsx ou .xls")
    parser.add_argument("-o", "--saida",
                        help="Caminho do relatório HTML de saída "
                             "(padrão: <nome>_relatorio.html junto ao arquivo de entrada)")
    parser.add_argument("--png-dir", metavar="PASTA",
                        help="Também exporta cada gráfico como arquivo PNG individual nesta pasta")
    parser.add_argument("--titulo", help="Filtrar por trecho do título")
    parser.add_argument("--autor", help="Filtrar por nome de autor")
    parser.add_argument("--instituicao", help="Filtrar por instituição")
    parser.add_argument("--ano", type=int, help="Filtrar por ano exato")
    parser.add_argument("--veiculo", help="Filtrar por periódico/evento (nome exato)")
    parser.add_argument("--citacao", choices=["abnt", "apa", "chicago", "ieee"],
                        help="Exporta a lista de referências no formato de citação informado")
    parser.add_argument("--saida-citacoes", metavar="ARQUIVO",
                        help="Arquivo de saída da lista formatada "
                             "(padrão: <nome>_<formato>.txt)")
    args = parser.parse_args()

    output = args.saida or os.path.splitext(args.entrada)[0] + "_relatorio.html"
    try:
        refs = load_references(args.entrada)
        filtradas = aplicar_filtros(
            refs, titulo=args.titulo, autor=args.autor,
            instituicao=args.instituicao, ano=args.ano, venue=args.veiculo)
        if not filtradas:
            print("Erro: nenhuma referência corresponde aos filtros.", file=sys.stderr)
            return 1
        generate_report(filtradas, output, source_name=os.path.basename(args.entrada))
        print(f"{len(filtradas)} de {len(refs)} referências "
              f"({'filtros aplicados' if filtradas != refs else 'sem filtros'}).")
        print(f"Relatório gerado: {os.path.abspath(output)}")
        if args.png_dir:
            saved = export_charts_png(filtradas, args.png_dir)
            print(f"{len(saved)} gráficos exportados em PNG para: {os.path.abspath(args.png_dir)}")
            for path in saved:
                print(f"  - {os.path.basename(path)}")
        if args.citacao:
            destino = (args.saida_citacoes
                       or os.path.splitext(args.entrada)[0] + f"_{args.citacao}.txt")
            with open(destino, "w", encoding="utf-8") as f:
                f.write(formatar_referencias(filtradas, args.citacao))
            print(f"Referências formatadas ({args.citacao.upper()}) salvas em: "
                  f"{os.path.abspath(destino)}")
    except (ValueError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
