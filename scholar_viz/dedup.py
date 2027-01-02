"""Detecção e mesclagem inteligente de referências duplicadas.

Critérios:
1. DOI normalizado idêntico (alta confiança).
2. Título normalizado com similaridade >= limiar (padrão 0.90) e mesmo ano
   (ou quando um dos registros não possui ano).
"""
import re
import unicodedata
from difflib import SequenceMatcher

from .models import Reference


def _norm_title(title: str) -> str:
    txt = unicodedata.normalize("NFD", title or "")
    txt = "".join(c for c in txt if unicodedata.category(c) != "Mn").lower()
    txt = re.sub(r"[^a-z0-9\s]", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def _norm_doi(doi: str) -> str:
    d = (doi or "").strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.strip()


def match_reason(a: Reference, b: Reference, threshold: float = 0.90) -> str | None:
    """Retorna o motivo do match ('DOI idêntico' ou 'Título similar (XX%)') ou None."""
    da, db = _norm_doi(a.doi), _norm_doi(b.doi)
    if da and db and da == db:
        return "DOI idêntico"
    ta, tb = _norm_title(a.title), _norm_title(b.title)
    if not ta or not tb:
        return None
    if a.year and b.year and a.year != b.year:
        return None
    ratio = SequenceMatcher(None, ta, tb).ratio()
    if ratio >= threshold:
        return f"Título similar ({int(round(ratio * 100))}%)"
    return None


def find_duplicates(refs: list, threshold: float = 0.90) -> list:
    """Retorna grupos de índices duplicados: [[(idx, motivo), ...], ...]."""
    n = len(refs)
    parent = list(range(n))
    reasons = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y, reason):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx
            reasons.setdefault((min(x, y), max(x, y)), reason)

    for i in range(n):
        for j in range(i + 1, n):
            reason = match_reason(refs[i], refs[j], threshold=threshold)
            if reason:
                union(i, j, reason)

    groups_map = {}
    for idx in range(n):
        root = find(idx)
        groups_map.setdefault(root, []).append(idx)

    result = []
    for indices in groups_map.values():
        if len(indices) < 2:
            continue
        base_reason = "Duplicata detectada"
        for (x, y), r in reasons.items():
            if x in indices and y in indices:
                base_reason = r
                break
        result.append({"indices": indices, "reason": base_reason})
    return result


def merge_two_references(primary: Reference, secondary: Reference) -> Reference:
    """Mescla dois registros mantendo os metadados mais completos e maior contagem de citações."""
    kw_seen = {k.lower() for k in primary.keywords}
    keywords = list(primary.keywords)
    for k in secondary.keywords:
        if k.lower() not in kw_seen:
            keywords.append(k)
            kw_seen.add(k.lower())

    citations = primary.citations
    if secondary.citations is not None:
        if citations is None or secondary.citations > citations:
            citations = secondary.citations

    sources = [s for s in (primary.source_file, secondary.source_file) if s]
    source_merged = ", ".join(dict.fromkeys(sources))

    notes_parts = [n for n in (primary.notes, secondary.notes) if n]
    notes_merged = "\n".join(dict.fromkeys(notes_parts))

    return Reference(
        title=primary.title if len(primary.title) >= len(secondary.title) else secondary.title,
        authors=primary.authors if len(primary.authors) >= len(secondary.authors) else secondary.authors,
        year=primary.year or secondary.year,
        venue=primary.venue or secondary.venue,
        institution=primary.institution or secondary.institution,
        citations=citations,
        keywords=keywords,
        doi=primary.doi or secondary.doi,
        abstract=primary.abstract if len(primary.abstract) >= len(secondary.abstract) else secondary.abstract,
        url=primary.url or secondary.url,
        doc_type=primary.doc_type or secondary.doc_type,
        language=primary.language or secondary.language,
        triage=primary.triage or secondary.triage,
        notes=notes_merged,
        source_file=source_merged,
    )


def deduplicate_references(refs: list, threshold: float = 0.90) -> tuple[list, int]:
    """Mescla todas as duplicatas encontradas. Retorna (lista_limpa, removidas)."""
    groups = find_duplicates(refs, threshold=threshold)
    if not groups:
        return list(refs), 0

    to_skip = set()
    replacements = {}
    for g in groups:
        idxs = sorted(g["indices"])
        merged = refs[idxs[0]]
        for idx in idxs[1:]:
            merged = merge_two_references(merged, refs[idx])
            to_skip.add(idx)
        replacements[idxs[0]] = merged

    cleaned = []
    for i, r in enumerate(refs):
        if i in to_skip:
            continue
        cleaned.append(replacements.get(i, r))
    return cleaned, len(to_skip)
