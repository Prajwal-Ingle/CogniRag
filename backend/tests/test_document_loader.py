import gc
import os
import tempfile
import time
import pytest
import pymupdf
from pathlib import Path

from app.services.document_loader import DocumentLoader, DocumentLoaderError


def _safe_remove(path: str):
    gc.collect()
    for _ in range(5):
        try:
            if os.path.exists(path):
                os.remove(path)
            break
        except PermissionError:
            time.sleep(0.05)


def test_extract_txt_file():
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("Line 1 of plain text file.\nLine 2 with data.\x0cPage 2 after form feed.")
        tmp_path = f.name

    try:
        doc = DocumentLoader.extract(tmp_path, original_filename="test_sample.txt")
        assert doc.filename == "test_sample.txt"
        assert doc.file_type == "txt"
        assert doc.total_pages == 2
        assert "Line 1" in doc.pages[0].text
        assert "Page 2" in doc.pages[1].text
    finally:
        _safe_remove(tmp_path)


def test_extract_pdf_file():
    # Create a simple 2-page PDF with pymupdf
    pdf_doc = pymupdf.open()
    
    # Page 1
    page1 = pdf_doc.new_page()
    page1.insert_text((50, 72), "Cotton bacterial blight is caused by Xanthomonas albilineans.")
    
    # Page 2
    page2 = pdf_doc.new_page()
    page2.insert_text((50, 72), "Leaf lesions and defoliation are common symptoms on page 2.")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        tmp_path = f.name

    pdf_doc.save(tmp_path)
    pdf_doc.close()

    try:
        extracted = DocumentLoader.extract(tmp_path, original_filename="cotton_research.pdf")
        assert extracted.filename == "cotton_research.pdf"
        assert extracted.file_type == "pdf"
        assert extracted.total_pages == 2
        assert extracted.pages[0].page_number == 1
        assert "Cotton bacterial blight" in extracted.pages[0].text
        assert extracted.pages[1].page_number == 2
        assert "Leaf lesions" in extracted.pages[1].text
    finally:
        _safe_remove(tmp_path)


def test_unsupported_file_extension():
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as f:
        tmp_path = f.name

    try:
        with pytest.raises(DocumentLoaderError) as exc_info:
            DocumentLoader.extract(tmp_path)
        assert "Unsupported file format" in str(exc_info.value)
    finally:
        _safe_remove(tmp_path)


def test_file_not_found():
    with pytest.raises(DocumentLoaderError) as exc_info:
        DocumentLoader.extract("non_existent_file.pdf")
    assert "File not found" in str(exc_info.value)


def test_corrupted_pdf():
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(b"NOT A REAL PDF CONTENT RANDOM BYTES 123456")
        tmp_path = f.name

    try:
        with pytest.raises(DocumentLoaderError) as exc_info:
            DocumentLoader.extract(tmp_path)
        assert "Corrupted or invalid PDF" in str(exc_info.value)
    finally:
        _safe_remove(tmp_path)
