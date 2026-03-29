"""Entry point for calibre-adder."""

import sys

from .gui import MainWindow


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    app = MainWindow(initial_path=path)
    app.run()


if __name__ == "__main__":
    main()
