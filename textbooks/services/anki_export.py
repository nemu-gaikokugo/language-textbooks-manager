import csv
import re
from pathlib import Path

from django.conf import settings

from textbooks.models import Book, Passage, PassageVocabulary, Translation
from textbooks.services.text_processing import (
    contains_word,
    split_display_forms,
    split_lines,
    underline_word,
)

JA_LANGUAGE_CODE = "ja"
OUTPUT_FILE_PREFIX = "anki_vocabulary"
FIELDNAMES = [
    "NoteID",
    "Word",
    "Reading",
    "Meaning",
    "Sentence",
    "SentenceJP",
    "Source",
]


def sanitize_filename(name):
    """ファイル名に使えない文字を置換して安全な名前を返す。"""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(name or ""))
    cleaned = cleaned.strip().rstrip(". ")
    return cleaned[:100]


def build_output_file(book_id, book_title, output_dir=None):
    """教科書ごとの出力CSVパスを組み立てる。"""
    target_dir = Path(output_dir) if output_dir else Path(settings.ANKI_EXPORT_DIR)
    safe_title = sanitize_filename(book_title)
    if safe_title:
        filename = f"{OUTPUT_FILE_PREFIX}_{book_id}_{safe_title}.csv"
    else:
        filename = f"{OUTPUT_FILE_PREFIX}_{book_id}.csv"
    return target_dir / filename


def collect_book_rows(book):
    """指定された教科書のAnki出力行を収集する。"""
    passages = (
        Passage.objects.filter(chapter__book=book)
        .select_related("chapter", "chapter__book")
        .order_by("chapter__sort_order", "chapter__chapter_number", "sort_order", "passage_number")
    )

    translations_by_passage = {
        t.passage_id: t
        for t in Translation.objects.filter(
            passage__chapter__book=book,
            language_code=JA_LANGUAGE_CODE,
        )
    }

    exported_rows = []
    seen_meaning_ids = set()

    for passage in passages:
        translation = translations_by_passage.get(passage.id)
        original_lines = split_lines(passage.body)
        translated_lines = split_lines(translation.translation_text if translation else "")

        passage_title = passage.title or ""
        title_translation = (
            translation.title_translation_text or "" if translation else ""
        )

        vocab_links = (
            PassageVocabulary.objects.filter(
                passage=passage,
                vocabulary_meaning__isnull=False,
                vocabulary_meaning__anki_note__isnull=False,
            )
            .select_related("vocabulary", "vocabulary_meaning", "vocabulary_meaning__anki_note")
            .order_by("sort_order", "id")
        )

        for pv in vocab_links:
            meaning_obj = pv.vocabulary_meaning
            meaning_id = meaning_obj.id

            if meaning_id in seen_meaning_ids:
                continue

            word = pv.vocabulary.word
            display_form = (pv.display_form or "").strip() or word
            display_words = split_display_forms(display_form)
            if not display_words:
                continue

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

            if selected_sentence is None:
                if passage_title and contains_word(passage_title, display_words):
                    selected_sentence = passage_title
                    selected_japanese = title_translation

            if selected_sentence is None:
                continue

            source = (
                f"{book.title} / "
                f"第{passage.chapter.chapter_number}章 / "
                f"文章{passage.passage_number}"
            )
            if passage_title:
                source += f" / {passage_title}"

            exported_rows.append(
                {
                    "NoteID": meaning_obj.anki_note.note_id,
                    "Word": word,
                    "Reading": (pv.vocabulary.reading or "").strip(),
                    "Meaning": meaning_obj.meaning,
                    "Sentence": underline_word(selected_sentence, display_words),
                    "SentenceJP": selected_japanese,
                    "Source": source,
                }
            )
            seen_meaning_ids.add(meaning_id)

    return exported_rows


def export_anki_books(book_id=None, include_header=False, output_dir=None):
    """教科書ごとにAnki用CSVを書き出し、結果サマリーを返す。"""
    target_dir = Path(output_dir) if output_dir else Path(settings.ANKI_EXPORT_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)

    books = Book.objects.order_by("id")
    if book_id is not None:
        books = books.filter(id=book_id)

    results = []
    for book in books:
        rows = collect_book_rows(book)
        if not rows:
            results.append({"book": book, "count": 0, "file": None})
            continue

        output_file = build_output_file(book.id, book.title, output_dir=target_dir)
        with open(output_file, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            if include_header:
                writer.writeheader()
            writer.writerows(rows)

        results.append({"book": book, "count": len(rows), "file": output_file})

    return results
