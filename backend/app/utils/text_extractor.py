"""Extract plain text from typed documents: .txt, .docx, .pdf"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {'.txt', '.docx', '.pdf'}


def extract_text_from_file(file_path: str) -> tuple[str, float]:
    """
    Extract text from a typed document.
    Returns (text, confidence) — confidence 1.0 for txt/docx, 0.85 for PDF.
    """
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == '.txt':
        return _extract_from_txt(path)
    elif ext == '.docx':
        return _extract_from_docx(path)
    elif ext == '.pdf':
        return _extract_from_pdf(path)
    else:
        logger.warning(f"[TEXT_EXTRACTOR] Unsupported extension for text extraction: {ext}")
        return "", 0.0


def _extract_from_txt(path: Path) -> tuple[str, float]:
    try:
        text = path.read_text(encoding='utf-8', errors='ignore')
        return text.strip(), 1.0
    except Exception as e:
        logger.error(f"[TEXT_EXTRACTOR] .txt extraction failed: {e}")
        return "", 0.0


def _extract_from_docx(path: Path) -> tuple[str, float]:
    try:
        from docx import Document
        doc = Document(str(path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        # Also extract text from tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        paragraphs.append(cell.text.strip())
        text = '\n'.join(paragraphs)
        return text.strip(), 1.0
    except Exception as e:
        logger.error(f"[TEXT_EXTRACTOR] .docx extraction failed: {e}")
        return "", 0.0


def _extract_from_pdf(path: Path) -> tuple[str, float]:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        pages_text = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text and page_text.strip():
                pages_text.append(page_text.strip())
        text = '\n'.join(pages_text)
        if not text.strip():
            return "", 0.0
        return text.strip(), 0.85
    except Exception as e:
        logger.error(f"[TEXT_EXTRACTOR] .pdf extraction failed: {e}")
        return "", 0.0


def is_typed_document(file_path: str) -> bool:
    """Return True if file is a typed document (not an image or other binary)."""
    ext = Path(file_path).suffix.lower()
    return ext in SUPPORTED_EXTENSIONS
