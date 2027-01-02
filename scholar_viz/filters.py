"""Filtros por categorias sobre a lista de referências.

Critérios combináveis (E lógicos): trecho do título, autor, instituição,
ano exato e veículo (periódico/evento) exato. A busca ignora maiúsculas
e acentos, para "joao" encontrar "João".
"""
import unicodedata


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


def aplicar_filtros(refs: list, titulo: str = "", autor: str = "",
                    instituicao: str = "", ano=None, venue: str = "") -> list:
    """Retorna as referências que atendem a TODOS os critérios informados."""
    n_titulo = _normalizar((titulo or "").strip())
    n_autor = _normalizar((autor or "").strip())
    n_inst = _normalizar((instituicao or "").strip())
    n_venue = _normalizar((venue or "").strip())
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
        if n_venue and _normalizar(r.venue) != n_venue:
            continue
        resultado.append(r)
    return resultado


def anos_disponiveis(refs: list) -> list:
    return sorted({r.year for r in refs if r.year})


def venues_disponiveis(refs: list) -> list:
    return sorted({r.venue for r in refs if r.venue})
