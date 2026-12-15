"""Document management, secure upload, text/OCR extraction, entity parsing, and summarization."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pypdf import PdfReader

from backend.config import UPLOAD_DIR
from backend.services.i18n_service import get_language_meta

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB


def save_uploaded_file(workspace_id: str, filename: str, raw_bytes: bytes) -> tuple[Path, str, int]:
    """Validate and save an uploaded file into the workspace's isolated upload folder."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise ValueError("File exceeds maximum allowed size of 25 MB.")

    ws_dir = UPLOAD_DIR / workspace_id
    ws_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
    stored_path = ws_dir / f"{uuid.uuid4().hex[:12]}_{safe_name}"
    stored_path.write_bytes(raw_bytes)
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    return stored_path, checksum, len(raw_bytes)


def extract_text_and_ocr(file_path: Path, mime_type: str | None = None, language: str = "en") -> tuple[str, str]:
    """Extract text from PDF, DOCX, TXT, or run Tesseract OCR on images if available."""
    ext = file_path.suffix.lower()
    try:
        if ext == ".pdf":
            reader = PdfReader(str(file_path))
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            text = "\n\n".join(p for p in pages if p)
            if text:
                return text, "pypdf_text_extraction"
            return "[Scanned PDF with no embedded text layer. Upload clear text PDF or configure Tesseract OCR for scanned pages.]", "pdf_no_text_layer"

        if ext == ".docx":
            doc = DocxDocument(str(file_path))
            parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_txt:
                        parts.append(row_txt)
            return "\n".join(parts), "python_docx_extraction"

        if ext == ".txt":
            return file_path.read_text(encoding="utf-8", errors="replace"), "plain_text"

        if ext in {".png", ".jpg", ".jpeg", ".webp"}:
            tesseract_bin = shutil.which("tesseract")
            ocr_lang = get_language_meta(language)["ocr_lang"]
            if tesseract_bin:
                proc = subprocess.run(
                    [tesseract_bin, str(file_path), "stdout", "-l", ocr_lang],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout.strip(), "tesseract_ocr"
            return (
                "[Image uploaded securely. Local Tesseract OCR binary not installed on host; "
                "add manual notes or install Tesseract OCR for automatic image text extraction.]"
            ), "image_ocr_unavailable"

        return "[Legacy .doc format stored; convert to .docx or .pdf for automatic text extraction.]", "legacy_doc"
    except Exception as exc:
        return f"[Text extraction error: {type(exc).__name__}]", "extraction_error"


def extract_legal_entities(text: str) -> dict[str, Any]:
    """Extract Indian legal sections, CNR numbers, dates, and court/case references via regex."""
    if not text:
        return {"cnr_numbers": [], "dates": [], "sections": [], "case_numbers": [], "courts": []}

    cnr_numbers = sorted(set(re.findall(r"\b[A-Z]{4}[0-9]{12}\b", text.upper())))
    dates = sorted(
        set(
            re.findall(
                r"\b(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    sections = sorted(
        set(
            re.findall(
                r"\b(?:Section|Sec\.?|S\.?|Article|Art\.?|Order)\s+[A-Z0-9]+(?:\s*\([0-9a-zA-Z]+\))?(?:\s+of\s+(?:BNS|BNSS|BSA|IPC|CrPC|CPC|NI Act|Constitution|Contract Act|HMA|Specific Relief Act))?",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    case_numbers = sorted(
        set(
            re.findall(
                r"\b(?:CS\s*\(?COMM\)?|WP\s*\(?C\)?|CRL\.?M\.?C\.?|C\.?C\.?|FAO|RFA|SLP|Bail Appln\.?)\s*(?:No\.?)?\s*\d+/\d{4}\b",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    courts = sorted(
        set(
            re.findall(
                r"(?:Supreme Court of India|High Court of [A-Za-z &]+|District (?:& Sessions )?Judge[^,\n.]{0,50}|Metropolitan Magistrate[^,\n.]{0,40}|Tis Hazari Courts|Patiala House Courts|Saket Courts)",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    return {
        "cnr_numbers": cnr_numbers[:10],
        "dates": dates[:15],
        "sections": sections[:20],
        "case_numbers": case_numbers[:10],
        "courts": courts[:10],
    }


def summarize_document_text(filename: str, category: str, text: str, entities: dict[str, Any]) -> str:
    """Produce a concise, fact-grounded summary of an uploaded legal document."""
    cleaned = " ".join((text or "").split())
    if not cleaned or cleaned.startswith("["):
        return f"Document '{filename}' ({category}). {cleaned}"

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    preview = " ".join(sentences[:4])[:650]
    parts = [f"**Document Summary ({category}):** {preview}"]
    if entities.get("sections"):
        parts.append(f"**Detected Legal References:** {', '.join(entities['sections'][:8])}")
    if entities.get("dates"):
        parts.append(f"**Detected Dates:** {', '.join(entities['dates'][:6])}")
    if entities.get("cnr_numbers"):
        parts.append(f"**Detected CNR:** {', '.join(entities['cnr_numbers'])}")
    return "\n".join(parts)
