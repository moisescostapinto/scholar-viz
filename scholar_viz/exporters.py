"""Exportação do subconjunto de referências para .bib, .ris, .csv e .xlsx."""
import csv
import re
import unicodedata


_BIB_TYPE_MAP = {
    "Artigo": "article",
    "Livro": "book",
    "Capítulo": "incollection",
    "Conferência": "inproceedings",
    "Evento": "inproceedings",
    "TCC": "mastersthesis",
    "Dissertação": "mastersthesis",
    "Tese": "phdthesis",
    "Tese/Dissertação": "phdthesis",
    "Relatório": "techreport",
    "Preprint": "misc",
}

_RIS_TYPE_MAP = {
    "Artigo": "JOUR",
    "Livro": "BOOK",
    "Capítulo": "CHAP",
    "Conferência": "CONF",
    "Evento": "CONF",
    "TCC": "THES",
    "Dissertação": "THES",
    "Tese": "THES",
    "Tese/Dissertação": "THES",
    "Relatório": "RPRT",
}


def _slug_key(ref, idx: int) -> str:
    base = ref.authors[0].split()[-1] if ref.authors else (ref.title.split()[0] if ref.title else "ref")
    base = unicodedata.normalize("NFD", base)
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    base = re.sub(r"[^a-zA-Z0-9]", "", base).lower() or "ref"
    yr = str(ref.year) if ref.year else "sd"
    return f"{base}{yr}_{idx}"


def _esc_bib(val: str) -> str:
    return (val or "").replace("{", "").replace("}", "").strip()


def export_bibtex(refs: list, path: str) -> int:
    blocks = []
    for idx, r in enumerate(refs, start=1):
        etype = _BIB_TYPE_MAP.get(r.doc_type, "article")
        key = _slug_key(r, idx)
        fields = []
        if r.title:
            fields.append(f"  title = {{{_esc_bib(r.title)}}}")
        if r.authors:
            fields.append(f"  author = {{{' and '.join(_esc_bib(a) for a in r.authors)}}}")
        if r.year:
            fields.append(f"  year = {{{r.year}}}")
        if r.venue:
            vkey = "booktitle" if etype in ("inproceedings", "incollection") else "journal"
            fields.append(f"  {vkey} = {{{_esc_bib(r.venue)}}}")
        if r.institution:
            fields.append(f"  institution = {{{_esc_bib(r.institution)}}}")
        if r.keywords:
            fields.append(f"  keywords = {{{', '.join(_esc_bib(k) for k in r.keywords)}}}")
        if r.doi:
            fields.append(f"  doi = {{{_esc_bib(r.doi)}}}")
        if r.url:
            fields.append(f"  url = {{{_esc_bib(r.url)}}}")
        if r.abstract:
            fields.append(f"  abstract = {{{_esc_bib(r.abstract)}}}")
        if r.language:
            fields.append(f"  language = {{{_esc_bib(r.language)}}}")
        if r.citations is not None:
            fields.append(f"  citations = {{{r.citations}}}")
        blocks.append(f"@{etype}{{{key},\n" + ",\n".join(fields) + "\n}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(blocks) + ("\n" if blocks else ""))
    return len(refs)


def export_ris(refs: list, path: str) -> int:
    lines = []
    for r in refs:
        rtype = _RIS_TYPE_MAP.get(r.doc_type, "JOUR")
        lines.append(f"TY  - {rtype}")
        if r.title:
            lines.append(f"TI  - {r.title}")
        for a in r.authors:
            lines.append(f"AU  - {a}")
        if r.year:
            lines.append(f"PY  - {r.year}")
        if r.venue:
            lines.append(f"JO  - {r.venue}")
        if r.institution:
            lines.append(f"PB  - {r.institution}")
        for kw in r.keywords:
            lines.append(f"KW  - {kw}")
        if r.doi:
            lines.append(f"DO  - {r.doi}")
        if r.url:
            lines.append(f"UR  - {r.url}")
        if r.abstract:
            lines.append(f"AB  - {r.abstract}")
        if r.language:
            lines.append(f"LA  - {r.language}")
        if r.notes:
            lines.append(f"N1  - {r.notes}")
        lines.append("ER  - ")
        lines.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return len(refs)


_TABLE_HEADERS = [
    "Título", "Autores", "Ano", "Local", "Instituição", "Citações",
    "Palavras-chave", "DOI", "URL", "Tipo", "Idioma", "Resumo", "Triagem", "Notas", "PDF (OA)",
]


def _ref_row(r) -> list:
    return [
        r.title,
        "; ".join(r.authors),
        r.year if r.year is not None else "",
        r.venue,
        r.institution,
        r.citations if r.citations is not None else "",
        "; ".join(r.keywords),
        r.doi,
        r.url,
        r.doc_type,
        r.language,
        r.abstract,
        r.triage,
        r.notes,
        r.oa_url,
    ]


def export_csv(refs: list, path: str) -> int:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(_TABLE_HEADERS)
        for r in refs:
            writer.writerow(_ref_row(r))
    return len(refs)


def export_xlsx(refs: list, path: str) -> int:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Referências"
    ws.append(_TABLE_HEADERS)
    fill = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")
    font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
    for r in refs:
        ws.append(_ref_row(r))
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)
    return len(refs)


def export_references(refs: list, path: str) -> int:
    """Exporta detectando o formato pela extensão (.bib, .ris, .csv, .xlsx)."""
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    if ext == "bib":
        return export_bibtex(refs, path)
    if ext == "ris":
        return export_ris(refs, path)
    if ext == "csv":
        return export_csv(refs, path)
    if ext == "xlsx":
        return export_xlsx(refs, path)
    raise ValueError(f"Formato de exportação não suportado: .{ext}. Use .bib, .ris, .csv ou .xlsx.")
