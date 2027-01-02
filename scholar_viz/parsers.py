"""Parsers para os formatos de exportação do Google Acadêmico: BibTeX, RIS e CSV."""
import csv
import re
import unicodedata

import bibtexparser
import rispy

from .models import Reference


def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )


def _clean(text: str) -> str:
    """Remove chaves do BibTeX e espaços extras."""
    text = re.sub(r"[{}]", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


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
    with open(path, encoding="utf-8") as f:
        content = f.read()
    if hasattr(bibtexparser, "load"):  # API v1
        library = bibtexparser.loads(content)
    else:                              # API v2
        library = bibtexparser.parse_string(content)
    refs = []
    for entry in library.entries:
        refs.append(Reference(
            title=_clean(_entry_get(entry, "title")),
            authors=_split_bibtex_authors(_entry_get(entry, "author")),
            year=_parse_year(_entry_get(entry, "year")),
            venue=_clean(_entry_get(entry, "journal") or _entry_get(entry, "booktitle")),
            institution=_clean(_entry_get(entry, "institution")
                               or _entry_get(entry, "organization")
                               or _entry_get(entry, "school")),
            keywords=_split_keywords(_entry_get(entry, "keywords")),
        ))
    return refs


def parse_ris(path: str) -> list:
    with open(path, encoding="utf-8") as f:
        entries = rispy.load(f)
    refs = []
    for entry in entries:
        year = entry.get("year") or entry.get("publication_date") or entry.get("primary_date")
        refs.append(Reference(
            title=_clean(entry.get("title", "")),
            authors=[_norm_name(a) for a in entry.get("author", [])],
            year=_parse_year(year),
            venue=_clean(entry.get("secondary_title") or entry.get("journal_name") or ""),
            institution=_clean(entry.get("institution", "")),
            keywords=_split_keywords(entry.get("keywords", [])),
        ))
    return refs


# Sinônimos de colunas aceitos no CSV (sem acentos, minúsculas)
_COLUMN_ALIASES = {
    "title": {"title", "titulo"},
    "authors": {"authors", "author", "autores"},
    "year": {"year", "ano"},
    "venue": {"venue", "publication", "journal", "periodico", "local", "conference"},
    "citations": {"citations", "citacoes", "cited by", "num_citations"},
    "institution": {"institution", "instituicao", "organization", "organizacao",
                    "university", "universidade"},
    "keywords": {"keywords", "palavras-chave", "topicos"},
}


def _map_columns(header: list) -> dict:
    mapping = {}
    for col in header:
        norm = _strip_accents(col.strip().lower())
        for field, aliases in _COLUMN_ALIASES.items():
            if norm in aliases and field not in mapping:
                mapping[field] = col
    return mapping


def parse_csv(path: str) -> list:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        mapping = _map_columns(reader.fieldnames or [])
        if "title" not in mapping:
            raise ValueError(
                "CSV sem coluna de título reconhecida. Colunas encontradas: "
                + ", ".join(reader.fieldnames or [])
            )
        refs = []
        for row in reader:
            get = lambda field: row.get(mapping[field], "") if field in mapping else ""
            authors_raw = get("authors")
            authors = [_norm_name(a) for a in re.split(r"[;|]", authors_raw) if a.strip()] \
                if authors_raw else []
            refs.append(Reference(
                title=_clean(get("title")),
                authors=authors,
                year=_parse_year(get("year")),
                venue=_clean(get("venue")),
                institution=_clean(get("institution")),
                citations=_parse_citations(get("citations")),
                keywords=_split_keywords(get("keywords")),
            ))
    return refs


_PARSERS = {".bib": parse_bibtex, ".ris": parse_ris, ".csv": parse_csv}


def load_references(path: str) -> list:
    """Carrega referências detectando o formato pela extensão do arquivo."""
    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
    parser = _PARSERS.get(ext)
    if parser is None:
        raise ValueError(
            f"Formato '{ext or '?'}' não suportado. Use arquivos .bib, .ris ou .csv "
            "exportados do Google Acadêmico."
        )
    refs = parser(path)
    if not refs:
        raise ValueError("Nenhuma referência encontrada no arquivo.")
    return refs
