"""Interface gráfica de desktop do Scholar Viz (Tkinter — inclusa no Python, Windows e Linux).

Uso:
    python app.py              # abre a interface gráfica
    python app.py arquivo.bib  # com argumentos, equivale ao cli.py (útil no executável)
"""
import os
import sys
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scholar_viz.parsers import load_references
from scholar_viz.report import generate_report
from scholar_viz.visualize import export_charts_png


class ScholarVizApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scholar Viz")
        self.resizable(False, False)
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.png_dir = tk.StringVar()
        self.export_png = tk.BooleanVar(value=False)
        self._build_widgets()

    def _build_widgets(self):
        container = ttk.Frame(self, padding=16)
        container.grid()

        ttk.Label(container, text="Scholar Viz", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=3, pady=(0, 4))
        ttk.Label(
            container,
            text="Visualizações a partir de biblioteca exportada do Google Acadêmico\n"
                 "(use o botão Exportar → BibTeX, RIS ou CSV no site, salve o arquivo e selecione-o aqui).",
            justify="left", wraplength=420).grid(row=1, column=0, columnspan=3, pady=(0, 14))

        ttk.Label(container, text="Arquivo de entrada:").grid(row=2, column=0, sticky="w")
        ttk.Entry(container, textvariable=self.input_path, width=46).grid(
            row=3, column=0, columnspan=2, sticky="we", pady=(2, 8))
        ttk.Button(container, text="Procurar…", command=self._choose_input).grid(
            row=3, column=2, sticky="e", pady=(2, 8))

        ttk.Label(container, text="Relatório HTML de saída:").grid(row=4, column=0, sticky="w")
        ttk.Entry(container, textvariable=self.output_path, width=46).grid(
            row=5, column=0, columnspan=3, sticky="we", pady=(2, 8))

        ttk.Checkbutton(container, text="Também exportar gráficos em PNG individual",
                        variable=self.export_png,
                        command=self._toggle_png_dir).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(0, 4))

        ttk.Label(container, text="Pasta dos PNGs:").grid(row=7, column=0, sticky="w")
        self.png_entry = ttk.Entry(container, textvariable=self.png_dir, width=38, state="disabled")
        self.png_entry.grid(row=7, column=1, sticky="we", pady=(2, 12))
        self.png_button = ttk.Button(container, text="Procurar…", command=self._choose_png_dir,
                                     state="disabled")
        self.png_button.grid(row=7, column=2, sticky="e", pady=(2, 12))

        self.status = ttk.Label(container, text="", foreground="#2563eb")
        self.status.grid(row=8, column=0, columnspan=3, sticky="w", pady=(0, 8))

        ttk.Button(container, text="Gerar visualizações", command=self._generate).grid(
            row=9, column=0, columnspan=3)

    def _choose_input(self):
        path = filedialog.askopenfilename(
            title="Selecione a biblioteca exportada",
            filetypes=[("Exportações do Scholar", "*.bib *.ris *.csv"),
                       ("BibTeX", "*.bib"), ("RIS", "*.ris"), ("CSV", "*.csv"),
                       ("Todos os arquivos", "*.*")]
        )
        if path:
            self.input_path.set(path)
            base = os.path.splitext(path)[0]
            self.output_path.set(base + "_relatorio.html")
            self.png_dir.set(base + "_graficos")

    def _toggle_png_dir(self):
        state = "normal" if self.export_png.get() else "disabled"
        self.png_entry.config(state=state)
        self.png_button.config(state=state)

    def _choose_png_dir(self):
        path = filedialog.askdirectory(title="Selecione a pasta para os gráficos PNG")
        if path:
            self.png_dir.set(path)

    def _generate(self):
        source = self.input_path.get().strip()
        if not source:
            messagebox.showwarning("Atenção", "Selecione um arquivo de entrada.")
            return
        output = self.output_path.get().strip() or os.path.splitext(source)[0] + "_relatorio.html"
        png_folder = self.png_dir.get().strip() if self.export_png.get() else ""
        if self.export_png.get() and not png_folder:
            png_folder = os.path.splitext(source)[0] + "_graficos"
        self.status.config(text="Gerando relatório…")
        self.update_idletasks()

        def work():
            try:
                refs = load_references(source)
                generate_report(refs, output, source_name=os.path.basename(source))
                pngs = export_charts_png(refs, png_folder) if png_folder else []
                self.after(0, self._on_success, output, len(refs), len(pngs))
            except Exception as exc:  # mostra qualquer falha na interface
                self.after(0, self._on_error, exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_success(self, output, total, png_count):
        extra = f"\n{png_count} gráficos PNG exportados." if png_count else ""
        self.status.config(text=f"Pronto! {total} referências processadas.")
        if messagebox.askyesno("Relatório gerado",
                               f"Relatório criado com {total} referências:\n{output}\n{extra}\n"
                               "Deseja abrir o relatório no navegador?"):
            webbrowser.open("file://" + os.path.abspath(output))

    def _on_error(self, exc):
        self.status.config(text="Falha ao gerar o relatório.")
        messagebox.showerror("Erro", str(exc))


def main():
    # No executável congelado, argumentos na linha de comando usam o modo CLI
    # (permite Usage: ScholarViz.exe biblioteca.bib -o relatorio.html --png-dir graficos)
    if len(sys.argv) > 1:
        from cli import main as cli_main
        return cli_main()
    app = ScholarVizApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
