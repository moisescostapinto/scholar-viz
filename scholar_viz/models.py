"""Modelo de dados de uma referência bibliográfica."""
from dataclasses import dataclass, field, asdict


TRIAGE_OPTIONS = ("", "incluir", "talvez", "excluir")
TRIAGE_LABELS = {
    "": "Sem triagem",
    "incluir": "Incluir",
    "talvez": "Talvez",
    "excluir": "Excluir",
}

DOC_TYPE_OPTIONS = (
    "Artigo",
    "Livro",
    "Capítulo",
    "Conferência",
    "Evento",
    "TCC",
    "Dissertação",
    "Tese",
    "Tese/Dissertação",
    "Relatório",
    "Preprint",
    "Outro",
)


@dataclass
class Reference:
    title: str = ""
    authors: list = field(default_factory=list)   # ["João Silva", "Maria Santos"]
    year: int | None = None
    venue: str = ""                                # periódico ou conferência
    institution: str = ""                          # instituição do autor (quando presente)
    country: str = ""                              # país identificado (nome ou código ISO)
    citations: int | None = None
    keywords: list = field(default_factory=list)
    doi: str = ""
    abstract: str = ""
    url: str = ""
    oa_url: str = ""                               # link direto de acesso aberto (PDF/texto completo)
    doc_type: str = ""                             # Artigo, Livro, Capítulo, Conferência, Tese, Outro
    language: str = ""
    triage: str = ""                               # "", "incluir", "talvez", "excluir"
    notes: str = ""
    source_file: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Reference":
        valid = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in (data or {}).items() if k in valid}
        if isinstance(filtered.get("authors"), tuple):
            filtered["authors"] = list(filtered["authors"])
        if isinstance(filtered.get("keywords"), tuple):
            filtered["keywords"] = list(filtered["keywords"])
        return cls(**filtered)
