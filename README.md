# calibre-adder

A GUI utility for adding books to Calibre with automatic metadata enrichment.

## Features

- **Right-click integration**: Add books to Calibre directly from Windows Explorer
- **Automatic metadata extraction**: Reads author, title, and ISBN from EPUB, PDF, and RTF files
- **Online lookups**: Queries Library of Congress and Open Library for additional metadata
- **AI classification** (optional): Uses the Anthropic API to classify and enrich metadata
- **Duplicate detection**: Configurable automerge behavior when duplicates are found
- **Batch mode**: Point at a directory to add all ebooks at once

## Requirements

- Python 3.10+
- Calibre (with `calibredb.exe` accessible)
- `requests` library (`pip install requests`)

## Setup

1. Clone or download this repository
2. Install dependencies: `pip install requests`
3. Run: `python -m calibre_adder`
4. Configure your Calibre library path and calibredb location in Settings

### Optional: Explorer context menu

Run `install_context_menu.bat` as Administrator to add "Add to Calibre" to the right-click menu for supported file types.

To remove: run `uninstall_context_menu.bat` as Administrator.

### Optional: AI enrichment

To enable AI-powered metadata classification, enter your Anthropic API key in Settings. This uses the Claude API (Messages endpoint) and costs approximately $0.001 per book.

### Optional: Offline metadata dumps

For faster offline lookups (or if you have poor connectivity), calibre-adder can use local JSONL metadata dumps. Configure any or all of these in Settings:

- **OpenLibrary JSONL**: Free bulk data from [openlibrary.org/developers/dumps](https://openlibrary.org/developers/dumps). Richest open metadata.
- **ISBNdb JSONL**: Commercial dump from ISBNdb. Has known data quality issues (encoding artifacts, record conflation). Useful as a fallback.
- **Goodreads JSONL**: Anna's Archive Goodreads dump (`.jsonl.seekable` format). Has title, author, publisher, and page count, but no genre/shelf data.

The API lookups (Open Library, Library of Congress) are always tried first. Local dumps are only queried if the APIs return nothing.

## Usage

### Single file
```
python -m calibre_adder path/to/book.pdf
```

### Directory (batch mode)
```
python -m calibre_adder path/to/ebooks/
```

### GUI only
```
python -m calibre_adder
```

## License

MIT
