import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.core.management import call_command


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Export Anki vocabulary CSV files per book")
    parser.add_argument("--book", type=int, help="Export only the specified book ID.")
    parser.add_argument("--header", action="store_true", help="Include CSV header row.")
    args = parser.parse_args()

    call_command("export_anki", book=args.book, header=args.header)


if __name__ == "__main__":
    main()
