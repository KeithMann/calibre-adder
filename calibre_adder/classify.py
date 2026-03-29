"""AI-powered metadata classification via the Anthropic Messages API."""

import json

import requests

from .models import BookMetadata

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-haiku-4-5-20251001"

SYSTEM_PROMPT = """You are a librarian classifying books. Given whatever metadata is available (title, author, filename, subjects), provide:

1. A cleaned title (fix capitalization, remove junk like file extensions or torrent tags)
2. A cleaned author name (proper capitalization, "Last, First" or "First Last" format)
3. Whether the title and author fields appear to be transposed
4. Item type: Fiction, Non-Fiction, Reference, Sheet Music, Comics, Magazine, Academic, or Non-Book
5. Genre (for fiction only): SF, Fantasy, Mystery, Horror, Romance, Western, Historical Fiction, Literary Fiction, Thriller, Adventure, Humor, Drama, War Fiction, Children's, YA, or General Fiction
6. DDC number (Dewey Decimal Classification, 3 digits from 001 to 999 plus an optional decimal and any number of digits after the decimal, like 002 or 813.54 or 005.133)
7. DDC confidence: high, medium, or low
8. Whether the item needs human review, and why

Respond ONLY with a JSON object, no markdown fencing, no preamble."""


def classify_book(meta: BookMetadata, api_key: str, log_fn=None) -> BookMetadata | None:
    """Classify a book using the Anthropic Messages API.

    Takes existing metadata and returns enriched metadata.
    Returns None if the API call fails.
    """
    # Build the user message from available metadata
    parts = []
    if meta.title:
        parts.append(f"Title: {meta.title}")
    if meta.authors:
        parts.append(f"Author: {meta.author_string}")
    if meta.best_isbn:
        parts.append(f"ISBN: {meta.best_isbn}")
    if meta.subjects:
        parts.append(f"Subjects: {', '.join(meta.subjects[:5])}")
    if meta.publisher:
        parts.append(f"Publisher: {meta.publisher}")
    if meta.year:
        parts.append(f"Year: {meta.year}")

    filename = meta.filepath.split("\\")[-1].split("/")[-1] if meta.filepath else ""
    if filename:
        parts.append(f"Filename: {filename}")

    if not parts:
        return None

    user_message = "Classify this book:\n" + "\n".join(parts)

    try:
        resp = requests.post(
            ANTHROPIC_URL,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": MODEL,
                "max_tokens": 1024,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_message}],
            },
            timeout=30,
        )

        if resp.status_code != 200:
            msg = f"    AI API status {resp.status_code}: {resp.text[:200]}"
            if log_fn:
                log_fn(msg)
            print(msg)
            return None

        data = resp.json()
        text = data.get("content", [{}])[0].get("text", "")

        # Parse the JSON response
        text = text.strip().removeprefix("```json").removesuffix("```").strip()
        result = json.loads(text)

        # Build enriched metadata
        enriched = BookMetadata()
        enriched.sources["classify"] = "anthropic_api"

        cleaned_title = result.get("cleaned_title")
        if cleaned_title and cleaned_title.lower() != "unknown":
            enriched.title = cleaned_title
            enriched.sources["title"] = "ai"

        cleaned_author = result.get("cleaned_author")
        if cleaned_author and cleaned_author.lower() not in ("unknown", "anonymous"):
            enriched.authors = [a.strip() for a in cleaned_author.split(";") if a.strip()]
            enriched.sources["authors"] = "ai"

        ddc = result.get("ddc")
        if ddc:
            enriched.ddc = str(ddc)
            enriched.sources["ddc"] = "ai"

        item_type = result.get("item_type")
        if item_type:
            enriched.item_type = item_type

        genre = result.get("genre")
        if genre:
            enriched.genre = genre

        if log_fn:
            fields_found = []
            if enriched.title:
                fields_found.append(f"title={enriched.title}")
            if enriched.authors:
                fields_found.append(f"authors={enriched.author_string}")
            if enriched.ddc:
                fields_found.append(f"DDC={enriched.ddc}")
            if enriched.item_type:
                fields_found.append(f"type={enriched.item_type}")
            if enriched.genre:
                fields_found.append(f"genre={enriched.genre}")
            log_fn(
                f"    AI returned: {', '.join(fields_found) if fields_found else 'nothing useful'}"
            )

        return enriched

    except requests.RequestException as e:
        msg = f"    AI request error: {e}"
        if log_fn:
            log_fn(msg)
        print(msg)
        return None
    except json.JSONDecodeError as e:
        msg = f"    AI JSON parse error: {e}"
        if log_fn:
            log_fn(msg)
        print(msg)
        return None
    except (KeyError, IndexError) as e:
        msg = f"    AI response parse error: {e}"
        if log_fn:
            log_fn(msg)
        print(msg)
        return None
