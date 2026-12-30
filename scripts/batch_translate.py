import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.db.models import Q

from textbooks.models import Passage, Translation
from textbooks.services.translator import translate_to_japanese


def get_pending_passages(book_id=None, limit=None):
    """タイトルまたは本文が未翻訳の文章を取得する"""
    passages = (
        Passage.objects.select_related("chapter", "chapter__book")
        .order_by(
            "chapter__book__id",
            "chapter__sort_order",
            "chapter__chapter_number",
            "sort_order",
            "passage_number",
        )
    )
    if book_id is not None:
        passages = passages.filter(chapter__book_id=book_id)

    pending = []
    for passage in passages:
        trans = Translation.objects.filter(passage=passage, language_code="ja").first()
        has_title = bool((passage.title or "").strip())
        title_trans = (trans.title_translation_text or "").strip() if trans else ""
        body_trans = (trans.translation_text or "").strip() if trans else ""

        if (has_title and not title_trans) or not body_trans:
            pending.append((passage, trans))
            if limit is not None and len(pending) >= limit:
                break

    return pending


def save_translation(passage, title_translation_text=None, translation_text=None):
    """未翻訳の項目だけDBに保存する"""
    trans, created = Translation.objects.get_or_create(
        passage=passage,
        language_code="ja",
        defaults={
            "translation_text": translation_text or "",
            "title_translation_text": title_translation_text,
        },
    )
    if not created:
        updated_fields = []
        if not (trans.translation_text or "").strip() and translation_text:
            trans.translation_text = translation_text
            updated_fields.append("translation_text")
        if not (trans.title_translation_text or "").strip() and title_translation_text:
            trans.title_translation_text = title_translation_text
            updated_fields.append("title_translation_text")
        if updated_fields:
            trans.save(update_fields=updated_fields)


def main():
    parser = argparse.ArgumentParser(description="PLaMo batch translation")
    parser.add_argument("--book", type=int, help="Translate only the specified book ID.")
    parser.add_argument("--limit", type=int, help="Limit the number of passages to translate.")
    args = parser.parse_args()

    print("=" * 50)
    print(" PLaMo 3 Translate - Batch Translation")
    print("=" * 50)

    pending = get_pending_passages(book_id=args.book, limit=args.limit)
    total = len(pending)
    print(f"\nPending passages: {total}")
    if total == 0:
        print("No passages to translate.")
        return

    print("\nStarting translation...\n")
    completed = 0
    failed = 0

    try:
        for index, (passage, trans) in enumerate(pending, start=1):
            book = passage.chapter.book
            print("-" * 50)
            print(
                f"[{index}/{total}] "
                f"{book.title} / Chapter {passage.chapter.chapter_number} / Passage {passage.passage_number}"
            )
            if passage.title:
                print(f"Title: {passage.title}")

            try:
                title_translation = None
                body_translation = None

                title = passage.title or ""
                existing_title_trans = (trans.title_translation_text or "") if trans else ""
                if title.strip() and not existing_title_trans.strip():
                    print("    Translating title...", flush=True)
                    title_translation = translate_to_japanese(title)
                    if not title_translation:
                        raise ValueError("Title returned an empty translation.")

                body = passage.body or ""
                existing_body_trans = (trans.translation_text or "") if trans else ""
                if body.strip() and not existing_body_trans.strip():
                    print("    Translating body...", flush=True)
                    body_translation = translate_to_japanese(body.strip())
                    if not body_translation:
                        raise ValueError("Body returned an empty translation.")

                save_translation(
                    passage,
                    title_translation_text=title_translation,
                    translation_text=body_translation,
                )
                completed += 1
                print("Saved successfully.")
            except Exception as exc:
                failed += 1
                print(f"ERROR: {exc}")

            print(
                f"Progress: {completed} completed / {failed} failed / {index} processed",
                flush=True,
            )
    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")

    print("\n" + "=" * 50)
    print("Batch translation finished.")
    print(f"Completed: {completed}")
    print(f"Failed:    {failed}")
    print("=" * 50)


if __name__ == "__main__":
    main()
