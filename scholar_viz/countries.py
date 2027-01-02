"""Dados geográficos (Natural Earth 110m CC0), projeção Equal Earth e detecção de países."""
import json
import math
import os
import re
import unicodedata
from collections import defaultdict

# Constantes oficiais da projeção Equal Earth (Šavrič et al., 2018)
_A1 = 1.340264
_A2 = -0.081106
_A3 = 0.000893
_A4 = 0.003796
_SQRT3 = math.sqrt(3.0)

_DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "world_countries.json")
_WORLD_CACHE = None

# Normalização ISO-2 -> ISO-3 e nomes em português
_ISO2_TO_ISO3 = {
    "BR": "BRA", "US": "USA", "GB": "GBR", "UK": "GBR", "PT": "PRT",
    "ES": "ESP", "FR": "FRA", "DE": "DEU", "IT": "ITA", "CA": "CAN",
    "AU": "AUS", "JP": "JPN", "CN": "CHN", "IN": "IND", "MX": "MEX",
    "AR": "ARG", "CL": "CHL", "CO": "COL", "PE": "PER", "UY": "URY",
    "PY": "PRY", "BO": "BOL", "EC": "ECU", "VE": "VEN", "NL": "NLD",
    "BE": "BEL", "CH": "CHE", "AT": "AUT", "SE": "SWE", "NO": "NOR",
    "DK": "DNK", "FI": "FIN", "PL": "POL", "RU": "RUS", "KR": "KOR",
    "ZA": "ZAF", "EG": "EGY", "NG": "NGA", "AO": "AGO", "MZ": "MOZ",
    "CV": "CPV", "IE": "IRL", "NZ": "NZL", "SG": "SGP", "IL": "ISR",
    "TR": "TUR", "GR": "GRC", "CZ": "CZE", "HU": "HUN", "RO": "ROU",
    "UA": "UKR", "ID": "IDN", "TH": "THA", "VN": "VNM", "MY": "MYS",
    "PH": "PHL", "PK": "PAK", "IR": "IRN", "SA": "SAU", "AE": "ARE",
    "CU": "CUB", "CR": "CRI", "PA": "PAN", "DO": "DOM", "GT": "GTM",
    "HK": "CHN", "TW": "TWN",
}

_PT_NAMES = {
    "BRA": "Brasil", "USA": "Estados Unidos", "GBR": "Reino Unido",
    "PRT": "Portugal", "ESP": "Espanha", "FRA": "França", "DEU": "Alemanha",
    "ITA": "Itália", "CAN": "Canadá", "AUS": "Austrália", "JPN": "Japão",
    "CHN": "China", "IND": "Índia", "MEX": "México", "ARG": "Argentina",
    "CHL": "Chile", "COL": "Colômbia", "PER": "Peru", "URY": "Uruguai",
    "PRY": "Paraguai", "BOL": "Bolívia", "ECU": "Equador", "VEN": "Venezuela",
    "NLD": "Países Baixos", "BEL": "Bélgica", "CHE": "Suíça", "AUT": "Áustria",
    "SWE": "Suécia", "NOR": "Noruega", "DNK": "Dinamarca", "FIN": "Finlândia",
    "POL": "Polônia", "RUS": "Rússia", "KOR": "Coreia do Sul",
    "ZAF": "África do Sul", "EGY": "Egito", "NGA": "Nigéria", "AGO": "Angola",
    "MOZ": "Moçambique", "IRL": "Irlanda", "NZL": "Nova Zelândia",
    "SGP": "Singapura", "ISR": "Israel", "TUR": "Turquia", "GRC": "Grécia",
    "CZE": "Tchéquia", "HUN": "Hungria", "ROU": "Romênia", "UKR": "Ucrânia",
    "IDN": "Indonésia", "THA": "Tailândia", "VNM": "Vietnã", "MYS": "Malásia",
    "PHL": "Filipinas", "PAK": "Paquistão", "IRN": "Irã", "SAU": "Arábia Saudita",
    "ARE": "Emirados Árabes", "CUB": "Cuba", "CRI": "Costa Rica",
    "PAN": "Panamá", "DOM": "República Dominicana", "GTM": "Guatemala",
    "TWN": "Taiwan",
}

# Padrões explícitos de país (normalizados sem acento, em minúsculas)
_NAME_ALIASES = {
    "brasil": "BRA", "brazil": "BRA", "bra": "BRA", "br": "BRA",
    "estados unidos": "USA", "united states": "USA", "united states of america": "USA",
    "usa": "USA", "u s a": "USA", "eua": "USA",
    "reino unido": "GBR", "united kingdom": "GBR", "great britain": "GBR",
    "england": "GBR", "inglaterra": "GBR", "scotland": "GBR", "escocia": "GBR",
    "wales": "GBR", "gbr": "GBR", "uk": "GBR",
    "portugal": "PRT", "prt": "PRT",
    "espanha": "ESP", "spain": "ESP", "espana": "ESP", "esp": "ESP",
    "franca": "FRA", "france": "FRA", "fra": "FRA",
    "alemanha": "DEU", "germany": "DEU", "deutschland": "DEU", "deu": "DEU",
    "italia": "ITA", "italy": "ITA", "ita": "ITA",
    "canada": "CAN", "can": "CAN",
    "australia": "AUS", "aus": "AUS",
    "japao": "JPN", "japan": "JPN", "jpn": "JPN",
    "china": "CHN", "chn": "CHN",
    "india": "IND", "ind": "IND",
    "mexico": "MEX", "mex": "MEX",
    "argentina": "ARG", "arg": "ARG",
    "chile": "CHL", "chl": "CHL",
    "colombia": "COL", "col": "COL",
    "peru": "PER", "per": "PER",
    "uruguai": "URY", "uruguay": "URY", "ury": "URY",
    "paraguai": "PRY", "paraguay": "PRY", "pry": "PRY",
    "bolivia": "BOL", "bol": "BOL",
    "equador": "ECU", "ecuador": "ECU", "ecu": "ECU",
    "venezuela": "VEN", "ven": "VEN",
    "holanda": "NLD", "paises baixos": "NLD", "netherlands": "NLD", "nld": "NLD",
    "belgica": "BEL", "belgium": "BEL", "bel": "BEL",
    "suica": "CHE", "switzerland": "CHE", "schweiz": "CHE", "suisse": "CHE", "che": "CHE",
    "austria": "AUT", "aut": "AUT",
    "suecia": "SWE", "sweden": "SWE", "swe": "SWE",
    "noruega": "NOR", "norway": "NOR", "nor": "NOR",
    "dinamarca": "DNK", "denmark": "DNK", "dnk": "DNK",
    "finlandia": "FIN", "finland": "FIN", "fin": "FIN",
    "polonia": "POL", "poland": "POL", "pol": "POL",
    "russia": "RUS", "russian federation": "RUS", "rus": "RUS",
    "coreia do sul": "KOR", "south korea": "KOR", "republic of korea": "KOR", "korea": "KOR",
    "africa do sul": "ZAF", "south africa": "ZAF", "zaf": "ZAF",
    "egito": "EGY", "egypt": "EGY",
    "nigeria": "NGA", "nga": "NGA",
    "angola": "AGO", "ago": "AGO",
    "mocambique": "MOZ", "mozambique": "MOZ",
    "irlanda": "IRL", "ireland": "IRL",
    "nova zelandia": "NZL", "new zealand": "NZL",
    "singapura": "SGP", "singapore": "SGP",
    "israel": "ISR", "isr": "ISR",
    "turquia": "TUR", "turkey": "TUR", "turkiye": "TUR",
    "grecia": "GRC", "greece": "GRC",
    "ucrania": "UKR", "ukraine": "UKR",
    "indonesia": "IDN", "idn": "IDN",
    "tailandia": "THA", "thailand": "THA",
    "vietna": "VNM", "vietnam": "VNM",
    "malasia": "MYS", "malaysia": "MYS",
    "filipinas": "PHL", "philippines": "PHL",
    "paquistao": "PAK", "pakistan": "PAK",
    "cuba": "CUB", "cub": "CUB",
    "costa rica": "CRI",
    "panama": "PAN",
    "taiwan": "TWN",
}

# Instituições/siglas de alta confiança para inferir país quando não há campo explícito
_INSTITUTION_HINTS = [
    (r"\b(ufba|usp|unicamp|ufrj|ufmg|unb|ufsc|ufrgs|ufpe|ufpr|ufc|ufpa|ufes|ufg|ufms|ufmt|ufpb|ufrn|ufpi|ufma|ufal|ufse|ufam|ufrb|uefs|uesb|unesp|uerj|uff|unifesp|unifal|unisinos|puc[\s\-]?(?:rio|sp|rs|mg|pr)|fgv|fiocruz|embrapa|inpe|cnpq|capes|fapesp|fapesb|ibict|universidade de sao paulo|universidade federal|universidade estadual|instituto federal|sao paulo|rio de janeiro|belo horizonte|salvador|brasilia|curitiba|porto alegre|recife|fortaleza|florianopolis)\b", "BRA"),
    (r"\b(mit|massachusetts institute|harvard|stanford|berkeley|caltech|princeton|yale|columbia university|carnegie mellon|cornell|chicago university|university of california|university of michigan|university of texas|university of washington|nyu|johns hopkins|penn state|georgia tech|google|microsoft|openai|ibm research|meta ai)\b", "USA"),
    (r"\b(oxford|cambridge|imperial college|ucl|london school of economics|king'?s college|university of edinburgh|university of manchester|university of london|oxford university)\b", "GBR"),
    (r"\b(universidade de lisboa|universidade do porto|universidade de coimbra|universidade nova de lisboa|universidade do minho|iscte|instituto superior tecnico|aveiro|algarve)\b", "PRT"),
    (r"\b(complutense|universitat de barcelona|autonoma de madrid|csic|universidad de granada|carlos iii|pompeu fabra|universitat politecnica de catalunya|salamanca|sevilla)\b", "ESP"),
    (r"\b(sorbonne|cnrs|inria|sciences po|ecole polytechnique|paris[\s\-]?(?:saclay|cite|nanterre)|universite de lyon|universite de toulouse|universite de bordeaux)\b", "FRA"),
    (r"\b(max planck|fraunhofer|eth zurich|tu munich|lmu munich|heidelberg|humboldt|freie universitat|rwth aachen|kit karlsruhe)\b", "DEU"),
    (r"\b(eth zurich|epfl|university of zurich|university of geneva)\b", "CHE"),
    (r"\b(university of toronto|mcgill|ubc|university of british columbia|university of waterloo|university of montreal|university of alberta)\b", "CAN"),
    (r"\b(tsinghua|peking university|fudan|zhejiang university|shanghai jiao tong|chinese academy of sciences)\b", "CHN"),
    (r"\b(university of tokyo|kyoto university|osaka university|riken)\b", "JPN"),
    (r"\b(university of melbourne|university of sydney|australian national university|monash|csiro|unsw)\b", "AUS"),
    (r"\b(universidad nacional autonoma de mexico|unam|tecnologico de monterrey|ipn)\b", "MEX"),
    (r"\b(universidad de buenos aires|uba|conicet|universidad nacional de la plata|cordoba)\b", "ARG"),
    (r"\b(pontificia universidad catolica de chile|universidad de chile)\b", "CHL"),
    (r"\b(universidad nacional de colombia|universidad de los andes)\b", "COL"),
    (r"\b(sapienza|bologna|polimi|politecnico di milano|torino|padova|cnr)\b", "ITA"),
    (r"\b(delft|amsterdam|leiden|utrecht|wageningen|eindhoven|erasmus)\b", "NLD"),
    (r"\b(ku leuven|ghent university|uclouvain)\b", "BEL"),
    (r"\b(uppsala|lund|karolinska|kth)\b", "SWE"),
    (r"\b(iit |iisc |indian institute of technology)\b", "IND"),
]


def _norm(raw: str) -> str:
    s = unicodedata.normalize("NFD", str(raw or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9\s\-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_world_countries() -> list[dict]:
    """Carrega os polígonos dos países (Natural Earth 110m CC0)."""
    global _WORLD_CACHE
    if _WORLD_CACHE is None:
        with open(_DATA_FILE, encoding="utf-8") as f:
            _WORLD_CACHE = json.load(f)
        for c in _WORLD_CACHE:
            iso3 = c["iso3"]
            c["name_pt"] = _PT_NAMES.get(iso3, c["name"])
    return _WORLD_CACHE


def equal_earth_project(lon_deg: float, lat_deg: float) -> tuple[float, float]:
    """Projeção Equal Earth (Terra Igual) em radianos escalados (Šavrič et al., 2018)."""
    lam = math.radians(max(-180.0, min(180.0, lon_deg)))
    phi = math.radians(max(-90.0, min(90.0, lat_deg)))
    sin_t = (_SQRT3 / 2.0) * math.sin(phi)
    sin_t = max(-1.0, min(1.0, sin_t))
    t = math.asin(sin_t)
    t2 = t * t
    t6 = t2 * t2 * t2
    x = (2.0 * _SQRT3 * lam * math.cos(t)) / (
        3.0 * (_A1 + 3.0 * _A2 * t2 + t6 * (7.0 * _A3 + 9.0 * _A4 * t2))
    )
    y = t * (_A1 + _A2 * t2 + t6 * (_A3 + _A4 * t2))
    return x, y


def equal_earth_outline(steps: int = 120) -> tuple[list[float], list[float]]:
    """Contorno do globo na projeção Equal Earth (bordas do oceano)."""
    xs, ys = [], []
    # Borda leste (lon=+180, lat -90 -> +90)
    for i in range(steps + 1):
        lat = -90.0 + 180.0 * (i / steps)
        x, y = equal_earth_project(180.0, lat)
        xs.append(x)
        ys.append(y)
    # Borda norte (+90, lon +180 -> -180)
    for i in range(steps + 1):
        lon = 180.0 - 360.0 * (i / steps)
        x, y = equal_earth_project(lon, 90.0)
        xs.append(x)
        ys.append(y)
    # Borda oeste (-180, lat +90 -> -90)
    for i in range(steps + 1):
        lat = 90.0 - 180.0 * (i / steps)
        x, y = equal_earth_project(-180.0, lat)
        xs.append(x)
        ys.append(y)
    # Borda sul (-90, lon -180 -> +180)
    for i in range(steps + 1):
        lon = -180.0 + 360.0 * (i / steps)
        x, y = equal_earth_project(lon, -90.0)
        xs.append(x)
        ys.append(y)
    return xs, ys


def point_in_ring(x: float, y: float, ring) -> bool:
    """Teste ponto-em-polígono (ray casting)."""
    inside = False
    n = len(ring)
    if n < 3:
        return False
    px, py = ring[n - 1]
    for qx, qy in ring:
        if (qy > y) != (py > y):
            denom = (py - qy)
            if denom != 0.0 and x < (px - qx) * (y - qy) / denom + qx:
                inside = not inside
        px, py = qx, qy
    return inside


def normalize_country(raw: str) -> tuple[str, str] | None:
    """Normaliza nome ou código de país para (ISO3, nome_pt)."""
    if not raw:
        return None
    s = raw.strip()
    up = s.upper()
    if up in _ISO2_TO_ISO3:
        iso3 = _ISO2_TO_ISO3[up]
        return iso3, _PT_NAMES.get(iso3, _iso3_to_name(iso3))
    if len(up) == 3 and up in {c["iso3"] for c in load_world_countries()}:
        return up, _PT_NAMES.get(up, _iso3_to_name(up))
    n = _norm(s)
    if n in _NAME_ALIASES:
        iso3 = _NAME_ALIASES[n]
        return iso3, _PT_NAMES.get(iso3, _iso3_to_name(iso3))
    # Correspondência direta com nomes do Natural Earth
    for c in load_world_countries():
        if _norm(c["name"]) == n:
            return c["iso3"], c["name_pt"]
    return None


def _iso3_to_name(iso3: str) -> str:
    if iso3 in _PT_NAMES:
        return _PT_NAMES[iso3]
    for c in load_world_countries():
        if c["iso3"] == iso3:
            return c["name"]
    return iso3


def infer_country(ref) -> tuple[str, str] | None:
    """Determina (ISO3, nome_pt) a partir de ref.country ou ref.institution."""
    explicit = getattr(ref, "country", "") or ""
    if explicit:
        found = normalize_country(explicit)
        if found:
            return found

    inst = getattr(ref, "institution", "") or ""
    if not inst:
        return None
    norm_inst = _norm(inst)
    # 1. Procura nome explícito de país no texto da instituição
    for alias, iso3 in sorted(_NAME_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if len(alias) <= 2:
            continue
        if re.search(rf"\b{re.escape(alias)}\b", norm_inst):
            return iso3, _PT_NAMES.get(iso3, _iso3_to_name(iso3))
    # 2. Procura siglas/instituições de alta confiança
    for pattern, iso3 in _INSTITUTION_HINTS:
        if re.search(pattern, norm_inst):
            return iso3, _PT_NAMES.get(iso3, _iso3_to_name(iso3))
    return None


def aggregate_citations_by_country(refs: list) -> tuple[dict, int, int]:
    """Agrega citações por país identificado.

    Retorna (mapa_iso3, qtd_com_pais, total_refs).
    Cada entrada em mapa_iso3 contém:
      iso3, name, citations, papers, top_title, top_author, top_citations, top_ref
    """
    agg = {}
    identified = 0
    for r in refs:
        c = infer_country(r)
        if not c:
            continue
        identified += 1
        iso3, name_pt = c
        cit = r.citations if r.citations is not None else 0
        entry = agg.get(iso3)
        if entry is None:
            entry = {
                "iso3": iso3,
                "name": name_pt,
                "citations": 0,
                "papers": 0,
                "top_title": r.title or "(Sem título)",
                "top_author": r.authors[0] if r.authors else "Autor não informado",
                "top_citations": cit,
                "top_ref": r,
            }
            agg[iso3] = entry
        entry["citations"] += cit
        entry["papers"] += 1
        if cit > entry["top_citations"] or (entry["top_ref"] is None):
            entry["top_citations"] = cit
            entry["top_title"] = r.title or "(Sem título)"
            entry["top_author"] = r.authors[0] if r.authors else "Autor não informado"
            entry["top_ref"] = r
    return agg, identified, len(refs)
