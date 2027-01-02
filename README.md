# Scholar Viz

Aplicativo de desktop (Windows e Linux) que gera **relatórios com visualizações** a partir da biblioteca de referências exportada **manualmente** do Google Acadêmico.

> **Importante:** o Google Acadêmico proíbe download automatizado de dados em seus Termos de Serviço. Este projeto **não faz scraping** — você exporta os arquivos manualmente pelo próprio site e o Scholar Viz cuida do resto.

## Como exportar do Google Acadêmico

1. No Google Acadêmico, monte sua lista de publicações (perfil ou resultados de busca).
2. Clique no botão **Exportar** (ícone de download) e escolha o formato:
   - **BibTeX** (`.bib`) — recomendado
   - **CSV** — inclui número de citações
   - **RIS** — usado por Zotero, Mendeley etc.
3. Salve o arquivo e use-o no Scholar Viz.

## Funcionalidades

O relatório HTML gerado é autocontido (funciona offline) e a **interface gráfica
exibe tudo dentro da própria janela**, sem depender do navegador:

- 🖥️ **Janela integrada** com cartões de estatísticas, aba de **gráficos embutidos**
  (rolável) e aba de **tabela com todas as referências**
- 📊 **Publicações por ano**
- 👥 **Autores mais publicados**
- 🔑 **Termos frequentes** (palavras-chave do arquivo ou, na falta delas, extraídos dos títulos)
- 🏛️ **Periódicos e eventos** mais frequentes
- 📈 **Mais citadas** (quando o CSV contém a coluna de citações)
- 🕸️ **Rede de coautoria**
- 🔢 **Cartões de estatísticas** (total de referências, autores, período, citações)
- 📋 **Tabela completa** com todas as referências
- 🖼️ **Exportação dos gráficos em PNG individual** (na interface gráfica ou via `--png-dir` no CLI)

## Requisitos

- Python 3.10 ou superior
- Tkinter (vem com o Python no Windows; no Linux, instale com `sudo apt install python3-tk` se necessário)

## Instalação

### Windows

```powershell
# 1. Baixe ou clone este repositório e entre na pasta
cd scholar-viz

# 2. Crie um ambiente virtual e ative-o
py -m venv venv
venv\Scripts\activate

# 3. Instale as dependências
pip install -r requirements.txt
```

### Linux

```bash
# 1. Entre na pasta do projeto
cd scholar-viz

# 2. Crie um ambiente virtual e ative-o
python3 -m venv venv
source venv/bin/activate

# 3. Instale as dependências
pip install -r requirements.txt
```

### Ubuntu / Debian (pacote .deb — recomendado)

```bash
# Baixe o arquivo scholar-viz_1.3.0_all.deb e instale:
sudo apt install ./scholar-viz_1.3.0_all.deb

# Execute a interface gráfica (ou use com argumentos, equivalente ao CLI):
scholar-viz
```

O pacote instala o aplicativo no menu de aplicativos e as dependências via apt
(`python3>=3.10`, `python3-tk`, `python3-matplotlib`, `python3-networkx`).
Requer Ubuntu 22.04 ou superior.

## Uso

### Interface gráfica (recomendado)

```bash
python app.py
```

1. Clique em **Procurar arquivo…** e selecione o arquivo exportado (`.bib`, `.ris` ou `.csv`).
2. (Opcional) Escolha o destino do relatório HTML e marque a exportação de PNGs.
3. Clique em **Gerar visualizações**.
4. Os resultados aparecem **na própria janela**: cartões de estatísticas no topo,
   gráficos na aba **Gráficos** e a tabela completa na aba **Referências**.
   O relatório HTML também é salvo em disco, mas **nenhum navegador é aberto**.

### Linha de comando

```bash
python cli.py exemplos/exemplo.bib
# ou definindo a saída:
python cli.py exemplos/exemplo.csv -o relatorio.html
# ou exportando também os gráficos em PNG individual:
python cli.py exemplos/exemplo.csv --png-dir graficos/
```

## Gerando executáveis (PyInstaller)

O script `build.py` gera **dois executáveis** na pasta `dist/`:

| Executável | Descrição |
|---|---|
| `ScholarViz` / `ScholarViz.exe` | Interface gráfica (duplo clique abre a janela) |
| `scholar-viz-cli` / `scholar-viz-cli.exe` | Versão de linha de comando |

> **O build deve ser feito no sistema operacional de destino**: o PyInstaller não
> compila entre plataformas. Ou seja, gere o `.exe` no Windows e o binário Linux no Linux.

### Windows

```powershell
pip install -r requirements.txt -r requirements-build.txt
python build.py
```

### Linux

```bash
pip install -r requirements.txt -r requirements-build.txt
python build.py
```

O executável gráfico também aceita argumentos de linha de comando (nesse modo
equivale ao `scholar-viz-cli`):

```bash
./dist/ScholarViz/ScholarViz exemplos/exemplo.csv -o relatorio.html --png-dir graficos/
```

## Gerando o pacote .deb (Ubuntu/Debian)

```bash
bash packaging/build-deb.sh
# gera dist-deb/scholar-viz_1.3.0_all.deb
```

O pacote embute as bibliotecas `bibtexparser` e `rispy` (pasta `vendor/`) e
declara as demais dependências via apt. Para instalar no próprio Ubuntu:

```bash
sudo apt install ./dist-deb/scholar-viz_1.3.0_all.deb
```

## Filtros por categoria

A barra de filtros no topo da janela permite refinar a visualização **em tempo
real** (cartões, gráficos e tabela são atualizados): trecho de **título**,
**autor**, **instituição**, **ano** (lista suspensa) e **veículo**
periódico/evento. A busca ignora maiúsculas e acentos ("joao" encontra "João").
O botão **Limpar** remove todos os filtros. Os filtros da janela afetam apenas a
visualização; os artefatos HTML/PNG são gerados com a biblioteca completa.

No CLI, os mesmos filtros estão disponíveis como opções (nesse caso os
artefatos gerados já consideram o subconjunto filtrado):

```bash
python cli.py biblioteca.csv --autor "maria" --ano 2022
python cli.py biblioteca.bib --instituicao "universidade de são paulo" --png-dir graficos/
```

## Formatos aceitos

| Formato | Extensão | Observações |
|---|---|---|
| BibTeX | `.bib` | Campos usados: `title`, `author`, `year`, `journal`/`booktitle`, `institution`/`organization`/`school`, `keywords` |
| RIS | `.ris` | Campos usados: `TI`, `AU`, `PY`, `JO`/`T2`, `KW` |
| CSV | `.csv` | Colunas reconhecidas: título, autores, ano, local/publicação, **instituição**, citações |

No CSV, os nomes das colunas são detectados automaticamente (inclusive em português: `Título`, `Autores`, `Ano`, `Local`, `Citações`).

## Exemplos

A pasta `exemplos/` contém bibliotecas de teste nos três formatos:

```bash
python cli.py exemplos/exemplo.bib -o /tmp/relatorio.html
```

## Estrutura do projeto

```
scholar-viz/
├── app.py               # Interface gráfica (Tkinter)
├── cli.py               # Interface de linha de comando
├── build.py             # Build dos executáveis com PyInstaller
├── packaging/
│   └── build-deb.sh     # Build do pacote .deb para Ubuntu/Debian
├── scholar_viz/
│   ├── models.py        # Modelo de dados (Reference)
│   ├── parsers.py       # Parsers BibTeX, RIS e CSV
│   ├── filters.py       # Filtros por categoria (título, autor, instituição, ano, veículo)
│   ├── visualize.py     # Gráficos (matplotlib + networkx) e exportação PNG
│   ├── report.py        # Geração do relatório HTML
│   └── gui.py           # Interface gráfica moderna (resultados na janela)
├── exemplos/            # Bibliotecas de teste (.bib, .csv, .ris)
├── requirements.txt
└── requirements-build.txt  # Dependências apenas de build (PyInstaller)
```

## Licença

MIT
