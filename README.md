<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/readme-banner-escuro.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/readme-banner-claro.png">
    <img alt="Scholar Viz: visualização bibliográfica offline" src="assets/brand/readme-banner-claro.png" width="100%">
  </picture>
</p>

# Scholar Viz: Versão Beta

Aplicativo de desktop (Windows, Linux e macOS) que gera **relatórios com visualizações** a partir de bibliotecas de referências exportadas **manualmente** do Google Acadêmico, **Zotero** ou **Mendeley**.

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
- ⬇️ **Botão "Baixar gráfico"** no canto superior direito de cada gráfico (PNG em alta resolução)
- 🔢 **Total de cada variável exibido no final de cada barra** dos gráficos
- 🕸️ **Aba "Rede interativa"**: nós visíveis proporcionais às citações, **hover** com nome completo e afiliação do autor e **clique para expandir/recolher** os clusters de colaboração
- ☁️ **Nuvem de palavras** entre os gráficos (das keywords ou dos títulos)
- 🌗 **Tema claro e escuro** — alterne pelo botão no canto superior direito da janela
- 🔢 **Versão Beta** identificada no título da janela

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
# Baixe o arquivo scholar-viz_1.7.0_all.deb e instale:
sudo apt install ./scholar-viz_1.7.0_all.deb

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
   gráficos na aba **Gráficos**, a **rede interativa** na aba **Rede interativa**
   e a tabela completa na aba **Referências**. O relatório HTML também é salvo
   em disco, mas **nenhum navegador é aberto**.
5. Os **filtros ficam na barra lateral esquerda**, acima do botão de gerar —
   assim a área de visualização dos gráficos é ampliada. A barra lateral é
   rolável, para não cortar controles em janelas baixas.
6. Use o botão **Modo escuro / Modo claro** no canto superior direito para alternar o tema.

### Menu superior

- **Arquivo > Nova aba** (ou `Ctrl+N`): abre uma nova janela para uma nova análise
- **Arquivo > Sair**: encerra o aplicativo
- **Ajuda > Manual**: abre o manual (README) no GitHub
- **Ajuda > Sobre**: versão, contribuidor e licença (MIT)

A **barra lateral esquerda** é rolável: use a barra de rolagem ou a roda do
mouse sobre qualquer item dela para alcanzar todos os controles em janelas baixas.

### Linha de comando

```bash
python cli.py exemplos/exemplo.bib
# ou definindo a saída:
python cli.py exemplos/exemplo.csv -o relatorio.html
# ou exportando também os gráficos em PNG individual:
python cli.py exemplos/exemplo.csv --png-dir graficos/
```

## Exportar referências formatadas

O botão **Exportar citações (ABNT, APA…)** na interface abre um diálogo com
pré-visualização e permite salvar a lista em **ABNT**, **APA**, **Chicago** ou
**IEEE** (arquivo `.txt`, ordenado pelo sobrenome do primeiro autor; no IEEE as
referências são numeradas).

No CLI, a exportação combina com os filtros:

```bash
python cli.py biblioteca.csv --citacao abnt --saida-citacoes referencias_abnt.txt
python cli.py biblioteca.bib --autor "silva" --citacao apa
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
# gera dist-deb/scholar-viz_1.7.0_all.deb
```

O pacote embute as bibliotecas `bibtexparser` e `rispy` (pasta `vendor/`) e
declara as demais dependências via apt. Para instalar no próprio Ubuntu:

```bash
sudo apt install ./dist-deb/scholar-viz_1.7.0_all.deb
```

## Filtros por categoria

A barra de filtros na **barra lateral esquerda** (acima do botão de gerar)
permite refinar a visualização **em tempo real** (cartões, gráficos, rede e
tabela são atualizados): trecho de **título**, **autor**, **instituição**,
**ano** (lista suspensa) e **veículo** periódico/evento. A busca ignora
maiúsculas e acentos ("joao" encontra "João"). O botão **Limpar** remove todos
os filtros. Os filtros da janela afetam apenas a visualização; os artefatos
HTML/PNG são gerados com a biblioteca completa.

No CLI, os mesmos filtros estão disponíveis como opções (nesse caso os
artefatos gerados já consideram o subconjunto filtrado):

```bash
python cli.py biblioteca.csv --autor "maria" --ano 2022
python cli.py biblioteca.bib --instituicao "universidade de são paulo" --png-dir graficos/
```

## Builds automáticos para Linux, Windows e macOS

O workflow **`.github/workflows/release.yml`** compila os executáveis com
PyInstaller **no sistema operacional de cada plataforma** (o PyInstaller não
compila entre sistemas) e publica um **release no GitHub** com os binários.

Para gerar uma nova versão:

1. Envie o código atualizado para a branch `main`.
2. No GitHub, vá na aba **Actions** → **Build executáveis (Linux, Windows, macOS)**
   → **Run workflow**, informando a versão (ex.: `1.4.0`). Alternativa: crie e
   envie a tag da versão (`git tag v1.4.0 && git push origin v1.4.0`).
3. Ao final, o **release** é criado automaticamente com os binários das três
   plataformas anexados.

## Formatos aceitos

| Formato | Extensão | Observações |
|---|---|---|
| BibTeX | `.bib` | Campos usados: `title`, `author`, `year`, `journal`/`booktitle`, `institution`/`organization`/`school`, `keywords` |
| RIS | `.ris` | Campos usados: `TI`, `AU`, `PY`, `JO`/`T2`, `KW` |
| CSV | `.csv` | Colunas reconhecidas: título, autores, ano, local/publicação, **instituição**, citações |
| Texto | `.txt` | Uma referência por linha: `Título \| Autores \| Ano \| Local \| Instituição \| Citações` (somente o título é obrigatório; autores separados por `;`) |
| Excel | `.xlsx`, `.xls` | Primeira planilha; mesmo reconhecimento de colunas do CSV |

No CSV/Excel, os nomes das colunas são detectados automaticamente (inclusive em
português: `Título`, `Autores`, `Ano`, `Local`, `Citações`).

**Zotero e Mendeley:** as exportações **BibTeX, RIS e CSV** desses gerenciadores
são suportadas diretamente — o parser reconhece as colunas típicas delas
(ex.: `Publication Title` e `Date` do Zotero; `Source` e `Citation Count` do
Mendeley). Exemplos prontos estão em `exemplos/zotero_exemplo.csv` e
`exemplos/mendeley_exemplo.csv`.

## Exemplos

A pasta `exemplos/` contém bibliotecas de teste nos formatos suportados:
`.bib`, `.csv`, `.ris` e `.txt`, além de exportações de exemplo do
Zotero (`zotero_exemplo.csv`) e do Mendeley (`mendeley_exemplo.csv`).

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
│   ├── citations.py     # Formatação de referências (ABNT, APA, Chicago, IEEE)
│   ├── network_view.py  # Rede de coautoria interativa (hover, clique para expandir)
│   ├── visualize.py     # Gráficos (matplotlib + networkx) e exportação PNG
│   ├── report.py        # Geração do relatório HTML
│   └── gui.py           # Interface gráfica moderna (resultados na janela)
├── exemplos/            # Bibliotecas de teste (.bib, .csv, .ris)
├── requirements.txt
├── requirements-build.txt  # Dependências apenas de build (PyInstaller)
└── LICENSE                 # Licença MIT
```

## Licença

MIT
