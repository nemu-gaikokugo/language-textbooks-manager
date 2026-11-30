"""vocabulary.part_of_speech を vocabulary_meanings.part_of_speech へ移行する。

前提: migrate_vocabulary_meanings.py を実行済みであること。
実行: python scripts/migrate_vocabulary_part_of_speech.py
"""

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "database" / "reading.db"


def columns(conn, table):
    return {row["name"] for row in conn.execute(f'PRAGMA table_info("{table}")')}


def migrate():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DBが見つかりません: {DB_PATH}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = DB_PATH.with_name(
        f"{DB_PATH.stem}.backup_pos_{timestamp}{DB_PATH.suffix}"
    )
    shutil.copy2(DB_PATH, backup_path)
    print(f"バックアップを作成しました: {backup_path}")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        # vocabularyを再構築するため、移行トランザクション中だけFK検査を停止。
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")

        if not all(
            name in {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            for name in ("vocabulary", "vocabulary_meanings", "passage_vocabulary")
        ):
            raise RuntimeError(
                "語義分離前のDBです。先に scripts/migrate_vocabulary_meanings.py を実行してください。"
            )

        vocab_cols = columns(conn, "vocabulary")
        meaning_cols = columns(conn, "vocabulary_meanings")

        if "part_of_speech" not in meaning_cols:
            conn.execute("""
                ALTER TABLE vocabulary_meanings
                ADD COLUMN part_of_speech TEXT NOT NULL DEFAULT ''
            """)

        if "part_of_speech" in vocab_cols:
            # 既存の品詞を、その単語に属するすべての語義へ引き継ぐ。
            conn.execute("""
                UPDATE vocabulary_meanings
                SET part_of_speech = COALESCE((
                    SELECT NULLIF(TRIM(v.part_of_speech), '')
                    FROM vocabulary v
                    WHERE v.id = vocabulary_meanings.vocabulary_id
                ), '')
            """)

            # 語義の一意性を「単語 + 意味 + 品詞」に変更する。
            # これにより、訳語が同じでも品詞が異なる語義を別々に保持できる。
            conn.execute("""
                CREATE TABLE vocabulary_meanings_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vocabulary_id INTEGER NOT NULL,
                    meaning TEXT NOT NULL,
                    part_of_speech TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (vocabulary_id)
                        REFERENCES vocabulary(id) ON DELETE CASCADE,
                    UNIQUE (vocabulary_id, meaning, part_of_speech)
                )
            """)
            conn.execute("""
                INSERT INTO vocabulary_meanings_new (
                    id, vocabulary_id, meaning, part_of_speech, created_at
                )
                SELECT id, vocabulary_id, meaning, part_of_speech, created_at
                FROM vocabulary_meanings
            """)
            conn.execute("DROP TABLE vocabulary_meanings")
            conn.execute(
                "ALTER TABLE vocabulary_meanings_new RENAME TO vocabulary_meanings"
            )

            # 旧制約 UNIQUE(language_code, word, part_of_speech) のまま
            # 同じ見出し語が複数行存在すると、移行後の一意性を保証できない。
            duplicates = conn.execute("""
                SELECT language_code, word, COUNT(*) AS n
                FROM vocabulary
                GROUP BY language_code, word
                HAVING COUNT(*) > 1
            """).fetchall()
            if duplicates:
                details = "; ".join(
                    f"{r['language_code']}:{r['word']} ({r['n']}件)"
                    for r in duplicates[:20]
                )
                raise RuntimeError(
                    "同じ言語・見出し語で複数のvocabularyレコードが見つかりました。"
                    "語義や文章との紐付けを自動統合すると既存データを損なう可能性があるため、"
                    f"移行を中止しました: {details}"
                )

            conn.execute("""
                CREATE TABLE vocabulary_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    language_code TEXT NOT NULL,
                    word TEXT NOT NULL,
                    reading TEXT,
                    UNIQUE (language_code, word)
                )
            """)
            conn.execute("""
                INSERT INTO vocabulary_new (id, language_code, word, reading)
                SELECT id, language_code, word, reading
                FROM vocabulary
            """)
            conn.execute("DROP TABLE vocabulary")
            conn.execute("ALTER TABLE vocabulary_new RENAME TO vocabulary")

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_vocabulary_meanings_vocabulary
            ON vocabulary_meanings(vocabulary_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_passage_vocabulary_meaning
            ON passage_vocabulary(vocabulary_meaning_id)
        """)

        # 既に移行済みの場合も、外部キー整合性を最後に検査する。
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise RuntimeError(f"外部キー違反があります: {fk_errors}")

        conn.commit()
        print("品詞カラムの移行が完了しました。")
        print("- vocabulary.part_of_speech: 削除")
        print("- vocabulary_meanings.part_of_speech: 追加・既存値を引き継ぎ")
        print("- vocabularyの一意制約: UNIQUE(language_code, word)")
        print("- vocabulary_meaningsの一意制約: UNIQUE(vocabulary_id, meaning, part_of_speech)")
        print(f"バックアップ: {backup_path}")

    except Exception:
        conn.rollback()
        print("移行に失敗しました。DBはロールバックされています。")
        print(f"バックアップは残っています: {backup_path}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
