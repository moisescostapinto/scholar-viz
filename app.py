"""Interface gráfica de desktop do Scholar Viz (Tkinter — inclusa no Python, Windows e Linux).

Uso: python app.py
"""
import os
import sys
import threading
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scholar_viz.parsers import load_references
from scholar_viz.report import generate_report


class ScholarVizApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scholar Viz")
        self.resizable(False, False)
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self._build_widgets()

    def _build_widgets(self):
        container = ttk.Frame(self, padding=16)
        container.grid()

        ttk.Label(container, text="Scholar Viz", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=3, pady=(0, 4))
        ttk.Label(
            container,
            text="Visualizações a partir de biblioteca exportada do Google Acadêmico\n"
                 "(use o botão Exportar → BibTeX, RIS ou CSV no site, salva o arquivo e selecione-o aqui).",
            justify="left", wraplength=420).grid(row=1, column=0, columnspan=3, pady=(0, 14))

        ttk.Label(container, text="Arquivo de entrada:").grid(row=2, column=0, sticky="w")
        ttk.Entry(container, textvariable=self.input_path, width=46).grid(
            row=3, column=0, columnspan=2, sticky="we", pady=(2, 8))
        ttk.Button(container, text="Procurar…", command=self._choose_input).grid(
            row=3, column=2, sticky="e", pady=(2, 8))

        ttk.Label(container, text="Relatório HTML de saída:").grid(row=4, column=0, sticky="w")
        ttk.Entry(container, textvariable=self.output_path, width=46).grid(
            row=5, column=0, columnspan=3, sticky="we", pady=(2, 12))

        self.status = ttk.Label(container, text="", foreground="#2563eb")
        self.status.grid(row=6, column=0, columnspan=3, sticky="w", pady=(0, 8))

        ttk.Button(container, text="Gerar visualizações", command=self._generate).grid(
            row=7, column=0, columnspan=3)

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

    def _generate(self):
        source = self.input_path.get().strip()
        if not source:
            messagebox.showwarning("Atenção", "Selecione um arquivo de entrada.")
            return
        output = self.output_path.get().strip() or os.path.splitext(source)[0] + "_relatorio.html"
        self.status.config(text="Gerando relatório…")
        self.update_idletasks()

        def work():
            try:
                refs = load_references(source)
                generate_report(refs, output, source_name=os.path.basename(source))
                self.after(0, self._on_success, output, len(refs))
            except Exception as exc:  # mostra qualquer falha na interface
                self.after(0, self._on_error, exc)

        threading.Thread(target=work, daemon=True).start()

    def _on_success(self, output, total):
        self.status.config(text=f"Pronto! {total} referências processadas.")
        if messagebox.askyesno("Relatório gerado",
                               f"Relatório criado com {total} referências:\n{output}\n\n"
                               "Deseja abrir no navegador?"):
            webbrowser.open("file://" + os.path.abspath(output))

    def _on_error(self, exc):
        self.status.config(text="Falha ao gerar o relatório.")
        messagebox.showerror("Erro", str(exc))


def main():
    app = ScholarVizApp()
    app.mainloop()


if __name__ == "__main__":
    main()
