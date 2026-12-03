import os
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel

try:
    import pymupdf
except ImportError:  # pragma: no cover - lightweight cloud runtime uses pypdf
    pymupdf = None

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None

from app.utils.logging import logger


class ExtractedPage(BaseModel):
    page_number: int  # 1-indexed
    text: str


class ExtractedDocument(BaseModel):
    filename: str
    file_type: str
    total_pages: int
    pages: List[ExtractedPage]


class DocumentLoaderError(Exception):
    """Custom exception raised when document extraction fails."""
    pass


class DocumentLoader:
    """
    Service for extracting raw text and page-level metadata from PDF and TXT files.
    """

    SUPPORTED_EXTENSIONS = {".pdf", ".txt"}

    @classmethod
    def extract(cls, file_path: str | Path, original_filename: Optional[str] = None) -> ExtractedDocument:
        path = Path(file_path)
        if not path.exists():
            raise DocumentLoaderError(f"File not found: {file_path}")

        filename = original_filename or path.name
        ext = path.suffix.lower()

        if ext not in cls.SUPPORTED_EXTENSIONS:
            raise DocumentLoaderError(
                f"Unsupported file format '{ext}'. Supported formats: {', '.join(cls.SUPPORTED_EXTENSIONS)}"
            )

        if ext == ".pdf":
            return cls._extract_pdf(path, filename)
        elif ext == ".txt":
            return cls._extract_txt(path, filename)
        else:
            raise DocumentLoaderError(f"Unhandled file extension: {ext}")

    @classmethod
    def _extract_pdf(cls, file_path: Path, filename: str) -> ExtractedDocument:
        logger.info(f"Extracting PDF text from {file_path}")
        if pymupdf is not None:
            return cls._extract_pdf_pymupdf(file_path, filename)
        if PdfReader is not None:
            return cls._extract_pdf_pypdf(file_path, filename)
        raise DocumentLoaderError("No PDF extraction library installed (requires pymupdf or pypdf).")

    @classmethod
    def _extract_pdf_pymupdf(cls, file_path: Path, filename: str) -> ExtractedDocument:
        try:
            doc = pymupdf.open(file_path)
        except Exception as e:
            logger.error(f"Failed to open PDF {file_path}: {e}")
            raise DocumentLoaderError(f"Corrupted or invalid PDF file: {str(e)}") from e

        try:
            pages: List[ExtractedPage] = []
            total_pages = len(doc)

            for page_index in range(total_pages):
                page_num = page_index + 1
                try:
                    page = doc.load_page(page_index)
                    text = page.get_text("text") or ""
                except Exception as page_err:
                    logger.warning(f"Error reading page {page_num} of {filename}: {page_err}")
                    text = ""

                pages.append(ExtractedPage(page_number=page_num, text=text))

            doc.close()

            if not pages:
                pages.append(ExtractedPage(page_number=1, text=""))

            return ExtractedDocument(
                filename=filename,
                file_type="pdf",
                total_pages=len(pages),
                pages=pages
            )
        except Exception as e:
            if not doc.is_closed:
                doc.close()
            raise DocumentLoaderError(f"Failed during PDF text extraction: {str(e)}") from e

    @classmethod
    def _extract_pdf_pypdf(cls, file_path: Path, filename: str) -> ExtractedDocument:
        try:
            reader = PdfReader(str(file_path))
        except Exception as e:
            logger.error(f"Failed to open PDF with pypdf {file_path}: {e}")
            raise DocumentLoaderError(f"Corrupted or invalid PDF file: {str(e)}") from e

        try:
            pages: List[ExtractedPage] = []
            for page_index, page in enumerate(reader.pages):
                page_num = page_index + 1
                try:
                    text = page.extract_text() or ""
                except Exception as page_err:
                    logger.warning(f"Error reading page {page_num} of {filename}: {page_err}")
                    text = ""
                pages.append(ExtractedPage(page_number=page_num, text=text))

            if not pages:
                pages.append(ExtractedPage(page_number=1, text=""))

            return ExtractedDocument(
                filename=filename,
                file_type="pdf",
                total_pages=len(pages),
                pages=pages
            )
        except Exception as e:
            raise DocumentLoaderError(f"Failed during PDF text extraction: {str(e)}") from e

    @classmethod
    def _extract_txt(cls, file_path: Path, filename: str) -> ExtractedDocument:
        logger.info(f"Extracting TXT text from {file_path}")
        encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
        content = None

        for enc in encodings:
            try:
                with open(file_path, "r", encoding=enc) as f:
                    content = f.read()
                break
            except (UnicodeDecodeError, LookupError):
                continue

        if content is None:
            raise DocumentLoaderError(f"Failed to decode text file '{filename}' with supported encodings.")

        # If file contains form-feed characters (\x0c or \f), treat them as page breaks
        raw_pages = content.split("\x0c") if "\x0c" in content else [content]
        pages: List[ExtractedPage] = []

        for idx, page_text in enumerate(raw_pages, start=1):
            pages.append(ExtractedPage(page_number=idx, text=page_text))

        return ExtractedDocument(
            filename=filename,
            file_type="txt",
            total_pages=len(pages),
            pages=pages
        )
