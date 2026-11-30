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
    """データベースとテーブルを初期化する。旧DBの意味移行は専用スクリプトで行う。"""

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
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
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
                FOREIGN KEY (chapter_id) REFERENCES chapters(id) ON DELETE CASCADE,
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
                FOREIGN KEY (passage_id) REFERENCES passages(id) ON DELETE CASCADE,
                UNIQUE (passage_id, language_code)
            )
        """)

        translation_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(translations)").fetchall()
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
                UNIQUE (language_code, word)
            )
        """)

        # 単語ごとの語義
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vocabulary_meanings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vocabulary_id INTEGER NOT NULL,
                meaning TEXT NOT NULL,
                part_of_speech TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (vocabulary_id) REFERENCES vocabulary(id) ON DELETE CASCADE,
                UNIQUE (vocabulary_id, meaning, part_of_speech)
            )
        """)

        # AnkiノートID管理（語義1件につきAnkiノート1件）
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anki_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vocabulary_meaning_id INTEGER NOT NULL UNIQUE,
                note_id TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (vocabulary_meaning_id)
                    REFERENCES vocabulary_meanings(id) ON DELETE CASCADE
            )
        """)

        # 文章と単語の関連付け
        conn.execute("""
            CREATE TABLE IF NOT EXISTS passage_vocabulary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                passage_id INTEGER NOT NULL,
                vocabulary_id INTEGER NOT NULL,
                vocabulary_meaning_id INTEGER,
                display_form TEXT,
                note TEXT,
                sort_order INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (passage_id) REFERENCES passages(id) ON DELETE CASCADE,
                FOREIGN KEY (vocabulary_id) REFERENCES vocabulary(id),
                FOREIGN KEY (vocabulary_meaning_id)
                    REFERENCES vocabulary_meanings(id) ON DELETE SET NULL,
                UNIQUE (passage_id, vocabulary_id)
            )
        """)

        pv_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(passage_vocabulary)").fetchall()
        }

        # 旧DBの場合は、移行スクリプトを先に実行するよう案内する。
        vocabulary_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(vocabulary)").fetchall()
        }
        meaning_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(vocabulary_meanings)").fetchall()
        }
        if (
            "meaning" in pv_columns
            or "vocabulary_meaning_id" not in pv_columns
            or "part_of_speech" in vocabulary_columns
            or "part_of_speech" not in meaning_columns
        ):
            raise RuntimeError(
                "データベースのスキーマ移行が必要です。アプリを起動する前に "
                "python scripts/migrate_vocabulary_part_of_speech.py を実行してください。"
            )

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
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_vocabulary_meanings_vocabulary
            ON vocabulary_meanings(vocabulary_id)
        """)


def get_or_create_vocabulary_meaning(vocabulary_id, meaning, part_of_speech=None):
    """単語と語義の組み合わせを取得・作成し、必要なら品詞を更新する。"""
    meaning = (meaning or "").strip()
    if not meaning:
        return None

    pos = (part_of_speech or "").strip()

    with get_connection() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO vocabulary_meanings (
                vocabulary_id, meaning, part_of_speech
            )
            VALUES (?, ?, ?)
        """, (vocabulary_id, meaning, pos))

        row = conn.execute("""
            SELECT id
            FROM vocabulary_meanings
            WHERE vocabulary_id = ?
              AND meaning = ?
              AND part_of_speech = ?
        """, (vocabulary_id, meaning, pos)).fetchone()

        meaning_id = row["id"]
        ensure_anki_note(conn, meaning_id)
        return meaning_id


def ensure_anki_note(conn, vocabulary_meaning_id):
    """語義に対応するAnki NoteIDを確保する。"""
    row = conn.execute("""
        SELECT id
        FROM anki_notes
        WHERE vocabulary_meaning_id = ?
    """, (vocabulary_meaning_id,)).fetchone()

    if row:
        return row["id"]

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

    return anki_note_pk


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
