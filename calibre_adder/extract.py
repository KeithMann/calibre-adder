"""Extract metadata from ebook files.

Primary method: Calibre's ebook-meta tool (handles all supported formats).
Fallback: Manual parsing for EPUB (OPF), PDF (CIP/by-line/copyright), RTF.
"""

import os
import re
import subprocess
import zipfile
from collections.abc import Callable

from .models import BookMetadata

# --- Constants ---

PUBLISHER_WORDS = {
    "press",
    "publish",
    "books",
    "house",
    "inc",
    "ltd",
    "corp",
    "llc",
    "company",
    "group",
    "media",
    "edition",
    "foundation",
    "university",
    "institute",
    "society",
    "association",
    "all rights",
    "reserved",
}

# --- Logging ---

# Module-level log function, set by caller (GUI or CLI)
_log_fn: Callable[[str], None] | None = None


def set_log_function(fn: Callable[[str], None]) -> None:
    global _log_fn
    _log_fn = fn


def _log(msg: str) -> None:
    if _log_fn:
        _log_fn(msg)


# --- Anna's Archive filename parser ---


def parse_annas_archive_filename(filepath: str) -> BookMetadata | None:
    """Parse Anna's Archive download filenames.

    Format: Title -- Author -- Publisher info, edition, location, year -- Publisher -- ISBN -- hash -- Anna's Arc.ext
    Segments are separated by ' -- '.
    """
    basename = os.path.splitext(os.path.basename(filepath))[0]
    if " -- " not in basename:
        return None

    segments = [s.strip() for s in basename.split(" -- ")]
    if len(segments) < 3:
        return None

    meta = BookMetadata(filepath=filepath)
    _log(f"    Detected Anna's Archive filename ({len(segments)} segments)")

    # First segment is always the title
    # AA uses " _ " (space-underscore-space) as a subtitle separator
    title = segments[0].strip()
    title = re.sub(r"\s+_\s+", ": ", title)
    if title:
        meta.title = title
        meta.sources["title"] = "filename_aa"

    # Scan all segments for ISBNs
    for seg in segments:
        clean = seg.replace("-", "")
        isbn10, isbn13 = find_isbns(clean)
        if isbn13:
            meta.isbn13 = isbn13
        if isbn10:
            meta.isbn = isbn10

    # Second segment is usually the author
    if len(segments) >= 2:
        author_seg = segments[1]
        # Clean up common prefixes
        author_seg = re.sub(r"^(?:edited by|by)\s+", "", author_seg, flags=re.IGNORECASE)
        # Remove parenthetical role markers
        author_seg = re.sub(r"\s*\(editor\)", "", author_seg, flags=re.IGNORECASE)
        author_seg = re.sub(r"\s*\(ed\.?\)", "", author_seg, flags=re.IGNORECASE)
        author_seg = author_seg.strip()
        if author_seg and author_seg.lower() not in ("unknown", "anonymous", "various"):
            # Could be "Last, First" or "First Last"
            meta.authors = [author_seg]
            meta.sources["authors"] = "filename_aa"

    # Look for year in segments (4-digit number between 1400 and 2030)
    for seg in segments:
        m = re.search(r"\b(1[4-9]\d{2}|20[0-2]\d)\b", seg)
        if m:
            meta.year = m.group(1)
            break

    # Look for publisher (segment containing known publisher keywords or
    # the segment just before the ISBN segment)
    for i, seg in enumerate(segments):
        isbn10, isbn13 = find_isbns(seg.replace("-", ""))
        if isbn13 or isbn10:
            # Publisher is often 2 segments before ISBN
            if i >= 2:
                pub_candidate = segments[i - 1].strip()
                if pub_candidate and len(pub_candidate) > 2:
                    meta.publisher = pub_candidate
            break

    _log(f"    AA parsed: {meta.summary()}")
    return meta


# --- ISBN utilities ---

ISBN_10_RE = re.compile(r"\b(\d{9}[\dXx])\b")
ISBN_13_RE = re.compile(r"\b(97[89]\d{10})\b")


def find_isbns(text: str) -> tuple[str | None, str | None]:
    """Extract ISBN-10 and ISBN-13 from text."""
    isbn13 = None
    isbn10 = None
    for m in ISBN_13_RE.finditer(text):
        isbn13 = m.group(1)
        break
    for m in ISBN_10_RE.finditer(text):
        isbn10 = m.group(1).upper()
        break
    return isbn10, isbn13


# --- Calibre ebook-meta extraction ---


def extract_with_ebook_meta(filepath: str, ebook_meta_path: str) -> BookMetadata | None:
    """Extract metadata using Calibre's ebook-meta tool.

    This handles EPUB, PDF, MOBI, AZW, LIT, PDB, RTF, and many more formats.
    """
    try:
        result = subprocess.run(
            [ebook_meta_path, filepath],
            capture_output=True,
            text=True,
            timeout=30,
            errors="replace",
        )
        if result.returncode != 0:
            _log(f"    ebook-meta failed: {result.stderr[:100]}")
            return None

        output = result.stdout
        if not output.strip():
            return None

        meta = BookMetadata(filepath=filepath)
        _log(f"    ebook-meta output: {len(output)} chars")

        # Parse ebook-meta output (key : value format)
        fields = {}
        for line in output.split("\n"):
            if " : " in line:
                key, _, value = line.partition(" : ")
                key = key.strip().lower()
                value = value.strip()
                if value and value.lower() != "unknown":
                    fields[key] = value

        title = fields.get("title")
        if title and title.lower() != "unknown":
            meta.title = title
            meta.sources["title"] = "ebook_meta"

        authors = fields.get("author(s)")
        if authors and authors.lower() != "unknown":
            # ebook-meta uses " & " for multiple authors
            author_list = [a.strip() for a in authors.split("&") if a.strip()]
            author_list = [a for a in author_list if a.lower() not in ("unknown", "anonymous")]
            if author_list:
                meta.authors = author_list
                meta.sources["authors"] = "ebook_meta"

        publisher = fields.get("publisher")
        if publisher:
            meta.publisher = publisher

        language = fields.get("language") or fields.get("languages")
        if language:
            meta.language = language

        published = fields.get("published")
        if published:
            m = re.search(r"\b(\d{4})\b", published)
            if m:
                meta.year = m.group(1)

        comments = fields.get("comments")
        if comments:
            meta.description = comments[:500]

        series = fields.get("series")
        if series:
            meta.series = series

        series_idx = fields.get("series index")
        if series_idx:
            try:
                meta.series_index = float(series_idx)
            except ValueError:
                pass

        # Look for ISBNs in identifiers or tags
        identifiers = fields.get("identifiers")
        if identifiers:
            # Format: "isbn:1234567890, google:abc123"
            for ident in identifiers.split(","):
                ident = ident.strip()
                if ident.startswith("isbn:"):
                    isbn_val = ident[5:].replace("-", "")
                    if len(isbn_val) == 13:
                        meta.isbn13 = isbn_val
                    elif len(isbn_val) == 10:
                        meta.isbn = isbn_val

        tags = fields.get("tags")
        if tags:
            meta.subjects = [t.strip() for t in tags.split(",") if t.strip()][:10]

        _log(f"    ebook-meta found: {meta.summary()}")
        return meta

    except FileNotFoundError:
        _log("    ebook-meta not found")
        return None
    except subprocess.TimeoutExpired:
        _log("    ebook-meta timed out")
        return None
    except Exception as e:
        _log(f"    ebook-meta error: {e}")
        return None


# --- EPUB manual extraction ---


def extract_epub(filepath: str) -> BookMetadata:
    """Extract metadata from EPUB OPF (fallback if ebook-meta unavailable)."""
    meta = BookMetadata(filepath=filepath)

    try:
        with zipfile.ZipFile(filepath, "r") as z:
            opf_path = _find_opf(z)
            if not opf_path:
                return meta

            opf_data = z.read(opf_path).decode("utf-8", errors="replace")
            _parse_opf(opf_data, meta)
    except (zipfile.BadZipFile, Exception):
        pass

    return meta


def _find_opf(z: zipfile.ZipFile) -> str | None:
    try:
        container = z.read("META-INF/container.xml").decode("utf-8", errors="replace")
        m = re.search(r'full-path="([^"]+\.opf)"', container)
        if m:
            return m.group(1)
    except (KeyError, Exception):
        pass
    for name in z.namelist():
        if name.lower().endswith(".opf"):
            return name
    return None


def _parse_opf(opf_data: str, meta: BookMetadata) -> None:
    def dc_value(tag: str) -> str | None:
        m = re.search(rf"<(?:dc:)?{tag}[^>]*>([^<]+)</(?:dc:)?{tag}>", opf_data)
        return m.group(1).strip() if m else None

    def dc_values(tag: str) -> list[str]:
        return [
            m.group(1).strip()
            for m in re.finditer(rf"<(?:dc:)?{tag}[^>]*>([^<]+)</(?:dc:)?{tag}>", opf_data)
        ]

    title = dc_value("title")
    if title:
        meta.title = title
        meta.sources["title"] = "epub_opf"

    creators = dc_values("creator")
    authors = [a for a in creators if a and a.lower() not in ("unknown", "anonymous")]
    if authors:
        meta.authors = authors
        meta.sources["authors"] = "epub_opf"

    for ident in dc_values("identifier"):
        isbn10, isbn13 = find_isbns(ident.replace("-", ""))
        if isbn13:
            meta.isbn13 = isbn13
        if isbn10:
            meta.isbn = isbn10

    publisher = dc_value("publisher")
    if publisher:
        meta.publisher = publisher

    language = dc_value("language")
    if language:
        meta.language = language

    description = dc_value("description")
    if description:
        meta.description = description[:500]

    subjects = dc_values("subject")
    if subjects:
        meta.subjects = subjects


# --- PDF manual extraction ---

CIP_PATTERN = re.compile(
    r"Library of Congress Catalog(?:ing|uing)[\s-]*in[\s-]*Publication",
    re.IGNORECASE,
)


def extract_pdf(filepath: str, pdftotext_path: str = "pdftotext") -> BookMetadata:
    """Extract metadata from PDF using pdftotext on first pages."""
    meta = BookMetadata(filepath=filepath)

    basename = os.path.splitext(os.path.basename(filepath))[0]
    if basename and not re.match(r"^[\d_.-]+$", basename):
        meta.title = basename
        meta.sources["title"] = "filename"

    text = _pdftotext(filepath, pdftotext_path, pages=5)
    if not text:
        _log("    pdftotext: no text extracted")
        return meta

    isbn10, isbn13 = find_isbns(text)
    if isbn13:
        meta.isbn13 = isbn13
    if isbn10:
        meta.isbn = isbn10

    cip_author = _extract_cip_author(text)
    if cip_author:
        meta.authors = [cip_author]
        meta.sources["authors"] = "pdf_cip"

    if not meta.authors:
        by_author = _extract_by_line(text[:3000])
        if by_author:
            meta.authors = [by_author]
            meta.sources["authors"] = "pdf_by_line"

    if not meta.authors:
        cr_author = _extract_copyright_author(text[:5000])
        if cr_author:
            meta.authors = [cr_author]
            meta.sources["authors"] = "pdf_copyright"

    return meta


def _pdftotext(filepath: str, pdftotext_path: str, pages: int = 5) -> str | None:
    try:
        result = subprocess.run(
            [pdftotext_path, "-l", str(pages), "-layout", filepath, "-"],
            capture_output=True,
            text=True,
            timeout=30,
            errors="replace",
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
    except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
        pass
    return None


def _extract_cip_author(text: str) -> str | None:
    m = CIP_PATTERN.search(text)
    if not m:
        return None

    cip_text = text[m.end() : m.end() + 500]
    lines = [line.strip() for line in cip_text.split("\n") if line.strip()]

    for line in lines[:5]:
        if re.match(r"^\d{3}", line) or "ISBN" in line.upper():
            continue
        if re.match(r"^[\d\s.-]+$", line):
            continue
        if re.match(r"^[A-Z][a-z]+,\s+[A-Z]", line):
            author = re.sub(r",?\s*\d{4}\s*-\s*\d{0,4}\s*$", "", line)
            author = author.rstrip(".")
            if len(author) > 2:
                return author

    for line in lines[:8]:
        m2 = re.search(r"/\s*(?:by\s+)?([A-Z][a-zA-Z\s,.]+?)(?:\s*[;.]|$)", line)
        if m2:
            candidate = m2.group(1).strip().rstrip(".")
            if len(candidate) > 2:
                return candidate

    return None


def _extract_by_line(text: str) -> str | None:
    patterns = [
        r"(?:^|\n)\s*[Bb]y\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,3})\s*(?:\n|$)",
        r"[Aa]uthor:?\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,3})",
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            candidate = m.group(1).strip()
            if len(candidate) > 2 and candidate.lower() not in ("unknown", "anonymous"):
                return candidate
    return None


def _extract_copyright_author(text: str) -> str | None:

    patterns = [
        r"[Cc]opyright\s*(?:\(c\)|©)?\s*\d{4}(?:\s*[-,]\s*\d{4})?\s+(?:by\s+)?([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,3})",
        r"©\s*\d{4}(?:\s*[-,]\s*\d{4})?\s+(?:by\s+)?([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,3})",
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            candidate = m.group(1).strip()
            if not any(w in candidate.lower() for w in PUBLISHER_WORDS):
                if len(candidate) > 2:
                    return candidate
    return None


# --- RTF manual extraction ---


def extract_rtf(filepath: str) -> BookMetadata:
    meta = BookMetadata(filepath=filepath)

    basename = os.path.splitext(os.path.basename(filepath))[0]
    if basename:
        meta.title = basename
        meta.sources["title"] = "filename"

    try:
        with open(filepath, "r", encoding="latin-1", errors="replace") as f:
            content = f.read(10000)
    except Exception:
        return meta

    m = re.search(r"\{\\author\s+([^}]+)\}", content)
    if m:
        author = m.group(1).strip()
        if len(author) > 2 and author.lower() not in ("unknown", "anonymous"):
            meta.authors = [author]
            meta.sources["authors"] = "rtf_metadata"

    m = re.search(r"\{\\title\s+([^}]+)\}", content)
    if m:
        title = m.group(1).strip()
        if title and len(title) > 1:
            meta.title = title
            meta.sources["title"] = "rtf_metadata"

    if not meta.authors:
        plain = re.sub(r"\\[a-z]+\d*\s?", " ", content)
        plain = re.sub(r"[{}]", "", plain)
        plain = re.sub(r"\s+", " ", plain)
        by_author = _extract_by_line(plain[:3000])
        if by_author:
            meta.authors = [by_author]
            meta.sources["authors"] = "rtf_by_line"

    return meta


# --- Dispatcher ---

MANUAL_EXTRACTORS = {
    ".epub": extract_epub,
    ".rtf": extract_rtf,
}


def _find_ebook_meta(calibredb_path: str) -> str | None:
    """Find ebook-meta.exe next to calibredb.exe."""
    if not calibredb_path:
        return None
    calibre_dir = os.path.dirname(calibredb_path)
    candidate = os.path.join(calibre_dir, "ebook-meta.exe")
    if os.path.isfile(candidate):
        return candidate
    # Try without .exe for Linux/Mac
    candidate = os.path.join(calibre_dir, "ebook-meta")
    if os.path.isfile(candidate):
        return candidate
    return None


def extract_metadata(
    filepath: str,
    calibredb_path: str = "",
    pdftotext_path: str = "pdftotext",
) -> BookMetadata:
    """Extract metadata from a file.

    Tries Calibre's ebook-meta first (handles all formats well),
    then falls back to manual extraction for specific formats.
    """
    ext = os.path.splitext(filepath)[1].lower()
    _log(f"  Extracting from {os.path.basename(filepath)} ({ext})")

    # Step 1: Try Anna's Archive filename parsing (very rich metadata)
    aa_meta = parse_annas_archive_filename(filepath)

    # Step 2: Try ebook-meta (best format coverage)
    ebook_meta_path = _find_ebook_meta(calibredb_path)
    em_result = None
    if ebook_meta_path:
        _log(f"    Trying ebook-meta: {ebook_meta_path}")
        em_result = extract_with_ebook_meta(filepath, ebook_meta_path)
        # Only accept if it found something beyond the filename
        if em_result and em_result.title and em_result.title.lower() in ("untitled", "unknown"):
            _log("    ebook-meta returned untitled, discarding")
            em_result = None
        elif em_result and em_result.title and " -- " in em_result.title:
            # ebook-meta just echoed back an AA filename as title, discard
            _log("    ebook-meta echoed filename as title, discarding")
            em_result = None
    else:
        _log("    ebook-meta not found")

    # Step 3: Manual extraction for specific formats
    manual_result = None
    if ext == ".pdf":
        _log("    Trying PDF manual extraction (pdftotext)...")
        manual_result = extract_pdf(filepath, pdftotext_path)
    elif ext in MANUAL_EXTRACTORS:
        _log(f"    Trying manual {ext} extraction...")
        manual_result = MANUAL_EXTRACTORS[ext](filepath)

    # Merge results: start with best source, fill gaps from others
    # Priority: ebook-meta > AA filename > manual extraction > bare filename
    # AA filenames are highly structured and reliable for title/author/ISBN.
    # Manual extraction (pdftotext) is useful for CIP/copyright data that
    # AA filenames don't have (DDC, subjects).
    meta = BookMetadata(filepath=filepath)

    if em_result:
        meta.merge(em_result)
    if aa_meta:
        meta.merge(aa_meta)
    if manual_result:
        meta.merge(manual_result)

    # Last resort: use filename as title
    if not meta.title:
        basename = os.path.splitext(os.path.basename(filepath))[0]
        if basename:
            # Don't use AA-style filenames as titles
            if " -- " in basename:
                meta.title = basename.split(" -- ")[0].replace("_", ": ", 1).strip()
            else:
                meta.title = basename
            meta.sources["title"] = "filename"

    _log(f"    Final: {meta.summary()}")
    return meta
