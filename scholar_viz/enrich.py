"""Enriquecimento opcional de metadados via OpenAlex e CrossRef (stdlib).

Totalmente desligado por padrão: só faz requisições HTTP quando o usuário
aciona explicitamente a ação na interface ou CLI.
"""
import json
import re
import urllib.parse
import urllib.request

from .models import Reference

USER_AGENT = "ScholarViz/2.0 (+https://github.com/moisescostapinto/scholar-viz)"


def _default_get_json(url: str, timeout: float = 8.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _rebuild_abstract(inverted_index: dict | None) -> str:
    """Reconstrói resumo do formato abstract_inverted_index do OpenAlex."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pos_map = {}
    for word, positions in inverted_index.items():
        if isinstance(positions, list):
            for pos in positions:
                pos_map[pos] = word
    if not pos_map:
        return ""
    return " ".join(pos_map[i] for i in sorted(pos_map)).strip()


def _clean_doi(doi: str) -> str:
    d = (doi or "").strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d, flags=re.IGNORECASE)
    return re.sub(r"^doi:\s*", "", d, flags=re.IGNORECASE).strip()


def _apply_openalex_work(ref: Reference, work: dict) -> list[str]:
    updated = []
    if not ref.doi and work.get("doi"):
        ref.doi = _clean_doi(work["doi"])
        updated.append("DOI")
    cited = work.get("cited_by_count")
    if isinstance(cited, int) and (ref.citations is None or cited > ref.citations):
        ref.citations = cited
        updated.append("citações")
    if not ref.abstract and work.get("abstract_inverted_index"):
        ab = _rebuild_abstract(work["abstract_inverted_index"])
        if ab:
            ref.abstract = ab
            updated.append("resumo")
    if not ref.keywords:
        concepts = [c.get("display_name", "") for c in (work.get("concepts") or [])[:6] if c.get("display_name")]
        if concepts:
            ref.keywords = concepts
            updated.append("palavras-chave")
    if not ref.url:
        loc = work.get("primary_location") or {}
        url = loc.get("landing_page_url") or work.get("id") or ""
        if url:
            ref.url = url
            updated.append("URL")
    if not ref.venue:
        loc = work.get("primary_location") or {}
        src = (loc.get("source") or {}).get("display_name") or ""
        if src:
            ref.venue = src
            updated.append("local")
    if not ref.year and work.get("publication_year"):
        ref.year = int(work["publication_year"])
        updated.append("ano")
    if not ref.language and work.get("language"):
        ref.language = str(work["language"]).upper()
        updated.append("idioma")
    return updated


def _apply_crossref_msg(ref: Reference, msg: dict) -> list[str]:
    updated = []
    if not ref.doi and msg.get("DOI"):
        ref.doi = _clean_doi(msg["DOI"])
        updated.append("DOI")
    cited = msg.get("is-referenced-by-count")
    if isinstance(cited, int) and (ref.citations is None or cited > ref.citations):
        ref.citations = cited
        updated.append("citações")
    if not ref.venue:
        container = msg.get("container-title") or []
        if isinstance(container, list) and container:
            ref.venue = str(container[0]).strip()
            updated.append("local")
    if not ref.url and msg.get("URL"):
        ref.url = str(msg["URL"]).strip()
        updated.append("URL")
    if not ref.abstract and msg.get("abstract"):
        ab = re.sub(r"<[^>]+>", " ", str(msg["abstract"]))
        ab = re.sub(r"\s+", " ", ab).strip()
        if ab:
            ref.abstract = ab
            updated.append("resumo")
    return updated


def enrich_reference(ref: Reference, fetcher=None) -> list[str]:
    """Tenta completar metadados ausentes de uma referência via OpenAlex e CrossRef.

    Retorna a lista de campos preenchidos/atualizados.
    """
    get_json = fetcher or _default_get_json
    fields_updated = []
    doi = _clean_doi(ref.doi)

    # 1. OpenAlex (por DOI ou busca por título)
    try:
        if doi:
            url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi, safe='')}"
            work = get_json(url)
            if isinstance(work, dict) and work.get("id"):
                fields_updated.extend(_apply_openalex_work(ref, work))
        elif ref.title:
            q = urllib.parse.quote(ref.title)
            url = f"https://api.openalex.org/works?search={q}&per-page=1"
            data = get_json(url)
            results = data.get("results") or []
            if results:
                fields_updated.extend(_apply_openalex_work(ref, results[0]))
    except Exception:
        pass

    # 2. CrossRef (fallback quando ainda falta DOI, citações ou local)
    doi = _clean_doi(ref.doi)
    if doi and (ref.citations is None or not ref.venue or not ref.url):
        try:
            url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
            data = get_json(url)
            msg = data.get("message") if isinstance(data, dict) else None
            if isinstance(msg, dict):
                fields_updated.extend(_apply_crossref_msg(ref, msg))
        except Exception:
            pass

    return list(dict.fromkeys(fields_updated))


def enrich_references(refs: list, progress_cb=None, fetcher=None) -> dict:
    """Enriquece uma lista de referências. Retorna resumo {'total', 'atualizadas', 'campos'}."""
    total = len(refs)
    atualizadas = 0
    campos = 0
    for idx, ref in enumerate(refs, start=1):
        changed = enrich_reference(ref, fetcher=fetcher)
        if changed:
            atualizadas += 1
            campos += len(changed)
        if progress_cb:
            progress_cb(idx, total, ref.title, changed)
    return {"total": total, "atualizadas": atualizadas, "campos": campos}
