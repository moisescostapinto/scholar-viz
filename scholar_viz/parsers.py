"""Parsers para formatos acadêmicos e gerenciadores de referências:
BibTeX, RIS, CSV, TXT, Excel (xlsx/xls), incluindo Google Acadêmico, Zotero e Mendeley.
"""
import csv
import os
import re
import unicodedata

import bibtexparser
import rispy

from .models import Reference


_DOC_TYPE_MAP = {
    "article": "Artigo",
    "jour": "Artigo",
    "jfull": "Artigo",
    "journal article": "Artigo",
    "artigo": "Artigo",
    "book": "Livro",
    "ebook": "Livro",
    "livro": "Livro",
    "incollection": "Capítulo",
    "inbook": "Capítulo",
    "chap": "Capítulo",
    "book section": "Capítulo",
    "capitulo": "Capítulo",
    "inproceedings": "Conferência",
    "conference": "Conferência",
    "conf": "Conferência",
    "cpaper": "Conferência",
    "proceedings": "Conferência",
    "conference paper": "Conferência",
    "conferencia": "Conferência",
    "evento": "Evento",
    "tcc": "TCC",
    "monografia": "TCC",
    "phdthesis": "Tese/Dissertação",
    "mastersthesis": "Tese/Dissertação",
    "thesis": "Tese/Dissertação",
    "thes": "Tese/Dissertação",
    "tese": "Tese",
    "dissertacao": "Dissertação",
    "report": "Relatório",
    "techreport": "Relatório",
    "rpt": "Relatório",
    "preprint": "Preprint",
    "misc": "Outro",
    "gen": "Outro",
}


def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )


def _clean(text: str) -> str:
    """Remove chaves do BibTeX e espaços extras."""
    text = re.sub(r"[{}]", "", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _clean_doi(raw: str) -> str:
    val = _clean(raw)
    if not val:
        return ""
    val = re.sub(r"^https?://(dx\.)?doi\.org/", "", val, flags=re.IGNORECASE)
    val = re.sub(r"^doi:\s*", "", val, flags=re.IGNORECASE)
    return val.strip()


def _norm_doc_type(raw: str) -> str:
    cleaned = _clean(raw)
    if not cleaned:
        return ""
    key = _strip_accents(cleaned).lower()
    return _DOC_TYPE_MAP.get(key, cleaned.capitalize())


def _norm_language(raw: str) -> str:
    cleaned = _clean(raw).lower()
    if not cleaned:
        return ""
    aliases = {
        "pt": "Português",
        "pt-br": "Português",
        "por": "Português",
        "portuguese": "Português",
        "português": "Português",
        "en": "Inglês",
        "en-us": "Inglês",
        "en-gb": "Inglês",
        "eng": "Inglês",
        "english": "Inglês",
        "inglês": "Inglês",
        "es": "Espanhol",
        "spa": "Espanhol",
        "spanish": "Espanhol",
        "espanhol": "Espanhol",
        "fr": "Francês",
        "fra": "Francês",
        "french": "Francês",
        "francês": "Francês",
    }
    return aliases.get(cleaned, cleaned.upper() if len(cleaned) <= 3 else cleaned.capitalize())


def _parse_year(value) -> int | None:
    if value is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(value))
    return int(m.group(0)) if m else None


def _parse_citations(value) -> int | None:
    if value is None:
        return None
    digits = re.sub(r"\D", "", str(value))
    return int(digits) if digits else None


def _norm_name(name: str) -> str:
    """Converte 'Silva, João' para 'João Silva'."""
    name = _clean(name)
    if "," in name:
        last, first = name.split(",", 1)
        name = f"{first.strip()} {last.strip()}"
    return name


def _split_bibtex_authors(raw: str) -> list:
    return [_norm_name(a) for a in re.split(r"\s+and\s+", raw or "") if a.strip()]


def _split_keywords(raw) -> list:
    if not raw:
        return []
    if isinstance(raw, list):
        return [_clean(str(k)) for k in raw if str(k).strip()]
    return [_clean(k) for k in re.split(r"[;,]", str(raw)) if k.strip()]


def _entry_get(entry, key: str, default=""):
    """Lê um campo ignorando a diferença de API do bibtexparser v1 (string) e v2 (Field)."""
    value = entry.get(key, default)
    return getattr(value, "value", value)


def parse_bibtex(path: str) -> list:
    with open(path, encoding="utf-8", errors="replace") as f:
        content = f.read()
    if hasattr(bibtexparser, "load"):  # API v1
        library = bibtexparser.loads(content)
    else:                              # API v2
        library = bibtexparser.parse_string(content)
    src = os.path.basename(path)
    refs = []
    for entry in library.entries:
        etype = getattr(entry, "entry_type", None) or entry.get("ENTRYTYPE", "")
        refs.append(Reference(
            title=_clean(_entry_get(entry, "title")),
            authors=_split_bibtex_authors(_entry_get(entry, "author")),
            year=_parse_year(_entry_get(entry, "year")),
            venue=_clean(_entry_get(entry, "journal") or _entry_get(entry, "booktitle")),
            institution=_clean(_entry_get(entry, "institution")
                               or _entry_get(entry, "organization")
                               or _entry_get(entry, "school")),
            citations=_parse_citations(_entry_get(entry, "citations") or _entry_get(entry, "note_citations")),
            keywords=_split_keywords(_entry_get(entry, "keywords")),
            doi=_clean_doi(_entry_get(entry, "doi")),
            abstract=_clean(_entry_get(entry, "abstract")),
            url=_clean(_entry_get(entry, "url")),
            doc_type=_norm_doc_type(etype),
            language=_norm_language(_entry_get(entry, "language") or _entry_get(entry, "langid")),
            source_file=src,
        ))
    return refs


def parse_ris(path: str) -> list:
    with open(path, encoding="utf-8", errors="replace") as f:
        entries = rispy.load(f)
    src = os.path.basename(path)
    refs = []
    for entry in entries:
        year = entry.get("year") or entry.get("publication_date") or entry.get("primary_date")
        urls = entry.get("urls") or []
        url = entry.get("url") or (urls[0] if isinstance(urls, list) and urls else "")
        refs.append(Reference(
            title=_clean(entry.get("title", "")),
            authors=[_norm_name(a) for a in entry.get("author", [])],
            year=_parse_year(year),
            venue=_clean(entry.get("secondary_title") or entry.get("journal_name") or ""),
            institution=_clean(entry.get("institution", "")),
            keywords=_split_keywords(entry.get("keywords", [])),
            doi=_clean_doi(entry.get("doi", "")),
            abstract=_clean(entry.get("abstract", "")),
            url=_clean(url),
            doc_type=_norm_doc_type(entry.get("type_of_reference", "")),
            language=_norm_language(entry.get("language", "")),
            source_file=src,
        ))
    return refs


# Sinônimos de colunas aceitos em planilhas (sem acentos, minúsculas).
# Inclui os layouts de exportação CSV do Google Acadêmico, Zotero e Mendeley.
_COLUMN_ALIASES = {
    "title": {"title", "titulo"},
    "authors": {"authors", "author", "autores"},
    "year": {"year", "ano", "date", "publication date", "ano de publicacao"},
    "venue": {"venue", "publication", "journal", "periodico", "local", "conference",
              "publication title", "source", "book title", "periodical"},
    "citations": {"citations", "citacoes", "cited by", "num_citations",
                  "citation count", "times cited"},
    "institution": {"institution", "instituicao", "organization", "organizacao",
                    "university", "universidade", "affiliation", "afiliacao"},
    "country": {"country", "pais", "country code", "codigo do pais", "país"},
    "keywords": {"keywords", "palavras-chave", "topicos", "manual tags", "automatic tags", "tags"},
    "doi": {"doi"},
    "abstract": {"abstract", "abstract note", "resumo", "summary"},
    "url": {"url", "link", "href"},
    "doc_type": {"type", "item type", "doc type", "document type", "tipo", "tipo de documento"},
    "language": {"language", "idioma", "lang"},
}


def _map_columns(header: list) -> dict:
    mapping = {}
    for col in header:
        norm = _strip_accents(str(col).strip().lower())
        for field, aliases in _COLUMN_ALIASES.items():
            if norm in aliases and field not in mapping:
                mapping[field] = col
    return mapping


def _refs_de_tabela(fieldnames: list, rows: list, source_file: str = "") -> list:
    """Constrói referências a partir de cabeçalho + linhas (dict col -> valor)."""
    mapping = _map_columns(fieldnames)
    if "title" not in mapping:
        raise ValueError(
            "Planilha sem coluna de título reconhecida. Colunas encontradas: "
            + ", ".join(str(c) for c in fieldnames)
        )
    refs = []
    for row in rows:
        get = lambda field: row.get(mapping[field], "") if field in mapping else ""
        title = _clean(get("title"))
        if not title:
            continue
        authors_raw = get("authors")
        authors = [_norm_name(a) for a in re.split(r"[;|]", str(authors_raw or "")) if a.strip()] \
            if authors_raw else []
        refs.append(Reference(
            title=title,
            authors=authors,
            year=_parse_year(get("year")),
            venue=_clean(get("venue")),
            institution=_clean(get("institution")),
            country=_clean(get("country")),
            citations=_parse_citations(get("citations")),
            keywords=_split_keywords(get("keywords")),
            doi=_clean_doi(get("doi")),
            abstract=_clean(get("abstract")),
            url=_clean(get("url")),
            doc_type=_norm_doc_type(get("doc_type")),
            language=_norm_language(get("language")),
            source_file=source_file,
        ))
    return refs


def parse_csv(path: str) -> list:
    with open(path, encoding="utf-8-sig", newline="", errors="replace") as f:
        reader = csv.DictReader(f)
        return _refs_de_tabela(reader.fieldnames or [], list(reader), os.path.basename(path))


def parse_excel(path: str) -> list:
    """Lê a primeira planilha de um arquivo .xlsx (openpyxl) ou .xls (xlrd)."""
    ext = path.rsplit(".", 1)[-1].lower()
    if ext == "xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        rows = [list(r) for r in workbook.active.iter_rows(values_only=True)]
        workbook.close()
    else:
        import xlrd
        book = xlrd.open_workbook(path)
        sheet = book.sheet_by_index(0)
        rows = [sheet.row_values(i) for i in range(sheet.nrows)]
    if not rows:
        raise ValueError("Planilha vazia.")
    header = [str(h) if h is not None else "" for h in rows[0]]
    dados = [
        {header[i]: row[i] for i in range(min(len(header), len(row)))}
        for row in rows[1:]
    ]
    return _refs_de_tabela(header, dados, os.path.basename(path))


def parse_txt(path: str) -> list:
    """Arquivo de texto: uma referência por linha.

    Formato:  Título | Autores | Ano | Local | Instituição | Citações | DOI | Resumo
    (campos separados por "|" ou tabulação; apenas o título é obrigatório.
    Autores separados por ";". Linhas iniciadas com "#" são comentários.)
    """
    src = os.path.basename(path)
    refs = []
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or linha.startswith("#"):
                continue
            if "|" in linha:
                partes = [p.strip() for p in linha.split("|")]
            elif "\t" in linha:
                partes = [p.strip() for p in linha.split("\t")]
            else:
                partes = [linha]
            refs.append(Reference(
                title=_clean(partes[0]),
                authors=[_norm_name(a) for a in re.split(r"\s*;\s*", partes[1]) if a.strip()]
                if len(partes) > 1 and partes[1] else [],
                year=_parse_year(partes[2]) if len(partes) > 2 else None,
                venue=_clean(partes[3]) if len(partes) > 3 else "",
                institution=_clean(partes[4]) if len(partes) > 4 else "",
                citations=_parse_citations(partes[5]) if len(partes) > 5 else None,
                doi=_clean_doi(partes[6]) if len(partes) > 6 else "",
                abstract=_clean(partes[7]) if len(partes) > 7 else "",
                source_file=src,
            ))
    return refs


_PARSERS = {
    ".bib": parse_bibtex,
    ".ris": parse_ris,
    ".csv": parse_csv,
    ".txt": parse_txt,
    ".xlsx": parse_excel,
    ".xls": parse_excel,
}


def load_references(path: str) -> list:
    """Carrega referências detectando o formato pela extensão do arquivo."""
    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
    parser = _PARSERS.get(ext)
    if parser is None:
        raise ValueError(
            f"Formato '{ext or '?'}' não suportado. Use .bib, .ris, .csv, .txt, "
            ".xlsx ou .xls (exportações do Google Acadêmico, Zotero ou Mendeley)."
        )
    refs = parser(path)
    if not refs:
        raise ValueError("Nenhuma referência encontrada no arquivo.")
    return refs


def load_multiple_references(paths: list) -> list:
    """Carrega e combina referências de múltiplos arquivos."""
    combined = []
    for p in paths:
        combined.extend(load_references(p))
    return combined
