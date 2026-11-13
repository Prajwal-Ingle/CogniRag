import pytest
from app.services.text_cleaner import TextCleaner
from app.services.text_chunker import TextChunker, DocumentChunk
from app.services.document_loader import ExtractedDocument, ExtractedPage


def test_text_cleaner_whitespace_and_hyphenation():
    raw = "This is a demon-\nstration of text   with   extra    spaces.\r\n\r\nSecond paragraph here."
    cleaned = TextCleaner.clean(raw)
    assert "demonstration" in cleaned
    assert "extra spaces." in cleaned
    assert "Second paragraph here." in cleaned
    assert "\n\n" in cleaned  # Preserves paragraph separation


def test_text_cleaner_control_characters():
    raw = "Clean\x00 text\x07 without\x1F weird chars."
    cleaned = TextCleaner.clean(raw)
    assert cleaned == "Clean text without weird chars."


def test_chunker_short_text():
    chunker = TextChunker(chunk_size=100, chunk_overlap=20)
    page_text = "This is a short document page that easily fits within one chunk."
    chunks = chunker.chunk_page(
        text=page_text,
        document_id="doc-123",
        filename="test.pdf",
        page_number=1,
        start_chunk_index=0
    )
    assert len(chunks) == 1
    assert chunks[0].chunk_id == "doc-123_p1_c0"
    assert chunks[0].page_number == 1
    assert chunks[0].filename == "test.pdf"
    assert chunks[0].content == page_text


def test_chunker_long_text_overlap():
    chunker = TextChunker(chunk_size=30, chunk_overlap=10)
    sentences = [f"This is sentence number {i} providing important information." for i in range(15)]
    text = " ".join(sentences)

    chunks = chunker.chunk_page(
        text=text,
        document_id="doc-abc",
        filename="research.pdf",
        page_number=2,
        start_chunk_index=0
    )

    assert len(chunks) > 1
    # Check each chunk has metadata preserved
    for chunk in chunks:
        assert chunk.document_id == "doc-abc"
        assert chunk.filename == "research.pdf"
        assert chunk.page_number == 2
        assert chunk.chunk_id.startswith("doc-abc_p2_c")


def test_chunker_empty_page():
    chunker = TextChunker(chunk_size=100, chunk_overlap=20)
    chunks = chunker.chunk_page(
        text="   \n\n  \t  ",
        document_id="doc-123",
        filename="test.pdf",
        page_number=1
    )
    assert len(chunks) == 0


def test_chunk_document_multi_page():
    chunker = TextChunker(chunk_size=50, chunk_overlap=10)
    extracted = ExtractedDocument(
        filename="multi_page.pdf",
        file_type="pdf",
        total_pages=3,
        pages=[
            ExtractedPage(page_number=1, text="Page one introduces the topic of agriculture."),
            ExtractedPage(page_number=2, text="   "),  # Empty page
            ExtractedPage(page_number=3, text="Page three discusses cotton blight disease management and remedies.")
        ]
    )

    chunks = chunker.chunk_document(extracted, document_id="doc-multi-1")
    assert len(chunks) == 2
    assert chunks[0].page_number == 1
    assert chunks[0].document_id == "doc-multi-1"
    assert "Page one" in chunks[0].content

    assert chunks[1].page_number == 3
    assert chunks[1].document_id == "doc-multi-1"
    assert "Page three discusses cotton blight" in chunks[1].content


def test_invalid_chunk_overlap():
    with pytest.raises(ValueError) as exc:
        TextChunker(chunk_size=100, chunk_overlap=100)
    assert "chunk_overlap must be strictly less than chunk_size" in str(exc.value)
