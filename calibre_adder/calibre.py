"""Wrapper around calibredb command-line tool.

Tries connecting through Calibre's content server first (works even when
the Calibre GUI is open), falls back to direct library access if the
content server isn't available.
"""

import subprocess
import re
from typing import Optional

from .models import BookMetadata
from .config import Config


class CalibreError(Exception):
    """Error from calibredb."""
    pass


def _build_add_cmd(
    filepath: str,
    meta: BookMetadata,
    config: Config,
    library_spec: str,
) -> list[str]:
    """Build the calibredb add command with metadata flags."""
    cmd = [
        config.calibredb_path,
        "add",
        "--with-library", library_spec,
    ]

    if config.automerge_mode in ("ignore", "overwrite", "new_record"):
        cmd.extend(["--automerge", config.automerge_mode])

    if meta.title:
        cmd.extend(["--title", meta.title])

    if meta.authors:
        cmd.extend(["--authors", " & ".join(meta.authors)])

    if meta.best_isbn:
        cmd.extend(["--identifier", f"isbn:{meta.best_isbn}"])

    if meta.series:
        cmd.extend(["--series", meta.series])
        if meta.series_index is not None:
            cmd.extend(["--series-index", str(meta.series_index)])

    if meta.language:
        cmd.extend(["--languages", meta.language])

    cmd.append(filepath)
    return cmd


def _run_calibredb(cmd: list[str], timeout: int = 120) -> tuple[bool, str]:
    """Run a calibredb command and return (success, message)."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
        )

        output = result.stdout + result.stderr
        success = result.returncode == 0

        # Check for library lock (only happens with direct access)
        if "locked" in output.lower() or "being used" in output.lower():
            return False, "LOCKED"

        if success:
            m = re.search(r"Added book ids: (\d+)", output)
            if m:
                return True, f"Added as book {m.group(1)}"
            if "merged" in output.lower():
                return True, "Merged with existing book"
            return True, output.strip() or "Added successfully"
        else:
            return False, output.strip() or "calibredb returned an error"

    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    except FileNotFoundError:
        return False, "NOTFOUND"
    except Exception as e:
        return False, str(e)


def add_book(
    filepath: str,
    meta: BookMetadata,
    config: Config,
    log_fn=None,
) -> tuple[bool, str]:
    """Add a book to Calibre using calibredb add.

    Tries the content server first (works alongside the Calibre GUI),
    falls back to direct library access if the server isn't running.

    Returns (success, message).
    """
    def _log(msg):
        if log_fn:
            log_fn(msg)

    # Try content server first
    if config.content_server_url:
        server_spec = config.content_server_url
        _log(f"  Trying content server: {server_spec}")

        cmd = _build_add_cmd(filepath, meta, config, server_spec)
        success, message = _run_calibredb(cmd, timeout=30)

        if success:
            _log(f"  {message} (via content server)")
            return True, f"{message} (via content server)"

        if message == "TIMEOUT":
            _log("  Content server timed out, trying direct access...")
        elif message == "NOTFOUND":
            return False, f"calibredb not found at: {config.calibredb_path}"
        else:
            _log(f"  Content server failed: {message}")
            _log("  Trying direct library access...")

    # Fall back to direct library access
    if config.library_path:
        _log(f"  Trying direct library access: {config.library_path}")
        cmd = _build_add_cmd(filepath, meta, config, config.library_path)
        success, message = _run_calibredb(cmd, timeout=120)

        if message == "LOCKED":
            return False, "Calibre library is locked. Close the Calibre GUI, or configure the content server URL in Settings."
        if message == "TIMEOUT":
            return False, "calibredb timed out (120s). Is the Calibre GUI open? Configure the content server URL in Settings to avoid this."
        if message == "NOTFOUND":
            return False, f"calibredb not found at: {config.calibredb_path}"

        if success:
            _log(f"  {message} (direct access)")
        return success, message

    return False, "No library path or content server configured. Check Settings."


def search_duplicates(
    title: str,
    config: Config,
) -> list[dict]:
    """Search Calibre for books with a similar title."""
    if not title:
        return []

    library_spec = config.content_server_url or config.library_path
    if not library_spec:
        return []

    cmd = [
        config.calibredb_path,
        "search",
        "--with-library", library_spec,
        f'title:"{title}"',
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            errors="replace",
        )

        if result.returncode != 0:
            return []

        ids_text = result.stdout.strip()
        if not ids_text:
            return []

        book_ids = [i.strip() for i in ids_text.split(",") if i.strip().isdigit()]
        return [{"id": bid} for bid in book_ids[:10]]

    except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
        return []


def set_metadata_field(
    book_id: str,
    field: str,
    value: str,
    config: Config,
) -> bool:
    """Set a single metadata field on an existing book."""
    library_spec = config.content_server_url or config.library_path
    if not library_spec:
        return False

    cmd = [
        config.calibredb_path,
        "set_metadata",
        "--with-library", library_spec,
        "--field", f"{field}:{value}",
        book_id,
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            errors="replace",
        )
        return result.returncode == 0
    except Exception:
        return False
