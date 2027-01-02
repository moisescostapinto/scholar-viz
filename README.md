<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/readme-banner-escuro.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/readme-banner-claro.png">
    <img alt="Scholar Viz: visualização bibliográfica offline" src="assets/brand/readme-banner-claro.png" width="100%">
  </picture>
</p>

# Scholar Viz v2.2.0

Aplicativo de desktop (Linux, Windows e macOS) para análise bibliométrica interativa a partir de bibliotecas exportadas do Google Acadêmico, **Zotero**, **Mendeley** ou planilhas acadêmicas.

> **Importante:** o Google Acadêmico proíbe download automatizado em seus Termos de Serviço. O Scholar Viz **não faz scraping**: você importa seus arquivos manualmente e todo o restante funciona **100% offline por padrão**. Consultas online (enriquecimento de metadados e análises por IA) acontecem apenas quando acionadas explicitamente por você.

## Novidades da versão 2.2.0

- **Visual Editorial Clean e fontes embutidas:** interface modernizada com controles arredondados (botões, entradas, abas estilo *underline* e barras de rolagem finas), cabeçalho mais compacto com badge de versão, ícones minimalistas nos KPIs, métricas secundárias em *pills*, paleta claro/escuro refinada e fontes **DM Sans** e **Plus Jakarta Sans** embutidas (licença OFL) para consistência entre Linux, Windows e macOS.
- **Edição por variável na aba `Referências`:** ao clicar em uma referência, o painel de detalhes oferece botão **Editar** individual em cada campo (título, autores, ano, local/veículo, tipo publicação/evento/acadêmico como TCC/Dissertação/Tese, instituição, país, citações, palavras-chave, DOI, URL, PDF OA, idioma, fonte e resumo).
- **Coluna `Excluir` na aba `Referências`:** checkboxes por linha (antes da coluna `Título`) com seleção individual ou total para remoção da base com confirmação.
- **Botão `Adicionar Ref.`:** inclusão manual de uma referência por vez em `1. Fonte de dados`, na barra da aba `Referências` e no menu `Arquivo > Adicionar referência manual…` (arquivos em lote continuam em `1. Fonte de dados`).
- **Deduplicação seletiva:** ao clicar em `Deduplicar`, uma pop-up lista os grupos encontrados com opção de **Selecionar tudo** ou marcar grupos específicos, mesclando e preservando a maior quantidade de informações (incluindo `country` e `oa_url`).
- **Gráfico `Rede de coautoria` removido da aba `Gráficos`:** a visualização dedicada continua disponível na aba **Rede interativa**.

### Destaques da versão 2.1.0

- **Barra lateral em menus dropdown (recolhíveis):** `1. Fonte de dados` abre sempre expandido ao iniciar, enquanto `2. Saída e exportações` e `3. Filtros` iniciam recolhidos com seta à direita para expandir.
- **Conexão de IA centralizada no menu `Ferramentas`:** acesse `Ferramentas > Configurar IA (API key)…` (com suporte aos modelos mais recentes e botão `Atualizar modelos`).
- **Nova aba `Citações`:** reúne 6 gráficos dedicados ao impacto (Mais citadas, Autores mais citados, Citações por ano, Citações por país, Mapa de citações por país na projeção **Equal Earth** e Termos mais citados), também incluídos nos relatórios HTML e PDF offline.

## Principais funcionalidades

- **Abas organizadas:**
  - **Gráficos:** Publicações por ano (`Top: Tudo` por padrão), Autores mais publicados, Termos frequentes, Nuvem de palavras (com exportação em PNG e `.txt` no formato `palavra, numero`) e Periódicos e eventos.
  - **Citações:** os 6 gráficos de impacto descritos acima, incluindo o mapa-múndi interativo na projeção **Equal Earth**.
  - **Análise Avançada:** Dispersão Citações × Ano, Evolução temática por ano, Heatmap Autor × Ano, Lei de Bradford, Lei de Lotka, Coocorrência de palavras-chave e Nuvem comparativa entre períodos.
  - **Rede interativa:** 3 modos (*Coautoria*, *Palavras-chave*, *Instituições*), comunidades automáticas, zoom/pan/arraste livre, busca, vínculo mínimo e slider temporal com Play/Pause.
  - **Referências:** tabela ordenável com coluna **Excluir** (seleção individual ou total para remoção da base), botão **Adicionar Ref.** (também disponível em `1. Fonte de dados` para inclusão individual; arquivos em lote entram em `1. Fonte de dados`), painel de detalhes com botão **Editar** em cada variável (título, autores, ano, local, tipo publicação/evento/acadêmico como TCC/Dissertação/Tese, instituição, país, citações, palavras-chave, DOI, URL, PDF OA, idioma, fonte e resumo), DOI/URL clicável, botão **Abrir PDF (OA)**, triagem (*Incluir / Talvez / Excluir*), notas e cópia de citação (ABNT, APA, Chicago, IEEE) em 1 clique.
- **Interatividade nativa em todos os gráficos:** hover tooltip com valor exato e `%`, cross-filtering por clique, seletor **Top N**, **Escala log**, **Tela cheia** e **Baixar PNG (150 DPI)**.
- **KPIs e métricas:** Referências, Autores, Período, Citações, Média cit., Índice h, i10, Média de autores, % de coautoria e Crescimento (CAGR).
- **Enriquecimento multifonte opcional (10 fontes):** OpenAlex e CrossRef (sempre pré-marcados no seletor), Semantic Scholar (chave gratuita opcional), DataCite, Unpaywall (PDF OA por e-mail), Europe PMC (PubMed), arXiv, DBLP, SciELO (ArticleMeta via PID) e Oasisbr / BDTD (IBICT).
- **IA contextual opcional (API key):** OpenAI (ChatGPT), Anthropic (Claude), Google (Gemini), DeepSeek, Qwen, Maritaca AI, Groq, OpenRouter e provedores compatíveis com OpenAI (Ollama/LM Studio). Análises abaixo de cada gráfico com **Leia mais**, **Copiar texto** e exportação opcional para HTML e PDF.
- **Exportações e projetos:**
  - **Relatório HTML interativo offline** (filtros ao vivo, gráficos SVG, rede, tabela ordenável, cards de IA e mapa Equal Earth).
  - **Relatório PDF multipágina** (capa com indicadores gerais + 1 gráfico por página com análise).
  - **Exportar citações** (ABNT, APA, Chicago, IEEE).
  - **Exportar recorte** limpo (`.bib`, `.ris`, `.csv`, `.xlsx`, incluindo coluna `PDF (OA)`).
  - **Projetos salvos `.sviz`** (`Ctrl+S` / `Ctrl+O`) preservando filtros, triagem, notas, tema e análises de IA (chaves de API nunca são gravadas no projeto).
- **Importação múltipla e deduplicação seletiva:** mescle vários arquivos em lote (`+ Mesclar` em `1. Fonte de dados`) ou adicione itens individuais (`Adicionar Ref.`). Ao clicar em `Deduplicar`, uma pop-up lista os grupos encontrados para que você selecione todos ou apenas os desejados, mesclando preservando a maior quantidade de informações.
- **Atualização automática:** menu `Ajuda > Atualização` e checagem silenciosa de novas releases e commits em `main`.
- **Rolagem global fluida** com a rodinha do mouse nas abas `Gráficos`, `Citações`, `Análise Avançada` e na barra lateral.
- **Tema claro e escuro** alternável no canto superior direito.

## Download e instalação (Releases do GitHub)

Baixe o instalador da sua plataforma na página de **[Releases](https://github.com/moisescostapinto/scholar-viz/releases/latest)**:

| Plataforma | Arquivo | Como instalar |
|---|---|---|
| **Linux (Ubuntu/Debian)** | `scholar-viz_2.2.0_all.deb` | `sudo apt install ./scholar-viz_2.2.0_all.deb` |
| **Linux (portátil)** | `ScholarViz-v2.2.0-linux-x86_64.tar.gz` | Extraia e execute `./ScholarViz/ScholarViz` |
| **Windows (instalador)** | `ScholarViz-v2.2.0-windows-setup.exe` | Dê duplo clique e siga o assistente (Inno Setup) |
| **Windows (portátil)** | `ScholarViz-v2.2.0-windows-x64.zip` | Extraia e execute `ScholarViz\ScholarViz.exe` |
| **macOS (instalador)** | `ScholarViz-v2.2.0-macos.dmg` | Abra o `.dmg` e arraste `ScholarViz.app` para `Aplicativos` |
| **macOS (portátil)** | `ScholarViz-v2.2.0-macos.zip` | Extraia e abra `ScholarViz.app` |

> **Observação sobre segurança:** os executáveis desta versão não possuem assinatura digital paga (Apple Developer / Authenticode). Na primeira abertura, o Windows SmartScreen ou o macOS Gatekeeper podem exibir um aviso pedindo confirmação para executar.

## Instalação a partir do código-fonte

### Requisitos
- Python 3.10 ou superior
- Tkinter (incluído no Windows/macOS; no Linux: `sudo apt install python3-tk`)

### Linux / macOS
```bash
git clone https://github.com/moisescostapinto/scholar-viz.git
cd scholar-viz
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

### Windows
```powershell
git clone https://github.com/moisescostapinto/scholar-viz.git
cd scholar-viz
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Como usar

1. Expanda **`1. Fonte de dados`** (já aberto ao iniciar) e clique em **Selecionar…** ou **+ Mesclar** para importar arquivos `.bib`, `.ris`, `.csv`, `.txt`, `.xlsx` ou `.xls`.
2. (Opcional) Use **Deduplicar** para mesclar registros repetidos ou **Enriquecer ↗** para completar metadados nas fontes selecionadas (OpenAlex e CrossRef vêm sempre pré-marcados).
3. Clique em **Gerar visualizações** e navegue entre **Gráficos**, **Citações**, **Análise Avançada**, **Rede interativa** e **Referências**.
4. Clique na seta à direita de **`2. Saída e exportações`** para salvar HTML, PNGs, PDF multipágina, citações (ABNT, APA, Chicago, IEEE) ou o recorte limpo.
5. Clique na seta à direita de **`3. Filtros`** para filtrar por título, autor, instituição, termo, faixa de anos, citações mínimas, veículo, tipo, idioma ou triagem.
6. Para gerar análises contextuais por IA abaixo de cada gráfico, configure sua chave em **`Ferramentas > Configurar IA (API key)…`**.

### Menu superior
- **Arquivo:** Nova janela (`Ctrl+N`), Abrir/Salvar projeto `.sviz` (`Ctrl+O` / `Ctrl+S`), Adicionar/mesclar arquivos, Exportar recorte, Exportar relatório PDF e Sair.
- **Ferramentas:** Configurar IA (API key), Analisar todos os gráficos com IA, Detectar e mesclar duplicatas, Enriquecer metadados online e Abrir relatório HTML interativo.
- **Ajuda:** Manual, Atualização e Sobre (com link direto para o repositório).

## Linha de comando (CLI)

```bash
python cli.py exemplos/exemplo.bib
python cli.py exemplos/exemplo.csv -o relatorio.html --png-dir graficos/
python cli.py biblioteca.csv --autor "silva" --citacao abnt --saida-citacoes referencias_abnt.txt
```

## Formatos aceitos

| Formato | Extensão | Observações |
|---|---|---|
| BibTeX | `.bib` | Google Acadêmico, Zotero, Mendeley |
| RIS | `.ris` | Zotero, Mendeley, EndNote |
| CSV | `.csv` | Detecta colunas em português e inglês (inclui `country`/`país` quando presente) |
| Excel | `.xlsx`, `.xls` | Primeira planilha; mesmo mapeamento do CSV |
| Texto | `.txt` | `Título | Autores | Ano | Local | Instituição | Citações` |
| Projeto | `.sviz` | Sessão salva com filtros, triagem, notas, tema e análises de IA |

## Gerando instaladores localmente

### PyInstaller (Linux, Windows ou macOS)
```bash
pip install -r requirements.txt -r requirements-build.txt
python build.py
```

### Pacote `.deb` (Ubuntu/Debian)
```bash
bash packaging/build-deb.sh
# gera dist-deb/scholar-viz_2.2.0_all.deb
sudo apt install ./dist-deb/scholar-viz_2.2.0_all.deb
```

### Releases automáticos (GitHub Actions)
O workflow `.github/workflows/release.yml` compila e publica automaticamente os instaladores de Linux (`.deb` e `.tar.gz`), Windows (`.exe` Inno Setup e `.zip`) e macOS (`.dmg` e `.zip`) ao enviar uma tag `v*` (ex.: `git tag -a v2.2.0 -m "Scholar Viz v2.2.0" && git push origin v2.2.0`) ou ao acionar **Actions > Run workflow**.

## Licença

MIT. Consulte [LICENSE](LICENSE).
