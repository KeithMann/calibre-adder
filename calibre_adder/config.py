"""Configuration management for calibre-adder."""

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional


CONFIG_DIR = Path.home() / ".calibre-adder"
CONFIG_FILE = CONFIG_DIR / "config.json"

SUPPORTED_FORMATS = {
    ".epub", ".pdf", ".mobi", ".azw", ".azw3", ".djvu",
    ".rtf", ".lit", ".pdb", ".prc", ".cbr", ".cbz",
    ".chm", ".doc", ".docx", ".txt", ".fb2",
}


@dataclass
class Config:
    """Application configuration."""

    calibredb_path: str = r"C:\Program Files\Calibre2\calibredb.exe"
    library_path: str = ""
    content_server_url: str = "http://localhost:8080"
    openlib_jsonl_path: str = ""
    isbndb_jsonl_path: str = ""
    goodreads_jsonl_path: str = ""
    anthropic_api_key: str = ""
    automerge_mode: str = "ignore"  # ignore, overwrite, new_record
    fiction_ddc_convention: str = "FIC"  # FIC or FIC/XYZ

    def save(self) -> None:
        """Write config to disk."""
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls) -> "Config":
        """Load config from disk, or return defaults."""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                # Only use keys that exist in the dataclass
                valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                return cls(**valid)
            except (json.JSONDecodeError, TypeError):
                return cls()
        return cls()

    @property
    def has_calibredb(self) -> bool:
        return bool(self.calibredb_path) and os.path.isfile(self.calibredb_path)

    @property
    def has_library(self) -> bool:
        return bool(self.library_path) and os.path.isdir(self.library_path)

    @property
    def has_openlib(self) -> bool:
        return bool(self.openlib_jsonl_path) and os.path.isfile(self.openlib_jsonl_path)

    @property
    def has_isbndb(self) -> bool:
        return bool(self.isbndb_jsonl_path) and os.path.isfile(self.isbndb_jsonl_path)

    @property
    def has_goodreads(self) -> bool:
        return bool(self.goodreads_jsonl_path) and os.path.isfile(self.goodreads_jsonl_path)

    @property
    def has_anthropic(self) -> bool:
        return bool(self.anthropic_api_key)

    def validate(self) -> list[str]:
        """Return list of validation errors. Empty list means OK."""
        errors = []
        if not self.has_calibredb:
            errors.append(f"calibredb not found at: {self.calibredb_path}")
        if not self.has_library:
            errors.append(f"Calibre library not found at: {self.library_path}")
        return errors
