"""Gera os executáveis do Scholar Viz com PyInstaller (Linux, Windows e macOS).

Uso:  python build.py
Saída: pasta dist/ com
  - ScholarViz(.exe)        -> interface gráfica (duplo clique abre a janela)
  - scholar-viz-cli(.exe)   -> versão de linha de comando (console)

Observações:
- O executável gráfico também aceita argumentos de linha de comando e nesse
  modo equivale ao scholar-viz-cli.
- No Windows, o build DEVE ser feito no Windows (o PyInstaller não compila
  entre sistemas operacionais). No Linux, rode este script no Linux.
"""
import os
import subprocess
import sys

APPS = [
    # (arquivo de entrada, nome do executável, modo janela)
    ("app.py", "ScholarViz", True),        # interface gráfica
    ("cli.py", "scholar-viz-cli", False),  # linha de comando (com console)
]


def _icone_plataforma():
    if sys.platform == "win32":
        cand = os.path.join("assets", "icons", "scholar-viz.ico")
        return cand if os.path.exists(cand) else None
    if sys.platform == "darwin":
        cand = os.path.join("assets", "icons", "scholar-viz.icns")
        return cand if os.path.exists(cand) else None
    cand = os.path.join("assets", "icons", "scholar-viz.png")
    return cand if os.path.exists(cand) else None


def build():
    icone = _icone_plataforma()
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
            "--hidden-import", "openpyxl",
            "--hidden-import", "xlrd",
            "--hidden-import", "matplotlib.backends.backend_pdf",
            "--hidden-import", "tkinter",
            "--hidden-import", "tkinter.ttk",
            "--hidden-import", "tkinter.filedialog",
            "--hidden-import", "tkinter.messagebox",
        ]
        if os.path.isdir("assets"):
            cmd.extend(["--add-data", f"assets{os.pathsep}assets"])
        data_dir = os.path.join("scholar_viz", "data")
        if os.path.isdir(data_dir):
            cmd.extend(["--add-data", f"{data_dir}{os.pathsep}{data_dir}"])
        if windowed:
            cmd.append("--windowed")  # sem janela de console (Windows)
            if icone:
                cmd.extend(["--icon", icone])
        cmd.append(entry)
        print(">>>", " ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)
        print(f">>> executável gerado: dist/{name}", flush=True)


if __name__ == "__main__":
    build()
