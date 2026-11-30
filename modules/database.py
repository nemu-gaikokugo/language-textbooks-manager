
import sqlite3
from pathlib import Path
from contextlib import contextmanager

# プロジェクトルート
BASE_DIR = Path(__file__).resolve().parent.parent

# DBファイル
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "reading.db"


@contextmanager
def get_connection():
    """SQLite接続を取得し、処理終了後に閉じる"""
    DB_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """データベースとテーブルを初期化する"""

    with get_connection() as conn:

        # 参考書
        conn.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT,
                language_code TEXT NOT NULL,
                description TEXT
            )
        """)

        # 章
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chapters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                chapter_number INTEGER NOT NULL,
                title TEXT,
                sort_order INTEGER NOT NULL DEFAULT 0,

                FOREIGN KEY (book_id)
                    REFERENCES books(id)
                    ON DELETE CASCADE,

                UNIQUE (book_id, chapter_number)
            )
        """)

        # 読解文章
        conn.execute("""
            CREATE TABLE IF NOT EXISTS passages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chapter_id INTEGER NOT NULL,
                passage_number INTEGER NOT NULL,
                title TEXT,
                body TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,

                FOREIGN KEY (chapter_id)
                    REFERENCES chapters(id)
                    ON DELETE CASCADE,

                UNIQUE (chapter_id, passage_number)
            )
        """)

        # 訳文
        conn.execute("""
            CREATE TABLE IF NOT EXISTS translations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                passage_id INTEGER NOT NULL,
                language_code TEXT NOT NULL,
                translation_text TEXT NOT NULL,
                title_translation_text TEXT,

                FOREIGN KEY (passage_id)
                    REFERENCES passages(id)
                    ON DELETE CASCADE,

                UNIQUE (passage_id, language_code)
            )
        """)

        # 既存DBへのカラム追加
        translation_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(translations)"
            ).fetchall()
        }

        if "title_translation_text" not in translation_columns:
            conn.execute("""
                ALTER TABLE translations
                ADD COLUMN title_translation_text TEXT
            """)

        # 単語マスター
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vocabulary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                language_code TEXT NOT NULL,
                word TEXT NOT NULL,
                reading TEXT,
                part_of_speech TEXT NOT NULL DEFAULT '',

                UNIQUE (language_code, word, part_of_speech)
            )
        """)

        # 文章と単語の関連付け
        conn.execute("""
            CREATE TABLE IF NOT EXISTS passage_vocabulary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                passage_id INTEGER NOT NULL,
                vocabulary_id INTEGER NOT NULL,
                display_form TEXT,
                meaning TEXT,
                note TEXT,
                sort_order INTEGER NOT NULL DEFAULT 0,

                FOREIGN KEY (passage_id)
                    REFERENCES passages(id)
                    ON DELETE CASCADE,

                FOREIGN KEY (vocabulary_id)
                    REFERENCES vocabulary(id),

                UNIQUE (passage_id, vocabulary_id)
            )
        """)

        # インデックス
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_chapters_book
            ON chapters(book_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_passages_chapter
            ON passages(chapter_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_passage_vocabulary_passage
            ON passage_vocabulary(passage_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_passage_vocabulary_word
            ON passage_vocabulary(vocabulary_id)
        """)


def fetch_all(query, params=()):
    """SELECT結果を全件取得する"""
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()


def fetch_one(query, params=()):
    """SELECT結果を1件取得する"""
    with get_connection() as conn:
        return conn.execute(query, params).fetchone()


def execute(query, params=()):
    """INSERT / UPDATE / DELETEを実行する"""
    with get_connection() as conn:
        cursor = conn.execute(query, params)
        return cursor.lastrowid
