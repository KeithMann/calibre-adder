"""Book metadata data model."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BookMetadata:
    """Metadata for a single book, accumulated from multiple sources."""

    filepath: str = ""

    # Core metadata
    title: Optional[str] = None
    authors: list[str] = field(default_factory=list)
    isbn: Optional[str] = None
    isbn13: Optional[str] = None

    # Classification
    ddc: Optional[str] = None
    item_type: Optional[str] = None  # Fiction, Non-Fiction, etc.
    genre: Optional[str] = None
    subjects: list[str] = field(default_factory=list)

    # Additional metadata
    publisher: Optional[str] = None
    year: Optional[str] = None
    language: Optional[str] = None
    description: Optional[str] = None
    series: Optional[str] = None
    series_index: Optional[float] = None
    pages: Optional[int] = None

    # Tracking
    sources: dict[str, str] = field(default_factory=dict)
    # e.g. {"title": "epub_opf", "authors": "pdf_cip", "ddc": "loc_api"}

    @property
    def author_string(self) -> str:
        """Authors joined for display, in First Last order."""
        return "; ".join(self._normalize_name(a) for a in self.authors) if self.authors else ""

    @staticmethod
    def _normalize_name(name: str) -> str:
        """Convert 'Last, First' to 'First Last' for display.

        Leaves names without commas unchanged.
        Handles suffixes like Jr., III, etc.
        """
        name = name.strip()
        if "," not in name:
            return name
        parts = [p.strip() for p in name.split(",")]
        if len(parts) == 2:
            # "Haugeland, John" -> "John Haugeland"
            # But watch out for "Armitage, A. M. (Allan M.)" -> keep as is if
            # the second part looks like initials with qualifiers
            last, first = parts
            if first and last:
                return f"{first} {last}"
        elif len(parts) == 3:
            # "King, Stephen, Jr." -> "Stephen King Jr."
            last, first, suffix = parts
            if first and last:
                return f"{first} {last} {suffix}".strip()
        return name  # Don't know how to parse, leave as is

    @property
    def best_isbn(self) -> Optional[str]:
        """Prefer ISBN-13 over ISBN-10."""
        return self.isbn13 or self.isbn

    def merge(self, other: "BookMetadata") -> None:
        """Merge metadata from another BookMetadata, filling gaps only.

        Does not overwrite existing values. Tracks the source of each field.
        """
        for fld in [
            "title", "isbn", "isbn13", "ddc", "item_type", "genre",
            "publisher", "year", "language", "description",
            "series", "series_index", "pages",
        ]:
            if getattr(self, fld) is None and getattr(other, fld) is not None:
                setattr(self, fld, getattr(other, fld))
                if fld in other.sources:
                    self.sources[fld] = other.sources[fld]

        # Merge list fields (authors, subjects) only if ours are empty
        if not self.authors and other.authors:
            self.authors = other.authors[:]
            if "authors" in other.sources:
                self.sources["authors"] = other.sources["authors"]

        if not self.subjects and other.subjects:
            self.subjects = other.subjects[:]

    def force_merge(self, other: "BookMetadata") -> None:
        """Merge metadata from another BookMetadata, overwriting all fields.

        Unlike merge(), this replaces existing values with non-None values
        from other. Use for AI classification results where the AI's
        cleaned/corrected data is preferred over raw extraction.
        """
        for fld in [
            "title", "isbn", "isbn13", "ddc", "item_type", "genre",
            "publisher", "year", "language", "description",
            "series", "series_index", "pages",
        ]:
            val = getattr(other, fld)
            if val is not None:
                setattr(self, fld, val)
                if fld in other.sources:
                    self.sources[fld] = other.sources[fld]

        if other.authors:
            self.authors = other.authors[:]
            if "authors" in other.sources:
                self.sources["authors"] = other.sources["authors"]

        if other.subjects:
            self.subjects = other.subjects[:]

    def summary(self) -> str:
        """One-line summary for display."""
        parts = []
        if self.title:
            parts.append(self.title)
        if self.authors:
            parts.append(f"by {self.author_string}")
        if self.best_isbn:
            parts.append(f"[{self.best_isbn}]")
        return " ".join(parts) if parts else "(no metadata)"
