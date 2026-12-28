import argparse
import csv
import sqlite3
import html
import re
import regex
from pathlib import Path


# ==========================================
# 設定
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "database" / "reading.db"

OUTPUT_DIR = BASE_DIR / "exports"
OUTPUT_FILE_PREFIX = "anki_vocabulary"

# 日本語訳の language_code
JA_LANGUAGE_CODE = "ja"

FIELDNAMES = [
    "NoteID",
    "Word",
    "Reading",
    "Meaning",
    "Sentence",
    "SentenceJP",
    "Source"
]


# ==========================================
# 補助処理
# ==========================================

def split_lines(text):
    """改行単位で分割する。"""
    if not text:
        return []
    return text.splitlines()


def split_display_forms(display_form):
    """パイプ区切りの表示対象をリストにする。"""
    return [
        part.strip()
        for part in str(display_form).split("|")
        if part.strip()
    ]


NON_SPACED_SCRIPT_PATTERN = regex.compile(
    r"[\p{Script=Myanmar}\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}"
    r"\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Tibetan}]"
)


def build_word_pattern(word):
    """単語の文字種に応じた検索用正規表現を組み立てる。"""
    escaped = regex.escape(word)

    if NON_SPACED_SCRIPT_PATTERN.search(word):
        return r"(?<!\u1039)" + escaped + r"(?![\p{M}])"

    return (
        r"(?<![\p{L}\p{M}\p{N}_])"
        + escaped
        + r"(?![\p{L}\p{M}\p{N}_])"
    )


def build_pattern(words):
    """複数の表示対象から検索用正規表現を作成する。"""
    sorted_words = sorted(set(words), key=len, reverse=True)

    if not sorted_words:
        return None

    alternatives = "|".join(build_word_pattern(word) for word in sorted_words)
    return f"(?:{alternatives})"


def contains_word(sentence, words):
    """複数の表示対象がすべて文章中に含まれるか判定する。"""
    for word in words:
        pattern = build_word_pattern(word)

        if not regex.search(pattern, sentence, flags=regex.IGNORECASE):
            return False

    return bool(words)


def underline_word(sentence, words):
    """文章中の表示対象すべてに下線を付ける。"""
    pattern = build_pattern(words)

    if not pattern:
        return html.escape(sentence)

    parts = []
    last_index = 0

    for match in regex.finditer(pattern, sentence, flags=regex.IGNORECASE):
        parts.append(html.escape(sentence[last_index:match.start()]))
        parts.append(f"<u>{html.escape(match.group(0))}</u>")
        last_index = match.end()

    parts.append(html.escape(sentence[last_index:]))
    return "".join(parts)


def sanitize_filename(name):
    """ファイル名に使えない文字を置換して安全な名前を返す。"""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(name or ""))
    cleaned = cleaned.strip().rstrip(". ")
    return cleaned[:100]


def build_output_file(book_id, book_title):
    """教科書ごとの出力CSVパスを組み立てる。"""
    safe_title = sanitize_filename(book_title)
    if safe_title:
        filename = f"{OUTPUT_FILE_PREFIX}_{book_id}_{safe_title}.csv"
    else:
        filename = f"{OUTPUT_FILE_PREFIX}_{book_id}.csv"
    return OUTPUT_DIR / filename


def collect_book_rows(conn, book_id):
    """指定された教科書のAnki出力行を収集する。"""
    passages = conn.execute("""
        SELECT
            p.id AS passage_id,
            p.body,
            p.passage_number,
            p.title AS passage_title,
            c.chapter_number,
            b.title AS book_title,
            t.translation_text,
            t.title_translation_text
        FROM passages p
        JOIN chapters c
            ON p.chapter_id = c.id
        JOIN books b
            ON c.book_id = b.id
        LEFT JOIN translations t
            ON p.id = t.passage_id
            AND t.language_code = ?
        WHERE b.id = ?
        ORDER BY
            c.sort_order,
            c.chapter_number,
            p.sort_order,
            p.passage_number
    """, (JA_LANGUAGE_CODE, book_id)).fetchall()

    exported_rows = []
    seen_meaning_ids = set()

    for passage in passages:

        original_lines = split_lines(passage["body"])
        translated_lines = split_lines(passage["translation_text"])

        passage_title = passage["passage_title"] or ""
        title_translation = passage["title_translation_text"] or ""

        # この文章に登録されている単語・語義
        vocabulary = conn.execute("""
            SELECT
                v.id AS vocabulary_id,
                v.word,
                v.reading,
                pv.display_form,
                vm.id AS vocabulary_meaning_id,
                vm.meaning,
                an.note_id
            FROM passage_vocabulary pv
            JOIN vocabulary v
                ON pv.vocabulary_id = v.id
            JOIN vocabulary_meanings vm
                ON pv.vocabulary_meaning_id = vm.id
            JOIN anki_notes an
                ON an.vocabulary_meaning_id = vm.id
            WHERE pv.passage_id = ?
            ORDER BY pv.sort_order, pv.id
        """, (passage["passage_id"],)).fetchall()

        for item in vocabulary:

            meaning_id = item["vocabulary_meaning_id"]

            # 同じ語義は、同じ教科書内で文章が複数あってもAnkiカード1枚にする。
            # 同じ見出し語でも語義IDが異なれば別カードになる。
            if meaning_id in seen_meaning_ids:
                continue

            word = item["word"]
            display_form = (item["display_form"] or "").strip()

            if not display_form:
                display_form = word

            display_words = split_display_forms(display_form)
            if not display_words:
                continue

            # 1. 本文から例文を探す
            selected_sentence = None
            selected_japanese = ""

            for line_index, original in enumerate(original_lines):

                if not original.strip():
                    continue

                if not contains_word(original, display_words):
                    continue

                selected_sentence = original

                if line_index < len(translated_lines):
                    selected_japanese = translated_lines[line_index]

                break

            # 2. 本文になければタイトルを探す
            if selected_sentence is None:
                if passage_title and contains_word(
                    passage_title,
                    display_words
                ):
                    selected_sentence = passage_title
                    selected_japanese = title_translation

            # 3. この文章に例文がなければ、別の出現箇所を探す
            if selected_sentence is None:
                continue

            source = (
                f'{passage["book_title"]} / '
                f'第{passage["chapter_number"]}章 / '
                f'文章{passage["passage_number"]}'
            )

            if passage_title:
                source += f' / {passage_title}'

            exported_rows.append({
                "NoteID": item["note_id"],
                "Word": word,
                "Reading": (item["reading"] or "").strip(),
                "Meaning": item["meaning"],
                "Sentence": underline_word(
                    selected_sentence,
                    display_words
                ),
                "SentenceJP": selected_japanese,
                "Source": source
            })

            seen_meaning_ids.add(meaning_id)

    return exported_rows


# ==========================================
# CSV出力
# ==========================================

def export_anki(book_id=None, include_header=False):

    if not DB_PATH.exists():
        print(f"データベースが見つかりません: {DB_PATH}")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        if book_id is not None:
            books = conn.execute(
                "SELECT id, title FROM books WHERE id = ? ORDER BY id",
                (book_id,)
            ).fetchall()
        else:
            books = conn.execute(
                "SELECT id, title FROM books ORDER BY id"
            ).fetchall()

        if not books:
            print("出力対象の教科書が見つかりません。")
            return

        total_rows = 0
        written_files = 0

        for book in books:
            exported_rows = collect_book_rows(conn, book["id"])

            if not exported_rows:
                print(f"[スキップ] {book['title']} (ID: {book['id']}) : 出力対象0件")
                continue

            output_file = build_output_file(book["id"], book["title"])

            with open(
                output_file,
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as f:
                writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
                if include_header:
                    writer.writeheader()
                writer.writerows(exported_rows)

            total_rows += len(exported_rows)
            written_files += 1
            print(f"[出力] {book['title']} : {len(exported_rows)}件 -> {output_file}")

        print("-----------------------------------")
        print("Anki用CSVの出力が完了しました")
        print(f"出力ファイル数: {written_files}")
        print(f"合計出力件数: {total_rows}")
        print(f"出力先ディレクトリ: {OUTPUT_DIR}")
        print("-----------------------------------")

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="Export Anki vocabulary CSV files per book"
    )
    parser.add_argument(
        "--book",
        type=int,
        help="Export only the specified book ID."
    )
    parser.add_argument(
        "--header",
        action="store_true",
        help="Include CSV header row."
    )
    args = parser.parse_args()
    export_anki(book_id=args.book, include_header=args.header)


if __name__ == "__main__":
    main()
