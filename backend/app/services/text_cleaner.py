import re


class TextCleaner:
    """
    Cleans and normalizes extracted document text.
    Handles unnecessary whitespace, broken hyphenated line endings,
    and preserves paragraph boundaries.
    """

    @classmethod
    def clean(cls, raw_text: str) -> str:
        if not raw_text:
            return ""

        # Normalize line breaks
        text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

        # Remove control characters except newline and tab
        text = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", text)

        # Fix hyphenated words broken across line breaks (e.g., "infor-\nmation" -> "information")
        text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)

        # Replace standalone single line breaks inside paragraphs with a space,
        # but preserve genuine paragraph boundaries (\n\n)
        paragraphs = text.split("\n\n")
        cleaned_paragraphs = []

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            # In each paragraph, replace internal newlines and multiple spaces with a single space
            lines = [re.sub(r"\s+", " ", line.strip()) for line in para.split("\n") if line.strip()]
            cleaned_para = " ".join(lines)
            cleaned_para = re.sub(r"\s+", " ", cleaned_para).strip()
            if cleaned_para:
                cleaned_paragraphs.append(cleaned_para)

        return "\n\n".join(cleaned_paragraphs)
