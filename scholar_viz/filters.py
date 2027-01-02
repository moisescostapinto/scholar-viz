"""Filtros combináveis (E lógicos) sobre a lista de referências.

Critérios: título, autor, instituição, palavra-chave, ano exato ou faixa
(ano_min..ano_max), citações mínimas, veículo, tipo de documento, idioma e
triagem. Busca textual ignora maiúsculas e acentos.
"""
import unicodedata


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


def aplicar_filtros(
    refs: list,
    titulo: str = "",
    autor: str = "",
    instituicao: str = "",
    ano=None,
    venue: str = "",
    ano_min=None,
    ano_max=None,
    citacoes_min=None,
    palavra_chave: str = "",
    doc_type: str = "",
    language: str = "",
    triage: str = "",
) -> list:
    """Retorna as referências que atendem a TODOS os critérios informados."""
    n_titulo = _normalizar((titulo or "").strip())
    n_autor = _normalizar((autor or "").strip())
    n_inst = _normalizar((instituicao or "").strip())
    n_venue = _normalizar((venue or "").strip())
    n_kw = _normalizar((palavra_chave or "").strip())
    n_tipo = _normalizar((doc_type or "").strip())
    n_lang = _normalizar((language or "").strip())
    n_triage = _normalizar((triage or "").strip())

    resultado = []
    for r in refs:
        if n_titulo and n_titulo not in _normalizar(r.title):
            continue
        if n_autor and not any(n_autor in _normalizar(a) for a in r.authors):
            continue
        if n_inst and n_inst not in _normalizar(r.institution):
            continue
        if ano is not None and r.year != ano:
            continue
        if ano_min is not None and (r.year is None or r.year < ano_min):
            continue
        if ano_max is not None and (r.year is None or r.year > ano_max):
            continue
        if citacoes_min is not None and (r.citations is None or r.citations < citacoes_min):
            continue
        if n_venue and _normalizar(r.venue) != n_venue:
            continue
        if n_kw:
            haystack = " ".join(r.keywords) + " " + r.title + " " + getattr(r, "abstract", "")
            if n_kw not in _normalizar(haystack):
                continue
        if n_tipo and _normalizar(getattr(r, "doc_type", "")) != n_tipo:
            continue
        if n_lang and _normalizar(getattr(r, "language", "")) != n_lang:
            continue
        if n_triage:
            rt = _normalizar(getattr(r, "triage", ""))
            if n_triage == "__sem__" and rt != "":
                continue
            if n_triage != "__sem__" and rt != n_triage:
                continue
        resultado.append(r)
    return resultado


def anos_disponiveis(refs: list) -> list:
    return sorted({r.year for r in refs if r.year})


def venues_disponiveis(refs: list) -> list:
    return sorted({r.venue for r in refs if r.venue})


def doc_types_disponiveis(refs: list) -> list:
    return sorted({getattr(r, "doc_type", "") for r in refs if getattr(r, "doc_type", "")})


def idiomas_disponiveis(refs: list) -> list:
    return sorted({getattr(r, "language", "") for r in refs if getattr(r, "language", "")})


def palavras_disponiveis(refs: list, max_items: int = 40) -> list:
    from collections import Counter
    c = Counter(k for r in refs for k in r.keywords if k)
    return [k for k, _ in c.most_common(max_items)]
