
import html
import streamlit as st

from modules.database import (
    fetch_all,
    fetch_one,
    execute,
    get_or_create_vocabulary_meaning
)
from modules.word_selector_component import word_selector


st.set_page_config(
    page_title="読解",
    page_icon="📖",
    layout="wide"
)

st.title("📖 読解")
st.caption("登録した文章を読んで、新出単語を確認できます。")


# --------------------------------------------------
# 段落分割
# --------------------------------------------------

def split_paragraphs(text):
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()

    if not text:
        return []

    return [
        paragraph.strip()
        for paragraph in text.split("\n\n")
        if paragraph.strip()
    ]


# --------------------------------------------------
# 未知語登録
# --------------------------------------------------

def add_unknown_word(passage_id, language_code, word):

    word = word.strip()

    if not word:
        return "単語が空です。"

    # vocabularyに既存の単語があるか確認
    existing = fetch_one("""
        SELECT id
        FROM vocabulary
        WHERE language_code = ?
          AND word = ?
        LIMIT 1
    """, (language_code, word))

    if existing:
        vocabulary_id = existing["id"]

    else:
        # vocabularyに新規登録
        execute("""
            INSERT INTO vocabulary (
                language_code,
                word,
                reading
            )
            VALUES (?, ?, NULL)
        """, (language_code, word))

        # 登録した単語のIDを取得
        new_word = fetch_one("""
            SELECT id
            FROM vocabulary
            WHERE language_code = ?
              AND word = ?
            ORDER BY id DESC
            LIMIT 1
        """, (language_code, word))

        if not new_word:
            return "単語の登録に失敗しました。"

        vocabulary_id = new_word["id"]

    # 現在の文章にすでに登録されているか確認
    association = fetch_one("""
        SELECT id
        FROM passage_vocabulary
        WHERE passage_id = ?
          AND vocabulary_id = ?
        LIMIT 1
    """, (passage_id, vocabulary_id))

    if association:
        return f"「{word}」は既にこの文章に登録されています。"

    # sort_orderを取得
    sort_order = fetch_one("""
        SELECT COALESCE(MAX(sort_order), 0) + 1 AS next_order
        FROM passage_vocabulary
        WHERE passage_id = ?
    """, (passage_id,))

    next_order = sort_order["next_order"]

    # 文章と単語を関連付ける
    execute("""
        INSERT INTO passage_vocabulary (
            passage_id,
            vocabulary_id,
            vocabulary_meaning_id,
            display_form,
            note,
            sort_order
        )
        VALUES (?, ?, NULL, ?, NULL, ?)
    """, (
        passage_id,
        vocabulary_id,
        word,
        next_order
    ))

    return f"「{word}」を未知語一覧に追加しました。"


# --------------------------------------------------
# 参考書の選択
# --------------------------------------------------

books = fetch_all("""
    SELECT id, title, language_code
    FROM books
    ORDER BY id
""")

if not books:
    st.info("参考書が登録されていません。")
    st.stop()

book_options = {
    book["id"]: f'{book["title"]}（{book["language_code"]}）'
    for book in books
}

selected_book_id = st.selectbox(
    "参考書",
    options=list(book_options.keys()),
    format_func=lambda x: book_options[x]
)


# --------------------------------------------------
# 章の選択
# --------------------------------------------------

chapters = fetch_all("""
    SELECT id, chapter_number, title
    FROM chapters
    WHERE book_id = ?
    ORDER BY sort_order, chapter_number
""", (selected_book_id,))

if not chapters:
    st.info("この参考書には章が登録されていません。")
    st.stop()

chapter_options = {
    chapter["id"]: (
        f'第{chapter["chapter_number"]}章'
        + (f'：{chapter["title"]}' if chapter["title"] else '')
    )
    for chapter in chapters
}

selected_chapter_id = st.selectbox(
    "章",
    options=list(chapter_options.keys()),
    format_func=lambda x: chapter_options[x]
)


# --------------------------------------------------
# 文章の選択
# --------------------------------------------------

passages = fetch_all("""
    SELECT id, passage_number, title
    FROM passages
    WHERE chapter_id = ?
    ORDER BY sort_order, passage_number
""", (selected_chapter_id,))

if not passages:
    st.info("この章には文章が登録されていません。")
    st.stop()

passage_options = {
    passage["id"]: (
        f'文章 {passage["passage_number"]}'
        + (f'：{passage["title"]}' if passage["title"] else '')
    )
    for passage in passages
}

selected_passage_id = st.selectbox(
    "文章",
    options=list(passage_options.keys()),
    format_func=lambda x: passage_options[x]
)


# --------------------------------------------------
# 選択した文章の取得
# --------------------------------------------------

passage = fetch_one("""
    SELECT
        p.id,
        p.passage_number,
        p.title,
        p.body,
        c.chapter_number,
        c.title AS chapter_title,
        b.title AS book_title,
        b.language_code
    FROM passages p
    JOIN chapters c ON p.chapter_id = c.id
    JOIN books b ON c.book_id = b.id
    WHERE p.id = ?
""", (selected_passage_id,))

st.divider()

st.caption(
    f'{passage["book_title"]} / '
    f'第{passage["chapter_number"]}章'
)

# 登録直後のメッセージ表示
flash_key = f"reader_flash_{selected_passage_id}"

if flash_key in st.session_state:
    st.success(st.session_state.pop(flash_key))


# --------------------------------------------------
# 日本語訳の取得
# --------------------------------------------------

translation = fetch_one("""
    SELECT
        translation_text,
        title_translation_text
    FROM translations
    WHERE passage_id = ?
      AND language_code = 'ja'
""", (selected_passage_id,))

show_translation = st.checkbox(
    "日本語訳を表示する"
)


# --------------------------------------------------
# 本文・日本語訳
# --------------------------------------------------

original_paragraphs = split_paragraphs(passage["body"])

translated_paragraphs = []

if show_translation and translation:

    # 本文の日本語訳
    body_translation = translation["translation_text"] or ""

    if body_translation.strip():

        translated_paragraphs = split_paragraphs(
            body_translation
        )

    else:
        st.info("本文の日本語訳は登録されていません。")

elif show_translation and not translation:

    st.info("日本語訳は登録されていません。")

# --------------------------------------------------
# ハイライト対象の単語を取得
# --------------------------------------------------

highlight_vocabulary = fetch_all("""
    SELECT
        COALESCE(NULLIF(pv.display_form, ''), v.word) AS word
    FROM passage_vocabulary pv
    JOIN vocabulary v
        ON pv.vocabulary_id = v.id
    WHERE pv.passage_id = ?
    ORDER BY LENGTH(
        COALESCE(NULLIF(pv.display_form, ''), v.word)
    ) DESC
""", (selected_passage_id,))

highlight_words = [
    item["word"]
    for item in highlight_vocabulary
    if item["word"]
]

# --------------------------------------------------
# 原文の文字列選択・未知語登録
# --------------------------------------------------

selection = word_selector(
    paragraphs=original_paragraphs,
    translations=translated_paragraphs,
    show_translation=show_translation and bool(translation),
    highlight_words=highlight_words,
    title=passage["title"] or f'文章 {passage["passage_number"]}',
    title_translation=(
        (translation["title_translation_text"] or "")
        if show_translation and translation
        else ""
    ),
    key=f"word_selector_{selected_passage_id}"
)


# --------------------------------------------------
# 選択された単語をDBに登録
# --------------------------------------------------

if selection and isinstance(selection, dict):

    selected_word = selection.get("text", "").strip()
    nonce = selection.get("nonce")

    session_key = f"last_word_nonce_{selected_passage_id}"

    if selected_word and nonce:
        if st.session_state.get(session_key) != nonce:

            message = add_unknown_word(
                selected_passage_id,
                passage["language_code"],
                selected_word
            )

            st.session_state[session_key] = nonce

            if "追加しました" in message:

                # 成功メッセージを次の実行に引き継ぐ
                st.session_state[
                    f"reader_flash_{selected_passage_id}"
                ] = message

                # DBから最新の単語一覧を取得するため再実行
                st.rerun()

            elif "既に" in message:
                st.info(message)

            else:
                st.error(message)


# --------------------------------------------------
# 新出単語一覧
# --------------------------------------------------

st.divider()
st.markdown("### 新出単語")

vocabulary = fetch_all("""
    SELECT
        v.id AS vocabulary_id,
        pv.id AS passage_vocabulary_id,
        v.word,
        v.reading,
        vm.part_of_speech,
        pv.display_form,
        vm.id AS vocabulary_meaning_id,
        vm.meaning,
        pv.note
    FROM passage_vocabulary pv
    JOIN vocabulary v
        ON pv.vocabulary_id = v.id
    LEFT JOIN vocabulary_meanings vm
        ON pv.vocabulary_meaning_id = vm.id
    WHERE pv.passage_id = ?
    ORDER BY pv.sort_order, pv.id
""", (selected_passage_id,))

if not vocabulary:
    st.info("この文章には新出単語が登録されていません。")

else:

    for index, word in enumerate(vocabulary, start=1):

        with st.container(border=True):

            # display_word = word["display_form"] or word["word"]
            display_word = word["word"]

            st.markdown(f"**{index}. {display_word}**")

            if word["reading"]:
                st.caption(f'読み：{word["reading"]}')

            if word["part_of_speech"]:
                st.caption(f'品詞：{word["part_of_speech"]}')

            if word["meaning"]:
                st.write(f'意味：{word["meaning"]}')

            if word["note"]:
                st.caption(f'補足：{word["note"]}')

            # ------------------------------------------
            # 編集フォーム
            # ------------------------------------------

            with st.expander("✏️ 編集"):

                with st.form(
                    key=f"edit_vocabulary_{word['passage_vocabulary_id']}"
                ):

                    new_word = st.text_input(
                        "単語",
                        value=word["word"] or ""
                    )

                    new_display_form = st.text_input(
                        "表示形",
                        value=word["display_form"] or ""
                    )

                    new_reading = st.text_input(
                        "読み",
                        value=word["reading"] or ""
                    )

                    new_part_of_speech = st.text_input(
                        "品詞",
                        value=word["part_of_speech"] or ""
                    )

                    new_meaning = st.text_input(
                        "意味",
                        value=word["meaning"] or ""
                    )

                    new_note = st.text_area(
                        "補足",
                        value=word["note"] or ""
                    )

                    submitted = st.form_submit_button(
                        "変更を保存",
                        use_container_width=True
                    )

                    if submitted:

                        if not new_word.strip():
                            st.error("単語を入力してください。")

                        else:

                            # vocabularyテーブルを更新
                            execute("""
                                UPDATE vocabulary
                                SET
                                    word = ?,
                                    reading = ?
                                WHERE id = ?
                            """, (
                                new_word.strip(),
                                new_reading.strip(),
                                word["vocabulary_id"]
                            ))

                            # 意味が同じなら既存語義の品詞を更新し、NoteIDを維持する。
                            # 同じ意味・品詞の語義が既にある場合はそちらを再利用する。
                            meaning_id = None
                            if (
                                word["vocabulary_meaning_id"] is not None
                                and new_meaning.strip() == (word["meaning"] or "").strip()
                            ):
                                duplicate_meaning = fetch_one("""
                                    SELECT id
                                    FROM vocabulary_meanings
                                    WHERE vocabulary_id = ?
                                      AND meaning = ?
                                      AND part_of_speech = ?
                                      AND id <> ?
                                    LIMIT 1
                                """, (
                                    word["vocabulary_id"],
                                    new_meaning.strip(),
                                    new_part_of_speech.strip(),
                                    word["vocabulary_meaning_id"]
                                ))

                                if duplicate_meaning:
                                    meaning_id = duplicate_meaning["id"]
                                else:
                                    execute("""
                                        UPDATE vocabulary_meanings
                                        SET part_of_speech = ?
                                        WHERE id = ?
                                    """, (
                                        new_part_of_speech.strip(),
                                        word["vocabulary_meaning_id"]
                                    ))
                                    meaning_id = word["vocabulary_meaning_id"]

                            if meaning_id is None:
                                meaning_id = get_or_create_vocabulary_meaning(
                                    word["vocabulary_id"],
                                    new_meaning,
                                    new_part_of_speech
                                )

                            execute("""
                                UPDATE passage_vocabulary
                                SET
                                    display_form = ?,
                                    vocabulary_meaning_id = ?,
                                    note = ?
                                WHERE id = ?
                            """, (
                                new_display_form.strip(),
                                meaning_id,
                                new_note.strip(),
                                word["passage_vocabulary_id"]
                            ))

                            st.success("変更を保存しました。")
                            st.rerun()
