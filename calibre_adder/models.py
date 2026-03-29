"""Book metadata data model."""

from dataclasses import dataclass, field


@dataclass
class BookMetadata:
    """Metadata for a single book, accumulated from multiple sources."""

    filepath: str = ""

    # Core metadata
    title: str | None = None
    authors: list[str] = field(default_factory=list)
    isbn: str | None = None
    isbn13: str | None = None

    # Classification
    ddc: str | None = None
    item_type: str | None = None  # Fiction, Non-Fiction, etc.
    genre: str | None = None
    subjects: list[str] = field(default_factory=list)

    # Additional metadata
    publisher: str | None = None
    year: str | None = None
    language: str | None = None
    description: str | None = None
    series: str | None = None
    series_index: float | None = None
    pages: int | None = None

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
    def best_isbn(self) -> str | None:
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
