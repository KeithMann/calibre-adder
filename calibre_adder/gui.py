"""Tkinter GUI for calibre-adder."""

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .calibre import add_book
from .classify import classify_book
from .config import SUPPORTED_FORMATS, Config
from .extract import extract_metadata, set_log_function
from .lookup import lookup_isbn
from .models import BookMetadata


class SettingsDialog(tk.Toplevel):
    """Configuration dialog."""

    def __init__(self, parent: tk.Tk, config: Config):
        super().__init__(parent)
        self.title("Settings")
        self.config = config
        self.result = None
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=15)
        frame.grid(sticky="nsew")

        row = 0

        # calibredb path
        calibredb_tklabel = ttk.Label(frame, text="calibredb.exe path:")
        calibredb_tklabel.grid(row=row, column=0, sticky="w", pady=3)
        row += 1
        self.calibredb_var = tk.StringVar(value=config.calibredb_path)
        entry_frame = ttk.Frame(frame)
        entry_frame.grid(row=row, column=0, sticky="ew", pady=2)
        calibredb_tkentry = ttk.Entry(entry_frame, textvariable=self.calibredb_var, width=55)
        calibredb_tkentry.pack(side="left", fill="x", expand=True)
        calibredb_tkbutton = ttk.Button(entry_frame, text="Browse", command=self._browse_calibredb)
        calibredb_tkbutton.pack(side="right", padx=(5, 0))
        row += 1

        # Library path
        library_tklabel = ttk.Label(frame, text="Calibre library path:")
        library_tklabel.grid(row=row, column=0, sticky="w", pady=3)
        row += 1
        self.library_var = tk.StringVar(value=config.library_path)
        entry_frame = ttk.Frame(frame)
        entry_frame.grid(row=row, column=0, sticky="ew", pady=2)
        library_tkentry = ttk.Entry(entry_frame, textvariable=self.library_var, width=55)
        library_tkentry.pack(side="left", fill="x", expand=True)
        library_tkbutton = ttk.Button(entry_frame, text="Browse", command=self._browse_library)
        library_tkbutton.pack(side="right", padx=(5, 0))
        row += 1

        # Content server URL
        server_tklabel = ttk.Label(frame, text="Content server URL (recommended):")
        server_tklabel.grid(row=row, column=0, sticky="w", pady=3)
        row += 1
        self.server_var = tk.StringVar(value=config.content_server_url)
        server_tkentry = ttk.Entry(frame, textvariable=self.server_var, width=55)
        server_tkentry.grid(row=row, column=0, sticky="ew", pady=2)
        row += 1

        # ISBNdb JSONL
        isbndb_tklabel = ttk.Label(frame, text="ISBNdb JSONL path (optional):")
        isbndb_tklabel.grid(row=row, column=0, sticky="w", pady=3)
        row += 1
        self.isbndb_var = tk.StringVar(value=config.isbndb_jsonl_path)
        entry_frame = ttk.Frame(frame)
        entry_frame.grid(row=row, column=0, sticky="ew", pady=2)
        isbndb_tkentry = ttk.Entry(entry_frame, textvariable=self.isbndb_var, width=55)
        isbndb_tkentry.pack(side="left", fill="x", expand=True)
        isbndb_tkbutton = ttk.Button(entry_frame, text="Browse", command=self._browse_isbndb)
        isbndb_tkbutton.pack(side="right", padx=(5, 0))
        row += 1

        # Anthropic API key
        apikey_tklabel = ttk.Label(frame, text="Anthropic API key (optional):")
        apikey_tklabel.grid(row=row, column=0, sticky="w", pady=3)
        row += 1
        self.apikey_var = tk.StringVar(value=config.anthropic_api_key)
        apikey_tkentry = ttk.Entry(frame, textvariable=self.apikey_var, width=55, show="*")
        apikey_tkentry.grid(row=row, column=0, sticky="ew", pady=2)
        row += 1

        # Automerge mode
        automerge_tklabel = ttk.Label(frame, text="Duplicate handling:")
        automerge_tklabel.grid(row=row, column=0, sticky="w", pady=3)
        row += 1
        self.automerge_var = tk.StringVar(value=config.automerge_mode)
        merge_frame = ttk.Frame(frame)
        merge_frame.grid(row=row, column=0, sticky="w", pady=2)
        merge_options = [
            ("ignore", "Skip duplicates"),
            ("overwrite", "Overwrite"),
            ("new_record", "Add as new"),
        ]
        for val, label in merge_options:
            radio = ttk.Radiobutton(merge_frame, text=label, variable=self.automerge_var, value=val)
            radio.pack(side="left", padx=(0, 15))
        row += 1

        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row, column=0, sticky="e", pady=(15, 0))
        save_tkbutton = ttk.Button(btn_frame, text="Save", command=self._save)
        save_tkbutton.pack(side="right", padx=(5, 0))
        cancel_tkbutton = ttk.Button(btn_frame, text="Cancel", command=self.destroy)
        cancel_tkbutton.pack(side="right")

    def _browse_calibredb(self):
        path = filedialog.askopenfilename(
            title="Select calibredb.exe",
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
        )
        if path:
            self.calibredb_var.set(path)

    def _browse_library(self):
        path = filedialog.askdirectory(title="Select Calibre Library Folder")
        if path:
            self.library_var.set(path)

    def _browse_isbndb(self):
        path = filedialog.askopenfilename(
            title="Select ISBNdb JSONL file",
            filetypes=[("JSONL", "*.jsonl"), ("All files", "*.*")],
        )
        if path:
            self.isbndb_var.set(path)

    def _save(self):
        self.config.calibredb_path = self.calibredb_var.get()
        self.config.library_path = self.library_var.get()
        self.config.content_server_url = self.server_var.get()
        self.config.isbndb_jsonl_path = self.isbndb_var.get()
        self.config.anthropic_api_key = self.apikey_var.get()
        self.config.automerge_mode = self.automerge_var.get()
        self.config.save()
        self.result = self.config
        self.destroy()


class MainWindow:
    """Main application window."""

    def __init__(self, initial_path: str | None = None):
        self.config = Config.load()
        self.current_meta: BookMetadata | None = None

        self.root = tk.Tk()
        self.root.title("calibre-adder")
        self.root.geometry("700x600")
        self.root.minsize(600, 500)

        self._build_menu()
        self._build_ui()

        if initial_path:
            self.filepath_var.set(initial_path)
            if os.path.isdir(initial_path):
                self._start_batch(initial_path)
            elif os.path.isfile(initial_path):
                self._process_file(initial_path)

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Settings...", command=self._open_settings)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        # --- File selection ---
        file_frame = ttk.LabelFrame(main, text="File / Directory", padding=5)
        file_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        main.columnconfigure(0, weight=1)

        self.filepath_var = tk.StringVar()
        filepath_tkentry = ttk.Entry(file_frame, textvariable=self.filepath_var, width=60)
        filepath_tkentry.pack(side="left", fill="x", expand=True)
        file_tkbutton = ttk.Button(file_frame, text="File...", command=self._browse_file)
        file_tkbutton.pack(side="left", padx=(5, 0))
        dir_tkbutton = ttk.Button(file_frame, text="Dir...", command=self._browse_dir)
        dir_tkbutton.pack(side="left", padx=(5, 0))

        # --- Metadata fields ---
        meta_frame = ttk.LabelFrame(main, text="Metadata", padding=5)
        meta_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        main.rowconfigure(1, weight=0)

        self.field_vars = {}
        fields = [
            ("Title", "title"),
            ("Author(s)", "authors"),
            ("ISBN", "isbn"),
            ("DDC", "ddc"),
            ("Genre", "genre"),
            ("Publisher", "publisher"),
            ("Year", "year"),
            ("Language", "language"),
        ]
        for i, (label, key) in enumerate(fields):
            field_tklabel = ttk.Label(meta_frame, text=f"{label}:")
            field_tklabel.grid(row=i, column=0, sticky="w", padx=(0, 10), pady=2)
            var = tk.StringVar()
            entry = ttk.Entry(meta_frame, textvariable=var, width=60)
            entry.grid(row=i, column=1, sticky="ew", pady=2)
            self.field_vars[key] = var
        meta_frame.columnconfigure(1, weight=1)

        # Source labels (read-only)
        self.source_label = ttk.Label(meta_frame, text="", foreground="gray")
        self.source_label.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(5, 0))

        # --- Action buttons ---
        btn_frame = ttk.Frame(main)
        btn_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))

        self.classify_btn = ttk.Button(
            btn_frame, text="Classify with AI", command=self._on_classify
        )
        self.classify_btn.pack(side="left", padx=(0, 5))

        self.add_btn = ttk.Button(btn_frame, text="Add to Calibre", command=self._on_add)
        self.add_btn.pack(side="right")

        # --- Log area ---
        log_frame = ttk.LabelFrame(main, text="Log", padding=5)
        log_frame.grid(row=3, column=0, sticky="nsew")
        main.rowconfigure(3, weight=1)

        self.log_text = tk.Text(log_frame, height=10, wrap="word", state="disabled")
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # --- Status bar ---
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(main, textvariable=self.status_var, relief="sunken", anchor="w").grid(
            row=4, column=0, sticky="ew", pady=(5, 0)
        )

        self._update_button_states()

    def _update_button_states(self):
        has_meta = bool(self.field_vars.get("title", tk.StringVar()).get())
        has_api_key = self.config.has_anthropic

        self.classify_btn.config(state="normal" if (has_meta and has_api_key) else "disabled")

        errors = self.config.validate()
        self.add_btn.config(state="normal" if (has_meta and not errors) else "disabled")

    def _log(self, msg: str):
        self.log_text.config(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _set_status(self, msg: str):
        self.status_var.set(msg)
        self.root.update_idletasks()

    def _populate_fields(self, meta: BookMetadata):
        """Fill the form fields from a BookMetadata object."""
        self.current_meta = meta
        self.field_vars["title"].set(meta.title or "")
        self.field_vars["authors"].set(meta.author_string)
        self.field_vars["isbn"].set(meta.best_isbn or "")
        self.field_vars["ddc"].set(meta.ddc or "")
        self.field_vars["genre"].set(meta.genre or "")
        self.field_vars["publisher"].set(meta.publisher or "")
        self.field_vars["year"].set(meta.year or "")
        self.field_vars["language"].set(meta.language or "")

        sources = ", ".join(f"{k}: {v}" for k, v in meta.sources.items())
        self.source_label.config(text=f"Sources: {sources}" if sources else "")

        self._update_button_states()

    def _read_fields_to_meta(self) -> BookMetadata:
        """Read the form fields back into a BookMetadata."""
        meta = self.current_meta or BookMetadata()
        meta.title = self.field_vars["title"].get() or None
        authors_str = self.field_vars["authors"].get()
        if authors_str:
            meta.authors = [
                a.strip() for a in authors_str.replace("&", ";").split(";") if a.strip()
            ]
        else:
            meta.authors = []
        isbn_val = self.field_vars["isbn"].get()
        if isbn_val:
            if len(isbn_val.replace("-", "")) == 13:
                meta.isbn13 = isbn_val
            else:
                meta.isbn = isbn_val
        meta.ddc = self.field_vars["ddc"].get() or None
        meta.genre = self.field_vars["genre"].get() or None
        meta.publisher = self.field_vars["publisher"].get() or None
        meta.year = self.field_vars["year"].get() or None
        meta.language = self.field_vars["language"].get() or None
        return meta

    # --- Actions ---

    def _browse_file(self):
        exts = " ".join(f"*{e}" for e in sorted(SUPPORTED_FORMATS))
        path = filedialog.askopenfilename(
            title="Select an ebook",
            filetypes=[("Ebooks", exts), ("All files", "*.*")],
        )
        if path:
            self.filepath_var.set(path)
            self._process_file(path)

    def _browse_dir(self):
        path = filedialog.askdirectory(title="Select a directory of ebooks")
        if path:
            self.filepath_var.set(path)
            self._start_batch(path)

    def _on_process(self):
        path = self.filepath_var.get()
        if not path:
            return
        if os.path.isdir(path):
            self._start_batch(path)
        elif os.path.isfile(path):
            self._process_file(path)

    def _process_file(self, filepath: str):
        self._set_status(f"Processing {os.path.basename(filepath)}...")
        self._log(f"Processing: {filepath}")

        # Wire up extraction logging
        set_log_function(self._log)

        meta = extract_metadata(
            filepath,
            calibredb_path=self.config.calibredb_path,
        )
        self._populate_fields(meta)
        self._log(f"  Extracted: {meta.summary()}")

        # Auto-lookup if we got an ISBN
        if meta.best_isbn:
            self._set_status(f"Looking up ISBN {meta.best_isbn}...")
            self._log(f"  Looking up ISBN: {meta.best_isbn}")

            def do_lookup():
                result = lookup_isbn(
                    meta.best_isbn,
                    openlib_jsonl_path=self.config.openlib_jsonl_path
                    if self.config.has_openlib
                    else None,
                    isbndb_jsonl_path=self.config.isbndb_jsonl_path
                    if self.config.has_isbndb
                    else None,
                    goodreads_jsonl_path=self.config.goodreads_jsonl_path
                    if self.config.has_goodreads
                    else None,
                    log_fn=self._log,
                )
                self.root.after(0, lambda: self._handle_lookup_result(result))

            threading.Thread(target=do_lookup, daemon=True).start()
        else:
            self._set_status("Ready")

    def _on_lookup(self):
        isbn = self.field_vars["isbn"].get()
        if not isbn:
            self._log("No ISBN to look up")
            return

        self._set_status(f"Looking up ISBN {isbn}...")
        self._log(f"  Looking up ISBN: {isbn}")

        def do_lookup():
            result = lookup_isbn(
                isbn,
                openlib_jsonl_path=self.config.openlib_jsonl_path
                if self.config.has_openlib
                else None,
                isbndb_jsonl_path=self.config.isbndb_jsonl_path if self.config.has_isbndb else None,
                goodreads_jsonl_path=self.config.goodreads_jsonl_path
                if self.config.has_goodreads
                else None,
                log_fn=self._log,
            )

            self.root.after(0, lambda: self._handle_lookup_result(result))

        threading.Thread(target=do_lookup, daemon=True).start()

    def _handle_lookup_result(self, result: BookMetadata | None):
        if result:
            self._log(f"  Lookup found: {result.summary()}")
            meta = self._read_fields_to_meta()
            meta.merge(result)
            self._populate_fields(meta)
        else:
            self._log("  Lookup: no results")
        self._set_status("Ready")

    def _on_classify(self):
        if not self.config.has_anthropic:
            self._log("No Anthropic API key configured. Open Settings to add one.")
            return

        meta = self._read_fields_to_meta()
        self._set_status("Classifying with AI...")
        self._log("  Sending to AI for classification...")

        def do_classify():
            result = classify_book(meta, self.config.anthropic_api_key, log_fn=self._log)
            self.root.after(0, lambda: self._handle_classify_result(result))

        threading.Thread(target=do_classify, daemon=True).start()

    def _handle_classify_result(self, result: BookMetadata | None):
        if result:
            # Log what the AI found, highlighting new fields
            meta = self._read_fields_to_meta()
            new_fields = []
            if result.title and not meta.title:
                new_fields.append(f"title: {result.title}")
            if result.authors and not meta.authors:
                new_fields.append(f"authors: {result.author_string}")
            if result.ddc and not meta.ddc:
                new_fields.append(f"DDC: {result.ddc}")
            if result.genre and not meta.genre:
                new_fields.append(f"genre: {result.genre}")
            if result.item_type:
                new_fields.append(f"type: {result.item_type}")

            # AI can also improve existing fields (better title, corrected author)
            improved = []
            if result.title and meta.title and result.title != meta.title:
                improved.append(f"title: {meta.title} -> {result.title}")
            if result.authors and meta.authors and result.author_string != meta.author_string:
                improved.append(f"authors: {meta.author_string} -> {result.author_string}")

            if new_fields:
                self._log(f"  AI added: {', '.join(new_fields)}")
            if improved:
                self._log(f"  AI improved: {', '.join(improved)}")
            if not new_fields and not improved:
                self._log("  AI confirmed existing metadata (nothing new)")

            # Use force_merge to allow AI to overwrite with better data
            meta.force_merge(result)
            self._populate_fields(meta)
        else:
            self._log("  AI classification failed")
        self._set_status("Ready")

    def _on_add(self):
        errors = self.config.validate()
        if errors:
            messagebox.showerror("Configuration Error", "\n".join(errors))
            return

        filepath = self.filepath_var.get()
        if not filepath or not os.path.isfile(filepath):
            messagebox.showerror("Error", "No valid file selected")
            return

        meta = self._read_fields_to_meta()
        self._set_status("Adding to Calibre...")
        self._log(f"  Adding to Calibre: {meta.summary()}")

        success, message = add_book(filepath, meta, self.config, log_fn=self._log)

        if success:
            self._log(f"  Success: {message}")
            self._set_status("Added successfully")
        else:
            self._log(f"  Failed: {message}")
            self._set_status("Add failed")
            messagebox.showerror("Error", message)

    # --- Batch mode ---

    def _start_batch(self, directory: str):
        """Process all ebooks in a directory."""
        files = []
        for root, dirs, filenames in os.walk(directory):
            for fn in filenames:
                ext = os.path.splitext(fn)[1].lower()
                if ext in SUPPORTED_FORMATS:
                    files.append(os.path.join(root, fn))

        if not files:
            self._log(f"No supported ebook files found in {directory}")
            return

        errors = self.config.validate()
        if errors:
            messagebox.showerror("Configuration Error", "\n".join(errors))
            return

        self._log(f"\n=== Batch mode: {len(files)} files in {directory} ===")

        def do_batch():
            set_log_function(self._log)
            added = 0
            failed = 0
            skipped = 0

            for i, filepath in enumerate(files):
                basename = os.path.basename(filepath)
                self.root.after(
                    0,
                    lambda b=basename, n=i + 1, t=len(files): self._set_status(
                        f"Batch: {n}/{t} - {b}"
                    ),
                )

                # Extract
                meta = extract_metadata(
                    filepath,
                    calibredb_path=self.config.calibredb_path,
                )

                if self.config.has_openlib:
                    openlib_jsonl_path = self.config.openlib_jsonl_path
                else:
                    openlib_jsonl_path = None

                if self.config.has_isbndb:
                    isbndb_jsonl_path = self.config.isbndb_jsonl_path
                else:
                    isbndb_jsonl_path = None

                if self.config.has_goodreads:
                    goodreads_jsonl_path = self.config.goodreads_jsonl_path
                else:
                    goodreads_jsonl_path = None

                # Lookup if ISBN found
                if meta.best_isbn:
                    lookup_result = lookup_isbn(
                        meta.best_isbn,
                        openlib_jsonl_path=openlib_jsonl_path,
                        isbndb_jsonl_path=isbndb_jsonl_path,
                        goodreads_jsonl_path=goodreads_jsonl_path,
                        log_fn=self._log,
                    )
                    if lookup_result:
                        meta.merge(lookup_result)

                # AI classify if configured and metadata is thin
                if self.config.has_anthropic and not meta.ddc:
                    ai_result = classify_book(meta, self.config.anthropic_api_key, log_fn=self._log)
                    if ai_result:
                        meta.merge(ai_result)

                # Add to Calibre
                if meta.title:
                    success, message = add_book(filepath, meta, self.config, log_fn=self._log)
                    if success:
                        added += 1
                        self.root.after(
                            0, lambda m=f"  + {basename}: {meta.summary()}": self._log(m)
                        )
                    else:
                        failed += 1
                        self.root.after(0, lambda m=f"  ! {basename}: {message}": self._log(m))
                else:
                    skipped += 1
                    self.root.after(
                        0, lambda m=f"  - {basename}: no metadata, skipped": self._log(m)
                    )

            summary = f"\n=== Batch complete: {added} added, {failed} failed, {skipped} skipped ==="
            self.root.after(0, lambda: (self._log(summary), self._set_status("Batch complete")))

        threading.Thread(target=do_batch, daemon=True).start()

    # --- Settings ---

    def _open_settings(self):
        dialog = SettingsDialog(self.root, self.config)
        self.root.wait_window(dialog)
        if dialog.result:
            self.config = dialog.result
            self._update_button_states()

    # --- Run ---

    def run(self):
        self.root.mainloop()
