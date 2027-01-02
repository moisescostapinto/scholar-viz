"""Formatação de referências bibliográficas em normas de citação.

Formatos suportados:
- ABNT (NBR 6023):  SILVA, João; SANTOS, Maria. Título. Venue, 2020.
- APA (7ª ed.):     Silva, J., & Santos, M. (2020). Título. Venue.
- Chicago (autor-data): Silva, João, e Maria Santos. 2020. “Título.” Venue.
- IEEE:             [1] J. Silva, M. Santos, “Título,” Venue, 2020.

As listas são ordenadas pelo sobrenome do primeiro autor. Para IEEE, as
referências são numeradas.
"""
import re

PARTICULAS = {"da", "de", "do", "das", "dos", "e"}


def _partes_nome(nome: str) -> tuple:
    """Retorna (sobrenome, nomes) a partir de 'João da Silva' → ('da Silva', 'João')."""
    tokens = (nome or "").split()
    if not tokens:
        return "", ""
    inicio = len(tokens) - 1
    while inicio > 0 and tokens[inicio - 1].lower() in PARTICULAS:
        inicio -= 1
    sobrenome = " ".join(tokens[inicio:])
    nomes = " ".join(tokens[:inicio])
    return sobrenome, nomes


def _iniciais(nomes: str) -> str:
    return " ".join(t[0].upper() + "." for t in nomes.split() if t)


def _ano(ref) -> str:
    return str(ref.year) if ref.year else "s.d."


def _autores_abnt(ref) -> str:
    formatados = []
    for autor in ref.authors:
        sobrenome, nomes = _partes_nome(autor)
        formatados.append(f"{sobrenome.upper()}, {nomes}".rstrip(", "))
    return "; ".join(formatados)


def _autores_apa(ref) -> str:
    formatados = []
    for autor in ref.authors:
        sobrenome, nomes = _partes_nome(autor)
        formatados.append(f"{sobrenome}, {_iniciais(nomes)}".rstrip(", "))
    if len(formatados) == 1:
        return formatados[0]
    return ", ".join(formatados[:-1]) + ", & " + formatados[-1]


def _autores_chicago(ref) -> str:
    if not ref.authors:
        return ""
    primeiro_sobrenome, primeiro_nomes = _partes_nome(ref.authors[0])
    primeiros = [f"{primeiro_sobrenome}, {primeiro_nomes}".rstrip(", ")]
    demais = [f"{nomes} {sobrenome}".strip()
              for sobrenome, nomes in (_partes_nome(a) for a in ref.authors[1:])]
    if not demais:
        return primeiros[0]
    if len(demais) == 1:
        return primeiros[0] + ", e " + demais[0]
    return ", ".join(primeiros + demais[:-1]) + ", e " + demais[-1]


def _autores_ieee(ref) -> str:
    formatados = []
    for autor in ref.authors:
        sobrenome, nomes = _partes_nome(autor)
        formatados.append(f"{_iniciais(nomes)} {sobrenome}".strip())
    if len(formatados) == 1:
        return formatados[0]
    if len(formatados) == 2:
        return " and ".join(formatados)
    return ", ".join(formatados[:-1]) + ", and " + formatados[-1]


def _local(ref) -> str:
    partes = [p for p in (ref.venue, ref.institution) if p]
    return ", ".join(partes)


def format_abnt(ref) -> str:
    autores = _autores_abnt(ref)
    titulo = ref.title.rstrip(".")
    local = _local(ref)
    partes = []
    if autores:
        partes.append(autores + ".")
    partes.append(titulo + ".")
    if local:
        partes.append(local + ",")
    partes.append(_ano(ref) + ".")
    if getattr(ref, "doi", ""):
        partes.append(f"DOI: {ref.doi}.")
    elif getattr(ref, "url", ""):
        partes.append(f"Disponível em: {ref.url}.")
    return " ".join(partes)


def format_apa(ref) -> str:
    autores = _autores_apa(ref)
    titulo = ref.title.rstrip(".")
    venue = ref.venue.rstrip(".")
    partes = []
    if autores:
        partes.append(autores)
    partes.append(f"({_ano(ref)})." if ref.year else "(s.d.).")
    partes.append(titulo + ".")
    if venue:
        partes.append(venue + ".")
    if getattr(ref, "doi", ""):
        partes.append(f"https://doi.org/{ref.doi}")
    elif getattr(ref, "url", ""):
        partes.append(ref.url)
    return " ".join(partes)


def format_chicago(ref) -> str:
    autores = _autores_chicago(ref)
    titulo = ref.title.rstrip(".")
    venue = ref.venue.rstrip(".")
    partes = []
    if autores:
        partes.append(autores + ".")
    partes.append(f"{_ano(ref)}.")
    partes.append(f"“{titulo}.”")
    if venue:
        partes.append(venue + ".")
    if getattr(ref, "doi", ""):
        partes.append(f"https://doi.org/{ref.doi}.")
    elif getattr(ref, "url", ""):
        partes.append(f"{ref.url}.")
    return " ".join(partes)


def format_ieee(ref) -> str:
    autores = _autores_ieee(ref)
    titulo = ref.title.rstrip(".")
    venue = ref.venue.rstrip(".")
    partes = []
    if autores:
        partes.append(autores + ",")
    partes.append(f"“{titulo},”")
    if venue:
        partes.append(venue + ",")
    partes.append(_ano(ref) + ".")
    if getattr(ref, "doi", ""):
        partes.append(f"doi: {ref.doi}.")
    return " ".join(partes)


FORMATOS = {
    "abnt": format_abnt,
    "apa": format_apa,
    "chicago": format_chicago,
    "ieee": format_ieee,
}

NOMES_FORMATOS = {"abnt": "ABNT", "apa": "APA", "chicago": "Chicago", "ieee": "IEEE"}


def _chave_ordenacao(ref):
    if ref.authors:
        sobrenome, _ = _partes_nome(ref.authors[0])
        return (sobrenome.lower(), ref.title.lower())
    return ("", ref.title.lower())


def format_single_reference(ref, formato: str) -> str:
    """Formata uma única referência no estilo escolhido."""
    if formato not in FORMATOS:
        raise ValueError(f"Formato '{formato}' não suportado. Use: {', '.join(FORMATOS)}")
    return FORMATOS[formato](ref)


def formatar_referencias(refs: list, formato: str) -> str:
    """Retorna a lista de referências formatada no estilo informado.

    ``formato`` é uma das chaves de FORMATOS (abnt, apa, chicago, ieee).
    """
    if formato not in FORMATOS:
        raise ValueError(f"Formato '{formato}' não suportado. Use: {', '.join(FORMATOS)}")
    formatador = FORMATOS[formato]
    ordenadas = sorted(refs, key=_chave_ordenacao)
    blocos = []
    for indice, ref in enumerate(ordenadas, start=1):
        texto = formatador(ref)
        if formato == "ieee":
            texto = f"[{indice}] {texto}"
        blocos.append(texto)
    return "\n\n".join(blocos) + "\n"
