"""Load CMS reference documents from the local source directory."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CMSReferenceBundle:
    files: list[str]
    summary: str
    terms: list[str]


def load_cms_reference(source_dir: str | Path = "source") -> CMSReferenceBundle:
    base = Path(source_dir)
    if not base.exists() or not base.is_dir():
        return CMSReferenceBundle(files=[], summary="", terms=[])

    pdf_paths = sorted(base.glob("*.pdf"))
    if not pdf_paths:
        return CMSReferenceBundle(files=[], summary="", terms=[])

    extracted_chunks: list[str] = []
    file_names = [path.name for path in pdf_paths]
    for pdf_path in pdf_paths:
        text = _extract_pdf_text(pdf_path)
        if text:
            extracted_chunks.append(text)

    combined_text = "\n".join(extracted_chunks)
    terms = _extract_terms(" ".join(file_names) + "\n" + combined_text)

    # Keep summary compact to avoid polluting extraction input.
    summary_parts = [
        f"reference_files={len(file_names)}",
        "files=" + ", ".join(file_names),
    ]
    if terms:
        summary_parts.append("terms=" + ", ".join(terms[:80]))
    summary = "\n".join(summary_parts)
    return CMSReferenceBundle(files=file_names, summary=summary, terms=terms)


def _extract_pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
    except Exception:
        return ""

    try:
        reader = PdfReader(str(path))
    except Exception:
        return ""

    parts: list[str] = []
    for page in reader.pages[:30]:
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""
        if page_text:
            parts.append(page_text)
        if sum(len(item) for item in parts) >= 12000:
            break

    text = "\n".join(parts)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:12000]


def _extract_terms(text: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_\-/.]{2,}|[가-힣]{2,}", text)
    blocked = {
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "from",
        "회의",
        "관련",
        "운영",
        "기준",
        "요약",
        "문서",
        "정의",
    }
    normalized = [token.strip().lower() for token in tokens]
    normalized = [token for token in normalized if token not in blocked]
    counts = Counter(normalized)
    return [token for token, _ in counts.most_common(160)]

