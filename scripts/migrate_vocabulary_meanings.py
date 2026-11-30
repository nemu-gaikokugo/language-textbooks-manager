"""
旧DBの passage_vocabulary.meaning を vocabulary_meanings に移行し、
各語義にAnki NoteIDを発行するスクリプト。

実行:
    python scripts/migrate_vocabulary_meanings.py

実行前に database/reading.db のバックアップを自動作成する。
"""

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "database" / "reading.db"


def table_exists(conn, table_name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    ).fetchone() is not None


def ensure_anki_note(conn, vocabulary_meaning_id):
    existing = conn.execute("""
        SELECT id
        FROM anki_notes
        WHERE vocabulary_meaning_id = ?
    """, (vocabulary_meaning_id,)).fetchone()

    if existing:
        return

    cursor = conn.execute("""
        INSERT INTO anki_notes (vocabulary_meaning_id, note_id)
        VALUES (?, '')
    """, (vocabulary_meaning_id,))

    anki_note_pk = cursor.lastrowid
    note_id = f"LTM-{anki_note_pk:08d}"

    conn.execute("""
        UPDATE anki_notes
        SET note_id = ?
        WHERE id = ?
    """, (note_id, anki_note_pk))


def migrate():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DBが見つかりません: {DB_PATH}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = DB_PATH.with_name(
        f"{DB_PATH.stem}.backup_{timestamp}{DB_PATH.suffix}"
    )
    shutil.copy2(DB_PATH, backup_path)
    print(f"バックアップを作成しました: {backup_path}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        conn.execute("BEGIN IMMEDIATE")

        if not table_exists(conn, "vocabulary_meanings"):
            conn.execute("""
                CREATE TABLE vocabulary_meanings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vocabulary_id INTEGER NOT NULL,
                    meaning TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (vocabulary_id)
                        REFERENCES vocabulary(id) ON DELETE CASCADE,
                    UNIQUE (vocabulary_id, meaning)
                )
            """)

        if not table_exists(conn, "anki_notes"):
            conn.execute("""
                CREATE TABLE anki_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vocabulary_meaning_id INTEGER NOT NULL UNIQUE,
                    note_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (vocabulary_meaning_id)
                        REFERENCES vocabulary_meanings(id) ON DELETE CASCADE
                )
            """)

        pv_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(passage_vocabulary)"
            ).fetchall()
        }

        if "vocabulary_meaning_id" not in pv_columns:
            conn.execute("""
                ALTER TABLE passage_vocabulary
                ADD COLUMN vocabulary_meaning_id INTEGER
                REFERENCES vocabulary_meanings(id) ON DELETE SET NULL
            """)

        if "meaning" in pv_columns:
            # 同じ単語・同じ意味は1レコードにまとめる。
            conn.execute("""
                INSERT OR IGNORE INTO vocabulary_meanings (
                    vocabulary_id,
                    meaning
                )
                SELECT DISTINCT
                    vocabulary_id,
                    TRIM(meaning)
                FROM passage_vocabulary
                WHERE meaning IS NOT NULL
                  AND TRIM(meaning) <> ''
            """)

            # 各出現レコードを共通の語義レコードへ紐付ける。
            conn.execute("""
                UPDATE passage_vocabulary AS pv
                SET vocabulary_meaning_id = (
                    SELECT vm.id
                    FROM vocabulary_meanings vm
                    WHERE vm.vocabulary_id = pv.vocabulary_id
                      AND vm.meaning = TRIM(pv.meaning)
                )
                WHERE pv.meaning IS NOT NULL
                  AND TRIM(pv.meaning) <> ''
            """)

            # 旧データのうち、新テーブルへ紐付かなかったものがないか確認する。
            unlinked = conn.execute("""
                SELECT COUNT(*)
                FROM passage_vocabulary
                WHERE meaning IS NOT NULL
                  AND TRIM(meaning) <> ''
                  AND vocabulary_meaning_id IS NULL
            """).fetchone()[0]

            if unlinked:
                raise RuntimeError(
                    f"語義の紐付けに失敗したレコードが {unlinked} 件あります。"
                )

            # 移行後は旧カラムを削除する。
            conn.execute("""
                ALTER TABLE passage_vocabulary
                DROP COLUMN meaning
            """)

        # 既存の語義すべてにNoteIDを確保する。
        meaning_ids = conn.execute("""
            SELECT id
            FROM vocabulary_meanings
            ORDER BY id
        """).fetchall()

        for row in meaning_ids:
            ensure_anki_note(conn, row["id"])

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_passage_vocabulary_meaning
            ON passage_vocabulary(vocabulary_meaning_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_vocabulary_meanings_vocabulary
            ON vocabulary_meanings(vocabulary_id)
        """)

        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise RuntimeError(f"外部キー違反があります: {fk_errors}")

        conn.commit()

        pv_count = conn.execute(
            "SELECT COUNT(*) FROM passage_vocabulary"
        ).fetchone()[0]
        meaning_count = conn.execute(
            "SELECT COUNT(*) FROM vocabulary_meanings"
        ).fetchone()[0]
        note_count = conn.execute(
            "SELECT COUNT(*) FROM anki_notes"
        ).fetchone()[0]

        print("移行が完了しました。")
        print(f"文章・単語の紐付け: {pv_count} 件")
        print(f"語義: {meaning_count} 件")
        print(f"Anki NoteID: {note_count} 件")

    except Exception:
        conn.rollback()
        print("移行に失敗しました。DBはロールバックされています。")
        print(f"バックアップは残っています: {backup_path}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
