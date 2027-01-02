"""Gera os executáveis do Scholar Viz com PyInstaller (Linux e Windows).

Uso:  python build.py
Saída: pasta dist/ com
  - ScholarViz(.exe)        → interface gráfica (duplo clique abre a janela)
  - scholar-viz-cli(.exe)   → versão de linha de comando (console)

Observações:
- O executável-graphico também aceita argumentos de linha de comando e nesse
  modo equivale ao scholar-viz-cli.
- No Windows, o build DEVE ser feito no Windows (o PyInstaller não compila
  entre sistemas operacionais). No Linux, rode este script no Linux.
"""
import subprocess
import sys

APPS = [
    # (arquivo de entrada, nome do executável, modo janela)
    ("app.py", "ScholarViz", True),        # interface gráfica
    ("cli.py", "scholar-viz-cli", False),  # linha de comando (com console)
]


def build():
    for entry, name, windowed in APPS:
        cmd = [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--clean",
            "--name", name,
            # Garante que fontes e dados do matplotlib e da nuvem de palavras
            # (fonte DroidSansMono) vão para o executável
            "--collect-all", "matplotlib",
            "--collect-all", "wordcloud",
        ]
        if windowed:
            cmd.append("--windowed")  # sem janela de console (Windows)
        cmd.append(entry)
        print(">>>", " ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)
        print(f">>> executável gerado: dist/{name}", flush=True)


if __name__ == "__main__":
    build()
