
import streamlit as st

from modules.database import (
    fetch_all,
    fetch_one,
    execute,
    get_or_create_vocabulary_meaning
)

st.set_page_config(
    page_title="単語管理",
    page_icon="📝",
    layout="wide"
)

st.title("📝 新出単語管理")


# ==========================================
# 文章選択
# ==========================================

st.header("文章と単語の紐付け")

books = fetch_all("""
    SELECT * FROM books
    ORDER BY title
""")

if not books:
    st.warning("参考書を先に登録してください。")
    st.stop()

book_options = {
    f"{b['title']} ({b['language_code']})": b["id"]
    for b in books
}

book_name = st.selectbox(
    "参考書",
    list(book_options.keys())
)

book_id = book_options[book_name]

chapters = fetch_all("""
    SELECT * FROM chapters
    WHERE book_id = ?
    ORDER BY sort_order, chapter_number
""", (book_id,))

if not chapters:
    st.warning("章が登録されていません。")
    st.stop()

chapter_options = {
    f"第{c['chapter_number']}章：{c['title'] or ''}": c["id"]
    for c in chapters
}

chapter_name = st.selectbox(
    "章",
    list(chapter_options.keys())
)

chapter_id = chapter_options[chapter_name]

passages = fetch_all("""
    SELECT * FROM passages
    WHERE chapter_id = ?
    ORDER BY sort_order, passage_number
""", (chapter_id,))

if not passages:
    st.warning("読解文章が登録されていません。")
    st.stop()

passage_options = {
    f"No.{p['passage_number']}：{p['title'] or 'タイトルなし'}": p["id"]
    for p in passages
}

passage_name = st.selectbox(
    "読解文章",
    list(passage_options.keys())
)

passage_id = passage_options[passage_name]

# 選択した参考書の言語
language_code = next(
    b["language_code"] for b in books if b["id"] == book_id
)


# ==========================================
# 文章に紐付いた単語
# ==========================================

st.divider()
st.subheader("登録済み新出単語")

linked_words = fetch_all("""
    SELECT
        pv.id AS link_id,
        pv.display_form,
        vm.meaning,
        pv.note,
        pv.sort_order,
        v.id AS vocabulary_id,
        v.word,
        v.reading,
        vm.part_of_speech
    FROM passage_vocabulary pv
    JOIN vocabulary v
        ON pv.vocabulary_id = v.id
    LEFT JOIN vocabulary_meanings vm
        ON pv.vocabulary_meaning_id = vm.id
    WHERE pv.passage_id = ?
    ORDER BY pv.sort_order, pv.id
""", (passage_id,))

if linked_words:

    for word in linked_words:

        with st.expander(
            f"{word['word']} / {word['meaning'] or ''}"
        ):

            st.write(f"読み：{word['reading'] or '-'}")
            st.write(f"品詞：{word['part_of_speech'] or '-'}")
            st.write(f"本文中の表記：{word['display_form'] or '-'}")
            st.write(f"補足：{word['note'] or '-'}")

            if st.button(
                "この文章から紐付けを解除",
                key=f"unlink_{word['link_id']}"
            ):

                execute("""
                    DELETE FROM passage_vocabulary
                    WHERE id = ?
                """, (word["link_id"],))

                st.success("紐付けを解除しました。")
                st.rerun()

else:

    st.info("この文章にはまだ単語が登録されていません。")


# ==========================================
# 単語の登録・紐付け
# ==========================================

st.divider()

tab1, tab2 = st.tabs(["既存単語を紐付け", "新しい単語を登録"])


# ------------------------------------------
# 既存単語を紐付け
# ------------------------------------------

with tab1:

    existing_words = fetch_all("""
        SELECT *
        FROM vocabulary
        WHERE language_code = ?
        ORDER BY word
    """, (language_code,))

    if not existing_words:

        st.info("登録済み単語がありません。")

    else:

        word_options = {
            f"{w['word']} / {w['reading'] or ''}": w["id"]
            for w in existing_words
        }

        selected_word_name = st.selectbox(
            "単語を選択",
            list(word_options.keys())
        )

        selected_word_id = word_options[selected_word_name]

        with st.form("link_existing_word"):

            display_form = st.text_input("本文中の表記")

            meaning = st.text_input("この文章での意味")

            part_of_speech = st.text_input(
                "品詞",
                placeholder="動詞、名詞、形容詞など"
            )

            note = st.text_area("補足")

            sort_order = st.number_input(
                "表示順",
                min_value=0,
                value=len(linked_words) + 1
            )

            submitted = st.form_submit_button("文章に追加")

            if submitted:

                try:

                    meaning_id = get_or_create_vocabulary_meaning(
                        selected_word_id,
                        meaning,
                        part_of_speech
                    )

                    execute("""
                        INSERT INTO passage_vocabulary (
                            passage_id,
                            vocabulary_id,
                            vocabulary_meaning_id,
                            display_form,
                            note,
                            sort_order
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        passage_id,
                        selected_word_id,
                        meaning_id,
                        display_form.strip(),
                        note.strip(),
                        sort_order
                    ))

                    st.success("単語を紐付けました。")
                    st.rerun()

                except Exception as e:

                    st.error(f"登録できませんでした: {e}")


# ------------------------------------------
# 新しい単語を登録
# ------------------------------------------

with tab2:

    with st.form("new_word_form"):

        new_word = st.text_input("見出し語")

        new_reading = st.text_input("読み・発音")

        new_pos = st.text_input(
            "品詞",
            placeholder="動詞、名詞、形容詞など"
        )

        display_form = st.text_input("本文中の表記")

        meaning = st.text_input("この文章での意味")

        note = st.text_area("補足")

        sort_order = st.number_input(
            "表示順",
            min_value=0,
            value=len(linked_words) + 1,
            key="new_word_sort"
        )

        submitted = st.form_submit_button("単語を登録・紐付け")

        if submitted:

            if not new_word.strip():

                st.error("見出し語を入力してください。")

            else:

                try:

                    # 既存単語の確認
                    existing = fetch_one("""
                        SELECT id
                        FROM vocabulary
                        WHERE language_code = ?
                        AND word = ?
                    """, (
                        language_code,
                        new_word.strip()
                    ))

                    if existing:

                        vocabulary_id = existing["id"]

                        # 既存の読みが空なら補完
                        execute("""
                            UPDATE vocabulary
                            SET reading = CASE
                                WHEN reading IS NULL OR reading = ''
                                THEN ?
                                ELSE reading
                            END
                            WHERE id = ?
                        """, (
                            new_reading.strip(),
                            vocabulary_id
                        ))

                    else:

                        vocabulary_id = execute("""
                            INSERT INTO vocabulary (
                                language_code,
                                word,
                                reading
                            )
                            VALUES (?, ?, ?)
                        """, (
                            language_code,
                            new_word.strip(),
                            new_reading.strip()
                        ))

                    # 語義を単語マスターに紐付け、文章側から参照する
                    meaning_id = get_or_create_vocabulary_meaning(
                        vocabulary_id,
                        meaning,
                        new_pos
                    )

                    execute("""
                        INSERT INTO passage_vocabulary (
                            passage_id,
                            vocabulary_id,
                            vocabulary_meaning_id,
                            display_form,
                            note,
                            sort_order
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        passage_id,
                        vocabulary_id,
                        meaning_id,
                        display_form.strip(),
                        note.strip(),
                        sort_order
                    ))

                    st.success("単語を登録・紐付けしました。")
                    st.rerun()

                except Exception as e:

                    st.error(f"登録できませんでした: {e}")
