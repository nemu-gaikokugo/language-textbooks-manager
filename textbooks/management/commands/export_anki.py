from django.conf import settings
from django.core.management.base import BaseCommand

from textbooks.services.anki_export import export_anki_books


class Command(BaseCommand):
    help = "Export Anki vocabulary CSV files per textbook."

    def add_arguments(self, parser):
        parser.add_argument("--book", type=int, help="Export only the specified book ID.")
        parser.add_argument("--header", action="store_true", help="Include CSV header row.")

    def handle(self, *args, **options):
        results = export_anki_books(
            book_id=options["book"],
            include_header=options["header"],
        )

        if not results:
            self.stdout.write("出力対象の教科書が見つかりません。")
            return

        total_rows = 0
        written_files = 0
        for item in results:
            book = item["book"]
            if item["count"] == 0:
                self.stdout.write(f"[スキップ] {book.title} (ID: {book.id}) : 出力対象0件")
            else:
                total_rows += item["count"]
                written_files += 1
                self.stdout.write(f"[出力] {book.title} : {item['count']}件 -> {item['file']}")

        self.stdout.write("-----------------------------------")
        self.stdout.write("Anki用CSVの出力が完了しました")
        self.stdout.write(f"出力ファイル数: {written_files}")
        self.stdout.write(f"合計出力件数: {total_rows}")
        self.stdout.write(f"出力先ディレクトリ: {settings.ANKI_EXPORT_DIR}")
        self.stdout.write("-----------------------------------")
