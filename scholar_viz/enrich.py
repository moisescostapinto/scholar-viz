"""Enriquecimento opcional multifonte de metadados bibliográficos (stdlib).

Totalmente desligado por padrão: só faz requisições HTTP quando o usuário
aciona explicitamente a ação na interface ou CLI. Nunca sobrescreve campos
já preenchidos (exceto atualizar contagem de citações se o novo valor for maior).
"""
from difflib import SequenceMatcher
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .models import Reference
from .parsers import _norm_doc_type as _parser_norm_doc_type
from .parsers import _norm_language as _parser_norm_language

USER_AGENT = "ScholarViz/2.0 (+https://github.com/moisescostapinto/scholar-viz)"

# Fontes pré-marcadas por padrão no seletor da interface
DEFAULT_SOURCES = ("openalex", "crossref")

# Registro ordenado por prioridade de consulta
ENRICH_SOURCES = {
    "openalex": {
        "label": "OpenAlex",
        "group": "Multidisciplinares e acesso aberto",
        "default": True,
        "needs_email": False,
        "optional_key": False,
        "note": "DOI, citações, resumo, palavras-chave, instituição, PDF (OA), idioma",
    },
    "crossref": {
        "label": "CrossRef",
        "group": "Multidisciplinares e acesso aberto",
        "default": True,
        "needs_email": False,
        "optional_key": False,
        "note": "DOI, citações, periódico, resumo, tipo, afiliação, URL",
    },
    "semantic_scholar": {
        "label": "Semantic Scholar",
        "group": "Multidisciplinares e acesso aberto",
        "default": False,
        "needs_email": False,
        "optional_key": True,
        "note": "Resumo, citações, autores, periódico, PDF (OA) (chave gratuita opcional)",
    },
    "datacite": {
        "label": "DataCite",
        "group": "Multidisciplinares e acesso aberto",
        "default": False,
        "needs_email": False,
        "optional_key": False,
        "note": "DOIs de teses, relatórios, livros, datasets e repositórios",
    },
    "unpaywall": {
        "label": "Unpaywall",
        "group": "Multidisciplinares e acesso aberto",
        "default": False,
        "needs_email": True,
        "optional_key": False,
        "note": "Localiza PDF/versão em acesso aberto por DOI (exige e-mail)",
    },
    "europe_pmc": {
        "label": "Europe PMC (PubMed)",
        "group": "Por área e preprints",
        "default": False,
        "needs_email": False,
        "optional_key": False,
        "note": "Saúde e biológicas: resumo, MeSH, citações, afiliação, PDF (OA)",
    },
    "arxiv": {
        "label": "arXiv",
        "group": "Por área e preprints",
        "default": False,
        "needs_email": False,
        "optional_key": False,
        "note": "Preprints (computação, física, matemática): resumo, PDF, categorias",
    },
    "dblp": {
        "label": "DBLP",
        "group": "Por área e preprints",
        "default": False,
        "needs_email": False,
        "optional_key": False,
        "note": "Computação e tecnologia: periódico/evento, ano, DOI, URL",
    },
    "scielo": {
        "label": "SciELO (ArticleMeta)",
        "group": "Brasil e América Latina",
        "default": False,
        "needs_email": False,
        "optional_key": False,
        "note": "Por PID SciELO (DOI 10.1590/S… ou URL SciELO): resumo, afiliação, OA",
    },
    "oasisbr": {
        "label": "Oasisbr / BDTD (IBICT)",
        "group": "Brasil e América Latina",
        "default": False,
        "needs_email": False,
        "optional_key": False,
        "note": "Teses, dissertações e artigos brasileiros em acesso aberto",
    },
}


def get_default_source_keys() -> list[str]:
    return [k for k, meta in ENRICH_SOURCES.items() if meta["default"]]


def _default_get_json(url: str, timeout: float = 8.0, headers: dict | None = None) -> dict:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _default_get_text(url: str, timeout: float = 8.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _call_json(fetcher, url: str, headers: dict | None = None):
    if fetcher is None:
        return _default_get_json(url, headers=headers)
    if headers:
        try:
            return fetcher(url, headers=headers)
        except TypeError:
            return fetcher(url)
    return fetcher(url)


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", str(raw or ""))
    return re.sub(r"\s+", " ", text).strip()


def _norm_text(raw: str) -> str:
    s = unicodedata.normalize("NFD", str(raw or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _titles_match(target: str, candidate: str, threshold: float = 0.78) -> bool:
    t = _norm_text(target)
    c = _norm_text(candidate)
    if not t or not c:
        return False
    if t == c or (len(t) >= 20 and (t in c or c in t)):
        return True
    ratio = SequenceMatcher(None, t, c).ratio()
    if ratio >= threshold:
        return True
    tw = set(t.split())
    cw = set(c.split())
    if len(tw) >= 4 and len(cw) >= 4:
        overlap = len(tw & cw) / max(len(tw), len(cw))
        return overlap >= 0.80
    return False


def _clean_doi(doi: str) -> str:
    d = (doi or "").strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d, flags=re.IGNORECASE)
    return re.sub(r"^doi:\s*", "", d, flags=re.IGNORECASE).strip()


def _extract_arxiv_id(ref: Reference) -> str:
    doi = _clean_doi(ref.doi)
    m = re.search(r"10\.48550/arXiv\.([A-Za-z0-9.\-/]+)", doi, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()
    url = ref.url or ""
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([A-Za-z0-9.\-/]+?)(?:\.pdf)?(?:[?#]|$)", url, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return ""


def _extract_scielo_pid(ref: Reference) -> str:
    doi = _clean_doi(ref.doi)
    m = re.match(r"^10\.1590/(S[0-9A-Za-z\-]+)$", doi, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    for candidate in (ref.url, ref.oa_url):
        if not candidate:
            continue
        m = re.search(r"[?&]pid=(S[0-9A-Za-z\-]+)", candidate, flags=re.IGNORECASE)
        if m:
            return m.group(1)
        m = re.search(r"scielo\.[^/]+/j/[^/]+/a/([A-Za-z0-9]+)", candidate, flags=re.IGNORECASE)
        if m:
            return m.group(1)
    return ""


def _map_doc_type(raw: str) -> str:
    key = _norm_text(raw)
    if not key:
        return ""
    mapping = {
        "journal article": "Artigo",
        "review article": "Artigo",
        "research article": "Artigo",
        "article": "Artigo",
        "journal": "Artigo",
        "proceedings article": "Conferência",
        "conference paper": "Conferência",
        "conference and workshop papers": "Conferência",
        "conference": "Conferência",
        "book chapter": "Capítulo",
        "book section": "Capítulo",
        "chapter": "Capítulo",
        "monograph": "Livro",
        "book": "Livro",
        "dissertation": "Tese/Dissertação",
        "masterthesis": "Tese/Dissertação",
        "doctoralthesis": "Tese/Dissertação",
        "thesis": "Tese/Dissertação",
        "report": "Relatório",
        "posted content": "Preprint",
        "preprint": "Preprint",
        "dataset": "Outro",
        "software": "Outro",
    }
    return mapping.get(key) or _parser_norm_doc_type(raw)


def _map_lang(raw: str) -> str:
    if not raw:
        return ""
    return _parser_norm_language(str(raw))


def _set_citations(ref: Reference, val, updated: list[str]):
    if isinstance(val, int) and val >= 0 and (ref.citations is None or val > ref.citations):
        ref.citations = val
        updated.append("citações")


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


def _pick_year(raw) -> int | None:
    m = re.search(r"(19|20)\d{2}", str(raw or ""))
    return int(m.group(0)) if m else None


def _is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (email or "").strip()))


# ------------------------------------------------------------------ 1. OpenAlex
def _apply_openalex_work(ref: Reference, work: dict) -> list[str]:
    updated = []
    if not ref.doi and work.get("doi"):
        ref.doi = _clean_doi(work["doi"])
        updated.append("DOI")
    _set_citations(ref, work.get("cited_by_count"), updated)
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
    loc = work.get("primary_location") or {}
    if not ref.url:
        url = loc.get("landing_page_url") or work.get("id") or ""
        if url:
            ref.url = url
            updated.append("URL")
    if not ref.oa_url:
        best_oa = work.get("best_oa_location") or {}
        pdf = best_oa.get("pdf_url") or (loc.get("pdf_url") if loc.get("is_oa") else "") or ""
        if pdf:
            ref.oa_url = pdf
            updated.append("PDF (OA)")
    if not ref.venue:
        src = (loc.get("source") or {}).get("display_name") or ""
        if src:
            ref.venue = src
            updated.append("local")
    if not ref.institution:
        for auth in (work.get("authorships") or []):
            insts = auth.get("institutions") or []
            for inst in insts:
                name = (inst.get("display_name") or "").strip()
                if name:
                    ref.institution = name
                    updated.append("instituição")
                    break
            if ref.institution:
                break
    if not ref.country:
        for auth in (work.get("authorships") or []):
            cc_list = auth.get("countries") or []
            if cc_list and str(cc_list[0]).strip():
                ref.country = str(cc_list[0]).strip().upper()
                updated.append("país")
                break
            for inst in (auth.get("institutions") or []):
                cc = (inst.get("country_code") or "").strip().upper()
                if cc:
                    ref.country = cc
                    updated.append("país")
                    break
            if ref.country:
                break
    if not ref.year and work.get("publication_year"):
        ref.year = int(work["publication_year"])
        updated.append("ano")
    if not ref.language and work.get("language"):
        lang = _map_lang(work["language"])
        if lang:
            ref.language = lang
            updated.append("idioma")
    if not ref.doc_type and work.get("type"):
        dt = _map_doc_type(work["type"])
        if dt:
            ref.doc_type = dt
            updated.append("tipo")
    return updated


def _enrich_openalex(ref: Reference, fetcher) -> tuple[list[str], str]:
    doi = _clean_doi(ref.doi)
    if doi:
        url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi, safe='')}"
        work = _call_json(fetcher, url)
        if isinstance(work, dict) and work.get("id"):
            return _apply_openalex_work(ref, work), ""
    elif ref.title:
        q = urllib.parse.quote(ref.title)
        url = f"https://api.openalex.org/works?search={q}&per-page=3"
        data = _call_json(fetcher, url)
        results = (data or {}).get("results") or []
        for cand in results:
            if _titles_match(ref.title, cand.get("title") or cand.get("display_name") or ""):
                return _apply_openalex_work(ref, cand), ""
    return [], ""


# ------------------------------------------------------------------ 2. CrossRef
def _apply_crossref_msg(ref: Reference, msg: dict) -> list[str]:
    updated = []
    if not ref.doi and msg.get("DOI"):
        ref.doi = _clean_doi(msg["DOI"])
        updated.append("DOI")
    _set_citations(ref, msg.get("is-referenced-by-count"), updated)
    if not ref.venue:
        container = msg.get("container-title") or []
        if isinstance(container, list) and container:
            ref.venue = str(container[0]).strip()
            updated.append("local")
    if not ref.url and msg.get("URL"):
        ref.url = str(msg["URL"]).strip()
        updated.append("URL")
    if not ref.abstract and msg.get("abstract"):
        ab = _strip_html(msg["abstract"])
        if ab:
            ref.abstract = ab
            updated.append("resumo")
    if not ref.doc_type and msg.get("type"):
        dt = _map_doc_type(msg["type"])
        if dt:
            ref.doc_type = dt
            updated.append("tipo")
    if not ref.language and msg.get("language"):
        lang = _map_lang(msg["language"])
        if lang:
            ref.language = lang
            updated.append("idioma")
    if not ref.institution:
        for auth in (msg.get("author") or []):
            for aff in (auth.get("affiliation") or []):
                name = str((aff or {}).get("name") or "").strip()
                if name:
                    ref.institution = name
                    updated.append("instituição")
                    break
            if ref.institution:
                break
    if not ref.authors and msg.get("author"):
        names = []
        for a in msg["author"]:
            full = " ".join(p for p in (a.get("given", ""), a.get("family", "")) if p).strip()
            if full:
                names.append(full)
        if names:
            ref.authors = names
            updated.append("autores")
    return updated


def _enrich_crossref(ref: Reference, fetcher) -> tuple[list[str], str]:
    doi = _clean_doi(ref.doi)
    if not doi:
        return [], ""
    if not (ref.citations is None or not ref.venue or not ref.url or not ref.abstract or not ref.institution):
        return [], ""
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    data = _call_json(fetcher, url)
    msg = data.get("message") if isinstance(data, dict) else None
    if isinstance(msg, dict):
        return _apply_crossref_msg(ref, msg), ""
    return [], ""


# ---------------------------------------------------------- 3. Semantic Scholar
def _apply_s2_paper(ref: Reference, paper: dict) -> list[str]:
    updated = []
    ext = paper.get("externalIds") or {}
    if not ref.doi and ext.get("DOI"):
        ref.doi = _clean_doi(ext["DOI"])
        updated.append("DOI")
    _set_citations(ref, paper.get("citationCount"), updated)
    if not ref.abstract and paper.get("abstract"):
        ref.abstract = _strip_html(paper["abstract"])
        updated.append("resumo")
    if not ref.venue and paper.get("venue"):
        ref.venue = str(paper["venue"]).strip()
        updated.append("local")
    if not ref.year and paper.get("year"):
        y = _pick_year(paper["year"])
        if y:
            ref.year = y
            updated.append("ano")
    if not ref.authors and paper.get("authors"):
        names = [str(a.get("name") or "").strip() for a in paper["authors"] if (a or {}).get("name")]
        if names:
            ref.authors = names
            updated.append("autores")
    if not ref.url and paper.get("url"):
        ref.url = str(paper["url"]).strip()
        updated.append("URL")
    if not ref.oa_url:
        oa = paper.get("openAccessPdf") or {}
        if oa.get("url"):
            ref.oa_url = str(oa["url"]).strip()
            updated.append("PDF (OA)")
    if not ref.keywords and paper.get("fieldsOfStudy"):
        kws = [str(k).strip() for k in paper["fieldsOfStudy"] if str(k).strip()][:6]
        if kws:
            ref.keywords = kws
            updated.append("palavras-chave")
    if not ref.doc_type and paper.get("publicationTypes"):
        pt = paper["publicationTypes"][0]
        dt = _map_doc_type(pt)
        if dt:
            ref.doc_type = dt
            updated.append("tipo")
    return updated


def _enrich_semantic_scholar(ref: Reference, fetcher, api_key: str = "") -> tuple[list[str], str]:
    fields = "title,year,authors,venue,citationCount,abstract,url,externalIds,openAccessPdf,fieldsOfStudy,publicationTypes"
    headers = {"x-api-key": api_key.strip()} if api_key and api_key.strip() else None
    doi = _clean_doi(ref.doi)
    try:
        if doi:
            url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{urllib.parse.quote(doi, safe='')}?fields={fields}"
            paper = _call_json(fetcher, url, headers=headers)
            if isinstance(paper, dict) and paper.get("paperId"):
                return _apply_s2_paper(ref, paper), ""
        elif ref.title:
            q = urllib.parse.quote(ref.title)
            url = f"https://api.semanticscholar.org/graph/v1/paper/search?query={q}&limit=3&fields={fields}"
            data = _call_json(fetcher, url, headers=headers)
            for cand in ((data or {}).get("data") or []):
                if _titles_match(ref.title, cand.get("title") or ""):
                    return _apply_s2_paper(ref, cand), ""
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return [], "Semantic Scholar atingiu limite de taxa (HTTP 429). Use uma chave gratuita opcional para maior estabilidade."
    return [], ""


# ------------------------------------------------------------------ 4. DataCite
def _apply_datacite_item(ref: Reference, item: dict) -> list[str]:
    updated = []
    attrs = item.get("attributes") or {}
    if not ref.doi and attrs.get("doi"):
        ref.doi = _clean_doi(attrs["doi"])
        updated.append("DOI")
    if not ref.year and attrs.get("publicationYear"):
        y = _pick_year(attrs["publicationYear"])
        if y:
            ref.year = y
            updated.append("ano")
    if not ref.url and attrs.get("url"):
        ref.url = str(attrs["url"]).strip()
        updated.append("URL")
    if not ref.venue and attrs.get("publisher"):
        pub = attrs["publisher"]
        name = pub.get("name") if isinstance(pub, dict) else str(pub)
        if name and name.strip():
            ref.venue = name.strip()
            updated.append("local")
    if not ref.doc_type:
        types = attrs.get("types") or {}
        raw_type = types.get("resourceTypeGeneral") or types.get("citeproc") or ""
        dt = _map_doc_type(raw_type)
        if dt:
            ref.doc_type = dt
            updated.append("tipo")
    if not ref.abstract:
        for desc in (attrs.get("descriptions") or []):
            if str((desc or {}).get("descriptionType") or "").lower() in ("abstract", "other", ""):
                txt = _strip_html((desc or {}).get("description") or "")
                if txt and len(txt) > 15:
                    ref.abstract = txt
                    updated.append("resumo")
                    break
    if not ref.keywords and attrs.get("subjects"):
        kws = [str(s.get("subject") or "").strip() for s in attrs["subjects"] if (s or {}).get("subject")][:6]
        if kws:
            ref.keywords = kws
            updated.append("palavras-chave")
    if not ref.authors and attrs.get("creators"):
        names = []
        for c in attrs["creators"]:
            n = (c or {}).get("name") or " ".join(p for p in (c.get("givenName", ""), c.get("familyName", "")) if p)
            if str(n).strip():
                names.append(str(n).strip())
        if names:
            ref.authors = names
            updated.append("autores")
    if not ref.institution:
        for c in (attrs.get("creators") or []):
            for aff in (c.get("affiliation") or []):
                name = aff.get("name") if isinstance(aff, dict) else str(aff)
                if name and name.strip():
                    ref.institution = name.strip()
                    updated.append("instituição")
                    break
            if ref.institution:
                break
    if not ref.language and attrs.get("language"):
        lang = _map_lang(attrs["language"])
        if lang:
            ref.language = lang
            updated.append("idioma")
    return updated


def _enrich_datacite(ref: Reference, fetcher) -> tuple[list[str], str]:
    doi = _clean_doi(ref.doi)
    if doi:
        url = f"https://api.datacite.org/dois/{urllib.parse.quote(doi, safe='')}"
        data = _call_json(fetcher, url)
        item = (data or {}).get("data")
        if isinstance(item, dict) and item.get("attributes"):
            return _apply_datacite_item(ref, item), ""
    elif ref.title:
        q = urllib.parse.quote(ref.title)
        url = f"https://api.datacite.org/dois?query={q}&page[size]=3"
        data = _call_json(fetcher, url)
        for item in ((data or {}).get("data") or []):
            titles = ((item.get("attributes") or {}).get("titles") or [])
            cand_title = str((titles[0] or {}).get("title") or "") if titles else ""
            if _titles_match(ref.title, cand_title):
                return _apply_datacite_item(ref, item), ""
    return [], ""


# ----------------------------------------------------------------- 5. Unpaywall
def _enrich_unpaywall(ref: Reference, fetcher, email: str = "") -> tuple[list[str], str]:
    if not _is_valid_email(email):
        return [], "Unpaywall requer um e-mail válido no seletor de fontes."
    doi = _clean_doi(ref.doi)
    if not doi:
        return [], ""
    url = f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi, safe='')}?email={urllib.parse.quote(email.strip())}"
    data = _call_json(fetcher, url)
    if not isinstance(data, dict):
        return [], ""
    updated = []
    best = data.get("best_oa_location") or {}
    if not ref.oa_url:
        pdf = best.get("url_for_pdf") or best.get("url") or ""
        if pdf:
            ref.oa_url = str(pdf).strip()
            updated.append("PDF (OA)")
    if not ref.url and best.get("url_for_landing_page"):
        ref.url = str(best["url_for_landing_page"]).strip()
        updated.append("URL")
    if not ref.venue and data.get("journal_name"):
        ref.venue = str(data["journal_name"]).strip()
        updated.append("local")
    if not ref.year and data.get("year"):
        y = _pick_year(data["year"])
        if y:
            ref.year = y
            updated.append("ano")
    if not ref.doc_type and data.get("genre"):
        dt = _map_doc_type(data["genre"])
        if dt:
            ref.doc_type = dt
            updated.append("tipo")
    return updated, ""


# ---------------------------------------------------------------- 6. Europe PMC
def _apply_europe_pmc_item(ref: Reference, item: dict) -> list[str]:
    updated = []
    if not ref.doi and item.get("doi"):
        ref.doi = _clean_doi(item["doi"])
        updated.append("DOI")
    _set_citations(ref, item.get("citedByCount"), updated)
    if not ref.abstract and item.get("abstractText"):
        ab = _strip_html(item["abstractText"])
        if ab:
            ref.abstract = ab
            updated.append("resumo")
    if not ref.venue:
        ji = (item.get("journalInfo") or {}).get("journal") or {}
        v = ji.get("title") or item.get("journalTitle") or ""
        if v:
            ref.venue = str(v).strip()
            updated.append("local")
    if not ref.year and item.get("pubYear"):
        y = _pick_year(item["pubYear"])
        if y:
            ref.year = y
            updated.append("ano")
    if not ref.language and item.get("language"):
        lang = _map_lang(item["language"])
        if lang:
            ref.language = lang
            updated.append("idioma")
    if not ref.institution and item.get("affiliation"):
        ref.institution = str(item["affiliation"]).strip()[:180]
        updated.append("instituição")
    if not ref.keywords:
        kws = []
        kw_block = (item.get("keywordList") or {}).get("keyword") or []
        if isinstance(kw_block, list):
            kws.extend(str(k).strip() for k in kw_block if str(k).strip())
        if not kws:
            mesh = (item.get("meshHeadingList") or {}).get("meshHeading") or []
            if isinstance(mesh, list):
                kws.extend(str((m or {}).get("descriptorName") or "").strip() for m in mesh if (m or {}).get("descriptorName"))
        if kws:
            ref.keywords = kws[:6]
            updated.append("palavras-chave")
    if not ref.oa_url or not ref.url:
        ft = (item.get("fullTextUrlList") or {}).get("fullTextUrl") or []
        for entry in ft:
            u = str((entry or {}).get("url") or "").strip()
            if not u:
                continue
            style = str((entry or {}).get("documentStyle") or "").lower()
            if not ref.oa_url and style == "pdf":
                ref.oa_url = u
                updated.append("PDF (OA)")
            elif not ref.url:
                ref.url = u
                updated.append("URL")
    return updated


def _enrich_europe_pmc(ref: Reference, fetcher) -> tuple[list[str], str]:
    doi = _clean_doi(ref.doi)
    if doi:
        query = f'DOI:"{doi}"'
    elif ref.title:
        query = f'TITLE:"{ref.title}"'
    else:
        return [], ""
    url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
        f"?query={urllib.parse.quote(query)}&format=json&resultType=core&pageSize=3"
    )
    data = _call_json(fetcher, url)
    results = (((data or {}).get("resultList") or {}).get("result") or [])
    for item in results:
        if doi or _titles_match(ref.title, item.get("title") or ""):
            return _apply_europe_pmc_item(ref, item), ""
    return [], ""


# --------------------------------------------------------------------- 7. arXiv
def _enrich_arxiv(ref: Reference, text_fetcher=None) -> tuple[list[str], str]:
    get_text = text_fetcher or _default_get_text
    arxiv_id = _extract_arxiv_id(ref)
    if arxiv_id:
        url = f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(arxiv_id)}"
    elif ref.title:
        clean_t = re.sub(r'["]+', " ", ref.title).strip()
        url = f"https://export.arxiv.org/api/query?search_query=ti:{urllib.parse.quote(chr(34) + clean_t + chr(34))}&max_results=3"
    else:
        return [], ""

    xml_text = get_text(url)
    if not xml_text or "<entry" not in xml_text:
        return [], ""
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(xml_text)
    for entry in root.findall("a:entry", ns):
        cand_title = _strip_html(entry.findtext("a:title", default="", namespaces=ns))
        if not arxiv_id and not _titles_match(ref.title, cand_title):
            continue
        updated = []
        summary = _strip_html(entry.findtext("a:summary", default="", namespaces=ns))
        if not ref.abstract and summary:
            ref.abstract = summary
            updated.append("resumo")
        if not ref.year:
            pub = entry.findtext("a:published", default="", namespaces=ns)
            y = _pick_year(pub)
            if y:
                ref.year = y
                updated.append("ano")
        if not ref.authors:
            names = [
                _strip_html(a.findtext("a:name", default="", namespaces=ns))
                for a in entry.findall("a:author", ns)
            ]
            names = [n for n in names if n]
            if names:
                ref.authors = names
                updated.append("autores")
        if not ref.doc_type:
            ref.doc_type = "Preprint"
            updated.append("tipo")
        if not ref.doi:
            xdoi = _clean_doi(entry.findtext("x:doi", default="", namespaces=ns))
            if xdoi:
                ref.doi = xdoi
                updated.append("DOI")
        if not ref.keywords:
            cats = [c.attrib.get("term", "") for c in entry.findall("a:category", ns) if c.attrib.get("term")]
            if cats:
                ref.keywords = cats[:6]
                updated.append("palavras-chave")
        entry_id = (entry.findtext("a:id", default="", namespaces=ns) or "").strip()
        if not ref.url and entry_id:
            ref.url = entry_id
            updated.append("URL")
        for link in entry.findall("a:link", ns):
            if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
                pdf_url = (link.attrib.get("href") or "").strip()
                if pdf_url and not ref.oa_url:
                    ref.oa_url = pdf_url
                    updated.append("PDF (OA)")
                    break
        return updated, ""
    return [], ""


# ---------------------------------------------------------------------- 8. DBLP
def _enrich_dblp(ref: Reference, fetcher) -> tuple[list[str], str]:
    q_raw = _clean_doi(ref.doi) or ref.title
    if not q_raw:
        return [], ""
    url = f"https://dblp.org/search/publ/api?q={urllib.parse.quote(q_raw)}&format=json&h=3"
    data = _call_json(fetcher, url)
    hits = ((((data or {}).get("result") or {}).get("hits") or {}).get("hit") or [])
    for hit in hits:
        info = (hit or {}).get("info") or {}
        if not _clean_doi(ref.doi) and not _titles_match(ref.title, info.get("title") or ""):
            continue
        if _clean_doi(ref.doi) and info.get("doi") and _clean_doi(info["doi"]).lower() != _clean_doi(ref.doi).lower():
            if not _titles_match(ref.title, info.get("title") or ""):
                continue
        updated = []
        if not ref.doi and info.get("doi"):
            ref.doi = _clean_doi(info["doi"])
            updated.append("DOI")
        if not ref.venue and info.get("venue"):
            v = info["venue"]
            if isinstance(v, list):
                v = v[0] if v else ""
            if str(v).strip():
                ref.venue = str(v).strip()
                updated.append("local")
        if not ref.year and info.get("year"):
            y = _pick_year(info["year"])
            if y:
                ref.year = y
                updated.append("ano")
        if not ref.url and (info.get("ee") or info.get("url")):
            ee = info.get("ee") or info.get("url")
            if isinstance(ee, list):
                ee = ee[0] if ee else ""
            if str(ee).strip():
                ref.url = str(ee).strip()
                updated.append("URL")
        if not ref.doc_type and info.get("type"):
            dt = _map_doc_type(info["type"])
            if dt:
                ref.doc_type = dt
                updated.append("tipo")
        if not ref.authors:
            auth_raw = ((info.get("authors") or {}).get("author") or [])
            if isinstance(auth_raw, dict):
                auth_raw = [auth_raw]
            names = []
            for a in auth_raw:
                t = a.get("text") if isinstance(a, dict) else str(a)
                if t and t.strip():
                    names.append(t.strip())
            if names:
                ref.authors = names
                updated.append("autores")
        return updated, ""
    return [], ""


# --------------------------------------------------------- 9. SciELO ArticleMeta
def _apply_scielo_record(ref: Reference, data: dict) -> list[str]:
    updated = []
    art = data.get("article") or {}
    if not ref.doi:
        v237 = art.get("v237") or []
        if isinstance(v237, list) and v237:
            doi = _clean_doi((v237[0] or {}).get("_") or "")
            if doi:
                ref.doi = doi
                updated.append("DOI")
    if not ref.venue:
        v30 = art.get("v30") or []
        if isinstance(v30, list) and v30:
            v = str((v30[0] or {}).get("_") or "").strip()
            if v:
                ref.venue = v
                updated.append("local")
    if not ref.year and data.get("publication_year"):
        y = _pick_year(data["publication_year"])
        if y:
            ref.year = y
            updated.append("ano")
    if not ref.language:
        v40 = art.get("v40") or []
        if isinstance(v40, list) and v40:
            lang = _map_lang((v40[0] or {}).get("_") or "")
            if lang:
                ref.language = lang
                updated.append("idioma")
    if not ref.doc_type and data.get("document_type"):
        dt = _map_doc_type(data["document_type"])
        if dt:
            ref.doc_type = dt
            updated.append("tipo")
    if not ref.abstract:
        v83 = art.get("v83") or []
        if isinstance(v83, list) and v83:
            chosen = ""
            for entry in v83:
                txt = _strip_html((entry or {}).get("a") or "")
                lang = str((entry or {}).get("l") or "").lower()
                if txt and lang.startswith("pt"):
                    chosen = txt
                    break
                if txt and not chosen:
                    chosen = txt
            if chosen:
                ref.abstract = chosen
                updated.append("resumo")
    if not ref.keywords:
        raw_kws = art.get("v85") or art.get("v978") or []
        kws = []
        if isinstance(raw_kws, list):
            for entry in raw_kws:
                k = str((entry or {}).get("k") or "").strip()
                if k and k not in kws:
                    kws.append(k)
        if kws:
            ref.keywords = kws[:6]
            updated.append("palavras-chave")
    if not ref.institution:
        v70 = art.get("v70") or []
        if isinstance(v70, list):
            for aff in v70:
                name = str((aff or {}).get("_") or "").strip()
                if name:
                    ref.institution = name
                    updated.append("instituição")
                    break
    if not ref.authors:
        v10 = art.get("v10") or []
        if isinstance(v10, list):
            names = []
            for a in v10:
                n = str((a or {}).get("n") or "").strip()
                s = str((a or {}).get("s") or "").strip()
                full = f"{n} {s}".strip()
                if full:
                    names.append(full)
            if names:
                ref.authors = names
                updated.append("autores")
    ft = data.get("fulltexts") or {}
    if isinstance(ft, dict):
        pdfs = ft.get("pdf") or {}
        if isinstance(pdfs, dict) and not ref.oa_url:
            pdf_url = pdfs.get("pt") or next((v for v in pdfs.values() if v), "")
            if pdf_url:
                ref.oa_url = str(pdf_url).strip()
                updated.append("PDF (OA)")
        htmls = ft.get("html") or {}
        if isinstance(htmls, dict) and not ref.url:
            html_url = htmls.get("pt") or next((v for v in htmls.values() if v), "")
            if html_url:
                ref.url = str(html_url).strip()
                updated.append("URL")
    return updated


def _enrich_scielo(ref: Reference, fetcher) -> tuple[list[str], str]:
    pid = _extract_scielo_pid(ref)
    if not pid:
        return [], ""
    url = f"https://articlemeta.scielo.org/api/v1/article/?code={urllib.parse.quote(pid)}"
    data = _call_json(fetcher, url)
    if isinstance(data, dict) and data.get("article"):
        return _apply_scielo_record(ref, data), ""
    return [], ""


# ------------------------------------------------------ 10. Oasisbr / BDTD IBICT
def _apply_oasisbr_record(ref: Reference, rec: dict) -> list[str]:
    updated = []
    if not ref.year:
        dates = rec.get("publicationDates") or []
        if dates:
            y = _pick_year(dates[0])
            if y:
                ref.year = y
                updated.append("ano")
    if not ref.abstract:
        summaries = rec.get("summary") or []
        for s in summaries:
            txt = _strip_html(s)
            if txt and len(txt) > 15:
                ref.abstract = txt
                updated.append("resumo")
                break
    if not ref.institution:
        insts = rec.get("institutions") or []
        if insts and str(insts[0]).strip():
            ref.institution = str(insts[0]).strip()
            updated.append("instituição")
    if not ref.keywords:
        raw_subjs = rec.get("subjects") or []
        kws = []
        for s in raw_subjs:
            if isinstance(s, list):
                val = " ".join(str(x) for x in s if x).strip()
            else:
                val = str(s).strip()
            if val and val not in kws:
                kws.append(val)
        if kws:
            ref.keywords = kws[:6]
            updated.append("palavras-chave")
    if not ref.doc_type:
        fmts = rec.get("formats") or []
        if fmts:
            dt = _map_doc_type(fmts[0])
            if dt:
                ref.doc_type = dt
                updated.append("tipo")
    if not ref.language:
        langs = rec.get("languages") or []
        if langs:
            lang = _map_lang(langs[0])
            if lang:
                ref.language = lang
                updated.append("idioma")
    if not ref.authors:
        primary = ((rec.get("authors") or {}).get("primary") or {})
        if isinstance(primary, dict) and primary:
            ref.authors = [str(k).strip() for k in primary.keys() if str(k).strip()]
            if ref.authors:
                updated.append("autores")
    urls = rec.get("urls") or []
    for entry in urls:
        u = str((entry or {}).get("url") or "").strip() if isinstance(entry, dict) else str(entry or "").strip()
        if not u:
            continue
        if u.lower().endswith(".pdf") and not ref.oa_url:
            ref.oa_url = u
            updated.append("PDF (OA)")
        if not ref.url:
            ref.url = u
            updated.append("URL")
    return updated


def _enrich_oasisbr(ref: Reference, fetcher) -> tuple[list[str], str]:
    if not ref.title:
        return [], ""
    fields = "&".join(
        f"field[]={f}"
        for f in ("title", "authors", "publicationDates", "summary", "institutions", "subjects", "urls", "formats", "languages")
    )
    url = (
        "https://oasisbr.ibict.br/vufind/api/v1/search"
        f"?lookfor={urllib.parse.quote(ref.title)}&type=Title&limit=3&{fields}"
    )
    data = _call_json(fetcher, url)
    for rec in ((data or {}).get("records") or []):
        if _titles_match(ref.title, rec.get("title") or ""):
            return _apply_oasisbr_record(ref, rec), ""
    return [], ""


# ------------------------------------------------------------------ orquestrador
def enrich_reference(
    ref: Reference,
    fetcher=None,
    sources=None,
    email: str = "",
    semantic_scholar_api_key: str = "",
    text_fetcher=None,
) -> list[str]:
    """Tenta completar metadados ausentes de uma referência nas fontes escolhidas.

    Retorna a lista única de campos preenchidos/atualizados.
    """
    fields_updated, _per_source, _warnings = _enrich_reference_detailed(
        ref,
        fetcher=fetcher,
        sources=sources,
        email=email,
        semantic_scholar_api_key=semantic_scholar_api_key,
        text_fetcher=text_fetcher,
    )
    return fields_updated


def _enrich_reference_detailed(
    ref: Reference,
    fetcher=None,
    sources=None,
    email: str = "",
    semantic_scholar_api_key: str = "",
    text_fetcher=None,
) -> tuple[list[str], list[str], list[str]]:
    selected = list(sources) if sources is not None else get_default_source_keys()
    # Preserva a ordem oficial de prioridade definida em ENRICH_SOURCES
    ordered = [k for k in ENRICH_SOURCES if k in selected]
    fields_updated: list[str] = []
    sources_hit: list[str] = []
    warnings: list[str] = []

    for src in ordered:
        changed: list[str] = []
        warn = ""
        try:
            if src == "openalex":
                changed, warn = _enrich_openalex(ref, fetcher)
            elif src == "crossref":
                changed, warn = _enrich_crossref(ref, fetcher)
            elif src == "semantic_scholar":
                changed, warn = _enrich_semantic_scholar(ref, fetcher, api_key=semantic_scholar_api_key)
            elif src == "datacite":
                changed, warn = _enrich_datacite(ref, fetcher)
            elif src == "unpaywall":
                changed, warn = _enrich_unpaywall(ref, fetcher, email=email)
            elif src == "europe_pmc":
                changed, warn = _enrich_europe_pmc(ref, fetcher)
            elif src == "arxiv":
                changed, warn = _enrich_arxiv(ref, text_fetcher=text_fetcher)
            elif src == "dblp":
                changed, warn = _enrich_dblp(ref, fetcher)
            elif src == "scielo":
                changed, warn = _enrich_scielo(ref, fetcher)
            elif src == "oasisbr":
                changed, warn = _enrich_oasisbr(ref, fetcher)
        except Exception:
            continue

        if changed:
            fields_updated.extend(changed)
            sources_hit.append(src)
        if warn and warn not in warnings:
            warnings.append(warn)

    return list(dict.fromkeys(fields_updated)), sources_hit, warnings


def enrich_references(
    refs: list,
    progress_cb=None,
    fetcher=None,
    sources=None,
    email: str = "",
    semantic_scholar_api_key: str = "",
    text_fetcher=None,
) -> dict:
    """Enriquece uma lista de referências nas fontes selecionadas.

    Retorna resumo {'total', 'atualizadas', 'campos', 'fontes', 'por_fonte', 'avisos'}.
    """
    selected = [k for k in ENRICH_SOURCES if k in (sources if sources is not None else get_default_source_keys())]
    total = len(refs)
    atualizadas = 0
    campos = 0
    por_fonte: dict[str, int] = {k: 0 for k in selected}
    avisos: list[str] = []

    if "unpaywall" in selected and not _is_valid_email(email):
        avisos.append("Unpaywall foi ignorado porque nenhum e-mail válido foi informado.")
        selected_run = [k for k in selected if k != "unpaywall"]
    else:
        selected_run = selected

    for idx, ref in enumerate(refs, start=1):
        changed, hits, warns = _enrich_reference_detailed(
            ref,
            fetcher=fetcher,
            sources=selected_run,
            email=email,
            semantic_scholar_api_key=semantic_scholar_api_key,
            text_fetcher=text_fetcher,
        )
        if changed:
            atualizadas += 1
            campos += len(changed)
        for h in hits:
            por_fonte[h] = por_fonte.get(h, 0) + 1
        for w in warns:
            if w not in avisos:
                avisos.append(w)
        if progress_cb:
            progress_cb(idx, total, ref.title, changed)

    return {
        "total": total,
        "atualizadas": atualizadas,
        "campos": campos,
        "fontes": selected,
        "por_fonte": por_fonte,
        "avisos": avisos,
    }
