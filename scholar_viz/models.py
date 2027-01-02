"""Modelo de dados de uma referência bibliográfica."""
from dataclasses import dataclass, field


@dataclass
class Reference:
    title: str = ""
    authors: list = field(default_factory=list)   # ["João Silva", "Maria Santos"]
    year: int | None = None
    venue: str = ""                                # periódico ou conferência
    institution: str = ""                          # instituição do autor (quando presente)
    citations: int | None = None
    keywords: list = field(default_factory=list)
