"""Online metadata lookups via Library of Congress and Open Library APIs."""

import json
import re

import requests

from .models import BookMetadata

TIMEOUT = 10  # seconds


# --- Library of Congress ---


def lookup_loc(isbn: str) -> BookMetadata | None:
    """Query Library of Congress by ISBN. Returns metadata or None."""
    # LOC has a JSON API via their MARCXML service
    loc_marcxml_service_url = f"https://www.loc.gov/search/?q={isbn}&fo=json"

    try:
        resp = requests.get(loc_marcxml_service_url, timeout=TIMEOUT)
        if resp.status_code != 200:
            return None

        data = resp.json()
        results = data.get("results", [])
        if not results:
            return None

        item = results[0]
        meta = BookMetadata()
        meta.sources["lookup"] = "loc"

        title = item.get("title")
        if title:
            meta.title = title.strip().rstrip("/").strip()
            meta.sources["title"] = "loc"

        # Contributors (authors)
        contributors = item.get("contributor", [])
        if contributors:
            meta.authors = [c.strip().rstrip(",") for c in contributors[:3]]
            meta.sources["authors"] = "loc"

        # Subjects
        subjects = item.get("subject", [])
        if subjects:
            meta.subjects = subjects[:10]

        # Date
        dates = item.get("date", [])
        if dates:
            meta.year = str(dates[0])[:4] if dates[0] else None

        # DDC from call_number
        call_numbers = item.get("call_number", [])
        for cn in call_numbers:
            # Look for DDC-style numbers
            m = re.match(r"(\d{3}(?:\.\d+)?)", str(cn))
            if m:
                meta.ddc = m.group(1)
                meta.sources["ddc"] = "loc"
                break

        return meta

    except (requests.RequestException, json.JSONDecodeError, KeyError):
        return None


# --- Open Library API ---


def lookup_openlibrary(isbn: str) -> BookMetadata | None:
    """Query Open Library by ISBN. Returns metadata or None."""
    openlibrary_books_api_url = "https://openlibrary.org/api/books"
    openlibrary_books_api_args = f"?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
    openlibrary_books_api_call = openlibrary_books_api_url + openlibrary_books_api_args

    try:
        resp = requests.get(openlibrary_books_api_call, timeout=TIMEOUT)
        if resp.status_code != 200:
            return None

        data = resp.json()
        key = f"ISBN:{isbn}"
        if key not in data:
            return None

        book = data[key]
        meta = BookMetadata()
        meta.sources["lookup"] = "openlibrary"

        title = book.get("title")
        if title:
            meta.title = title.strip()
            meta.sources["title"] = "openlibrary"

        authors = book.get("authors", [])
        if authors:
            meta.authors = [a.get("name", "").strip() for a in authors if a.get("name")]
            meta.sources["authors"] = "openlibrary"

        publishers = book.get("publishers", [])
        if publishers:
            meta.publisher = publishers[0].get("name", "")

        publish_date = book.get("publish_date", "")
        if publish_date:
            m = re.search(r"\b(\d{4})\b", publish_date)
            if m:
                meta.year = m.group(1)

        subjects = book.get("subjects", [])
        if subjects:
            meta.subjects = [s.get("name", "") for s in subjects[:10] if s.get("name")]

        identifiers = book.get("identifiers", {})
        isbn13_list = identifiers.get("isbn_13", [])
        if isbn13_list:
            meta.isbn13 = isbn13_list[0]
        isbn10_list = identifiers.get("isbn_10", [])
        if isbn10_list:
            meta.isbn = isbn10_list[0]

        pages = book.get("number_of_pages")
        if pages:
            try:
                meta.pages = int(pages)
            except (ValueError, TypeError):
                pass

        return meta

    except (requests.RequestException, json.JSONDecodeError, KeyError):
        return None


# --- Open Library JSONL dump (offline) ---


def lookup_openlib_jsonl(isbn: str, jsonl_path: str) -> BookMetadata | None:
    """Search an Open Library JSONL dump for an ISBN.

    This is a linear scan and will be slow for large files.
    For production use, build an index first.
    """
    isbn_clean = isbn.replace("-", "")
    try:
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if isbn_clean in line:
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    # Check if this record actually matches our ISBN
                    record_isbns = []
                    for ident in record.get("identifiers", {}).get("isbn_13", []):
                        record_isbns.append(ident.replace("-", ""))
                    for ident in record.get("identifiers", {}).get("isbn_10", []):
                        record_isbns.append(ident.replace("-", ""))
                    if isbn_clean not in record_isbns:
                        continue

                    meta = BookMetadata()
                    meta.sources["lookup"] = "openlib_jsonl"

                    title = record.get("title")
                    if title:
                        meta.title = title.strip()
                        meta.sources["title"] = "openlib_jsonl"

                    authors = record.get("authors", [])
                    if authors:
                        meta.authors = [a.get("name", "").strip() for a in authors if a.get("name")]
                        meta.sources["authors"] = "openlib_jsonl"

                    return meta
    except (FileNotFoundError, PermissionError):
        pass

    return None


# --- ISBNdb JSONL dump (offline) ---


def lookup_isbndb_jsonl(isbn: str, jsonl_path: str) -> BookMetadata | None:
    """Search an ISBNdb JSONL dump for an ISBN.

    ISBNdb records typically have: isbn, isbn13, title, authors (list),
    publisher, date_published, pages, subjects, synopsis.

    Note: ISBNdb data has known quality issues (encoding artifacts,
    record conflation). Treat as supplementary, not authoritative.
    """
    isbn_clean = isbn.replace("-", "")
    try:
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if isbn_clean not in line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue

                # Check actual ISBN fields
                record_isbn = str(record.get("isbn", "")).replace("-", "")
                record_isbn13 = str(record.get("isbn13", "")).replace("-", "")
                if isbn_clean not in (record_isbn, record_isbn13):
                    continue

                meta = BookMetadata()
                meta.sources["lookup"] = "isbndb_jsonl"

                title = record.get("title")
                if title:
                    meta.title = title.strip()
                    meta.sources["title"] = "isbndb"

                authors = record.get("authors")
                if authors and isinstance(authors, list):
                    meta.authors = [a.strip() for a in authors if isinstance(a, str) and a.strip()]
                    if meta.authors:
                        meta.sources["authors"] = "isbndb"
                elif authors and isinstance(authors, str):
                    meta.authors = [authors.strip()]
                    meta.sources["authors"] = "isbndb"

                publisher = record.get("publisher")
                if publisher:
                    meta.publisher = str(publisher).strip()

                date_pub = record.get("date_published", "")
                if date_pub:
                    m = re.search(r"\b(\d{4})\b", str(date_pub))
                    if m:
                        meta.year = m.group(1)

                pages = record.get("pages")
                if pages:
                    try:
                        meta.pages = int(pages)
                    except (ValueError, TypeError):
                        pass

                subjects = record.get("subjects")
                if subjects and isinstance(subjects, list):
                    meta.subjects = [s.strip() for s in subjects if isinstance(s, str)][:10]

                if record_isbn13:
                    meta.isbn13 = record_isbn13
                if record_isbn and len(record_isbn) == 10:
                    meta.isbn = record_isbn

                return meta
    except (FileNotFoundError, PermissionError):
        pass

    return None


# --- Goodreads JSONL dump (offline) ---


def lookup_goodreads_jsonl(isbn: str, jsonl_path: str) -> BookMetadata | None:
    """Search a Goodreads seekable JSONL dump for an ISBN.

    Uses the book_basic_book_data endpoint format. Has title, authors,
    publisher, num_pages, isbn/isbn13, but NOT shelf/genre tags.
    """
    isbn_clean = isbn.replace("-", "")
    try:
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if isbn_clean not in line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue

                # Navigate Goodreads record structure
                # May be nested under a data key
                book_data = record
                if "book" in record:
                    book_data = record["book"]

                # Check ISBN fields
                record_isbn = str(book_data.get("isbn", "")).replace("-", "")
                record_isbn13 = str(book_data.get("isbn13", "")).replace("-", "")
                if isbn_clean not in (record_isbn, record_isbn13):
                    continue

                meta = BookMetadata()
                meta.sources["lookup"] = "goodreads_jsonl"

                title = book_data.get("title")
                if title:
                    meta.title = str(title).strip()
                    meta.sources["title"] = "goodreads"

                # Authors may be nested
                authors = book_data.get("authors", [])
                if isinstance(authors, list):
                    author_names = []
                    for a in authors:
                        if isinstance(a, dict):
                            name = a.get("name", "")
                        elif isinstance(a, str):
                            name = a
                        else:
                            continue
                        if name and name.strip():
                            author_names.append(name.strip())
                    if author_names:
                        meta.authors = author_names
                        meta.sources["authors"] = "goodreads"

                publisher = book_data.get("publisher")
                if publisher:
                    meta.publisher = str(publisher).strip()

                pub_year = book_data.get("publication_year")

                if pub_year is None:
                    pub_year = book_data.get("original_publication_year")

                if pub_year is not None:
                    meta.year = str(pub_year)[:4]

                num_pages = book_data.get("num_pages")
                if num_pages:
                    try:
                        meta.pages = int(num_pages)
                    except (ValueError, TypeError):
                        pass

                if record_isbn13:
                    meta.isbn13 = record_isbn13
                if record_isbn and len(record_isbn) == 10:
                    meta.isbn = record_isbn

                return meta
    except (FileNotFoundError, PermissionError):
        pass

    return None


# --- Combined lookup ---


def lookup_isbn(
    isbn: str,
    openlib_jsonl_path: str | None = None,
    isbndb_jsonl_path: str | None = None,
    goodreads_jsonl_path: str | None = None,
    log_fn: callable | None = None,
) -> BookMetadata | None:
    """Try all available lookup sources for an ISBN and merge results.

    Tries every configured source and merges results together, so
    Open Library might provide title/author while LOC provides DDC.

    Sources (in priority order for conflicting fields):
    1. Open Library API (fast, free, richest metadata)
    2. LOC API (authoritative DDC data)
    3. Open Library JSONL dump (offline, if configured)
    4. ISBNdb JSONL dump (offline, if configured; known quality issues)
    5. Goodreads JSONL dump (offline, if configured; no genre data)
    """
    isbn_clean = isbn.replace("-", "")
    merged = BookMetadata()
    found_any = False

    def _log(msg: str) -> None:
        if log_fn:
            log_fn(msg)

    # Open Library API
    _log("    Trying Open Library API...")
    result = lookup_openlibrary(isbn_clean)
    if result:
        _log(f"    Open Library: found ({result.title or 'no title'})")
        merged.merge(result)
        found_any = True
    else:
        _log("    Open Library: no result")

    # Library of Congress
    _log("    Trying Library of Congress API...")
    result = lookup_loc(isbn_clean)
    if result:
        _log(f"    LOC: found (DDC={result.ddc or 'none'})")
        merged.merge(result)
        found_any = True
    else:
        _log("    LOC: no result")

    # ISBNdb JSONL (if configured). 19GB but fast enough on local/NAS storage.
    # Matched 62% of books in the batch pipeline. Goodreads is skipped
    # (54GB, same data as OL API, no genre tags).
    if isbndb_jsonl_path:
        _log("    Trying ISBNdb JSONL...")
        result = lookup_isbndb_jsonl(isbn_clean, isbndb_jsonl_path)
        if result:
            _log(f"    ISBNdb: found ({result.title or 'no title'})")
            merged.merge(result)
            found_any = True
        else:
            _log("    ISBNdb: no result")

    return merged if found_any else None
