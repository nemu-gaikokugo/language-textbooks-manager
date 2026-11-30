
import sys
import re
import argparse
from pathlib import Path


# --------------------------------------------------
# Project path
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


from modules.database import fetch_all, execute
from modules.translator import translate_to_japanese


# --------------------------------------------------
# Get pending passages
# --------------------------------------------------

def get_pending_passages(book_id=None, limit=None):
    """タイトルまたは本文が未翻訳の文章を取得する"""

    query = """
        SELECT
            p.id,
            p.passage_number,
            p.title AS passage_title,
            p.body,
            c.chapter_number,
            c.title AS chapter_title,
            b.id AS book_id,
            b.title AS book_title,
            b.language_code,

            t.id AS translation_id,
            t.translation_text,
            t.title_translation_text

        FROM passages p

        JOIN chapters c
            ON p.chapter_id = c.id

        JOIN books b
            ON c.book_id = b.id

        LEFT JOIN translations t
            ON p.id = t.passage_id
            AND t.language_code = 'ja'

        WHERE
            (
                (
                    p.title IS NOT NULL
                    AND TRIM(p.title) <> ''
                    AND (
                        t.title_translation_text IS NULL
                        OR TRIM(t.title_translation_text) = ''
                    )
                )
                OR
                (
                    t.translation_text IS NULL
                    OR TRIM(t.translation_text) = ''
                )
            )
    """

    params = []

    if book_id is not None:
        query += " AND b.id = ?"
        params.append(book_id)

    query += """
        ORDER BY
            b.id,
            c.sort_order,
            c.chapter_number,
            p.sort_order,
            p.passage_number
    """

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    return fetch_all(query, tuple(params))


# --------------------------------------------------
# Translation
# --------------------------------------------------

def translate_passage(body):
    """文章全体を一度に翻訳し、文章全体の文脈を共有する"""

    if not body or not body.strip():
        return ""

    print(
        "    Translating entire passage...",
        flush=True
    )

    translated = translate_to_japanese(body.strip())

    if not translated:
        raise ValueError(
            "Passage returned an empty translation."
        )

    return translated


# --------------------------------------------------
# Save translation
# --------------------------------------------------

def save_translation(
    passage_id,
    title_translation_text=None,
    translation_text=None
):
    """未翻訳の項目だけDBに保存する"""

    execute("""
        INSERT INTO translations (
            passage_id,
            language_code,
            translation_text,
            title_translation_text
        )
        VALUES (?, 'ja', ?, ?)

        ON CONFLICT (passage_id, language_code)
        DO UPDATE SET

            translation_text = CASE
                WHEN TRIM(translations.translation_text) = ''
                THEN excluded.translation_text
                ELSE translations.translation_text
            END,

            title_translation_text = CASE
                WHEN translations.title_translation_text IS NULL
                     OR TRIM(translations.title_translation_text) = ''
                THEN excluded.title_translation_text
                ELSE translations.title_translation_text
            END

    """, (
        passage_id,
        translation_text or "",
        title_translation_text
    ))


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description="PLaMo batch translation"
    )

    parser.add_argument(
        "--book",
        type=int,
        help="Translate only the specified book ID."
    )

    parser.add_argument(
        "--limit",
        type=int,
        help="Limit the number of passages to translate."
    )

    args = parser.parse_args()

    print("=" * 50)
    print(" PLaMo 3 Translate - Batch Translation")
    print("=" * 50)

    # 翻訳対象を取得
    passages = get_pending_passages(
        book_id=args.book,
        limit=args.limit
    )

    total = len(passages)

    print(f"\nPending passages: {total}")

    if total == 0:
        print("No passages to translate.")
        return

    print("\nStarting translation...\n")

    completed = 0
    failed = 0

    try:

        for index, passage in enumerate(passages, start=1):

            print("-" * 50)

            print(
                f"[{index}/{total}] "
                f"{passage['book_title']} / "
                f"Chapter {passage['chapter_number']} / "
                f"Passage {passage['passage_number']}"
            )

            if passage["passage_title"]:
                print(f"Title: {passage['passage_title']}")

            try:

                title_translation = None
                body_translation = None

                # ----------------------------------
                # Translate title if pending
                # ----------------------------------

                title = passage["passage_title"] or ""
                existing_title_translation = (
                    passage["title_translation_text"] or ""
                )

                if title.strip() and not existing_title_translation.strip():

                    print("    Translating title...", flush=True)

                    title_translation = translate_to_japanese(title)

                    if not title_translation:
                        raise ValueError(
                            "Title returned an empty translation."
                        )

                # ----------------------------------
                # Translate body if pending
                # ----------------------------------

                body = passage["body"] or ""
                existing_body_translation = (
                    passage["translation_text"] or ""
                )

                if body.strip() and not existing_body_translation.strip():

                    print("    Translating body...", flush=True)

                    body_translation = translate_passage(body)

                    if not body_translation:
                        raise ValueError(
                            "Body returned an empty translation."
                        )

                # ----------------------------------
                # Save to database
                # ----------------------------------

                save_translation(
                    passage["id"],
                    title_translation_text=title_translation,
                    translation_text=body_translation
                )

                completed += 1
                print("Saved successfully.")

            except Exception as e:

                failed += 1
                print(f"ERROR: {e}")

            print(
                f"Progress: {completed} completed / "
                f"{failed} failed / {index} processed",
                flush=True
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
