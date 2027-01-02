"""Persistência de sessões/projetos do Scholar Viz (.sviz em JSON)."""
import json
from datetime import datetime

from .models import Reference

PROJECT_VERSION = 1


def save_project(path: str, refs: list, filters: dict | None = None,
                 settings: dict | None = None, source_files: list | None = None,
                 ai_analyses: dict | None = None) -> None:
    payload = {
        "format": "scholar-viz-project",
        "version": PROJECT_VERSION,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "source_files": list(source_files or []),
        "filters": dict(filters or {}),
        "settings": dict(settings or {}),
        "ai_analyses": dict(ai_analyses or {}),
        "references": [r.to_dict() for r in refs],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_project(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("format") != "scholar-viz-project":
        raise ValueError("Arquivo não é um projeto válido do Scholar Viz (.sviz).")
    refs = [Reference.from_dict(item) for item in (data.get("references") or [])]
    return {
        "version": data.get("version", 1),
        "saved_at": data.get("saved_at", ""),
        "source_files": list(data.get("source_files") or []),
        "filters": dict(data.get("filters") or {}),
        "settings": dict(data.get("settings") or {}),
        "ai_analyses": dict(data.get("ai_analyses") or {}),
        "references": refs,
    }
