#!/usr/bin/env python3
"""Extract text from PDF files in the chat export directories."""

import os
import sqlite3
from pathlib import Path
from PyPDF2 import PdfReader

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "investigation.db"

CHAT_DIRS = {
    "XMW": BASE_DIR / "XMW Chat History - 3-9-26",
    "TrashTalk": BASE_DIR / "Trash Talk Chat History - 3-9-26",
}


def extract_pdf_text(filepath):
    """Extract text from a PDF file."""
    try:
        reader = PdfReader(str(filepath))
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text.strip()
    except Exception as e:
        return f"[ERROR extracting: {e}]"


def main():
    print("=" * 60)
    print("PDF TEXT EXTRACTION")
    print("=" * 60)

    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()

    for chat_name, chat_dir in CHAT_DIRS.items():
        files_dir = chat_dir / "files"
        if not files_dir.exists():
            continue

        print(f"\n--- {chat_name} files ---")
        for filepath in sorted(files_dir.iterdir()):
            if filepath.suffix.lower() == '.pdf':
                print(f"  Extracting: {filepath.name}")
                text = extract_pdf_text(filepath)
                size = filepath.stat().st_size

                c.execute("""
                    INSERT INTO files (path, filename, file_type, size_bytes, extracted_text, chat)
                    VALUES (?, ?, 'pdf', ?, ?, ?)
                """, (str(filepath), filepath.name, size, text, chat_name))

                if text and not text.startswith('[ERROR'):
                    preview = text[:200].replace('\n', ' ')
                    print(f"    {len(text):,} chars extracted")
                    print(f"    Preview: {preview}")
                else:
                    print(f"    {text}")

            elif filepath.suffix.lower() in ('.png', '.jpg', '.jpeg', '.gif', '.mp3', '.mp4', '.webm'):
                c.execute("""
                    INSERT INTO files (path, filename, file_type, size_bytes, chat)
                    VALUES (?, ?, ?, ?, ?)
                """, (str(filepath), filepath.name, filepath.suffix.lower().lstrip('.'),
                      filepath.stat().st_size, chat_name))

    conn.commit()

    # Summary
    c.execute("SELECT COUNT(*) FROM files WHERE file_type = 'pdf'")
    print(f"\nTotal PDFs indexed: {c.fetchone()[0]}")
    c.execute("SELECT COUNT(*) FROM files WHERE extracted_text IS NOT NULL AND extracted_text != ''")
    print(f"PDFs with extracted text: {c.fetchone()[0]}")
    c.execute("SELECT COUNT(*) FROM files")
    print(f"Total files indexed: {c.fetchone()[0]}")

    conn.close()


if __name__ == "__main__":
    main()
