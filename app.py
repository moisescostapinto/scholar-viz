"""Ponto de entrada do Scholar Viz.

Uso:
    python app.py              # abre a interface gráfica (resultados na janela)
    python app.py arquivo.bib  # com argumentos, equivale ao cli.py
"""
import sys


def main() -> int:
    # Com argumentos na linha de comando, usa o modo CLI (útil no executável).
    if len(sys.argv) > 1:
        from cli import main as cli_main
        return cli_main()

    from scholar_viz.gui import ScholarVizApp
    app = ScholarVizApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
