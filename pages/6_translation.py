
import streamlit as st

from modules.database import fetch_all, fetch_one, execute
from modules.translator import translate_to_japanese


st.set_page_config(
    page_title="翻訳",
    page_icon="🌐",
    layout="wide"
)

st.title("🌐 日本語訳の生成")
st.caption("PLaMo 3 Translateを使って、登録済みの文章を翻訳します。")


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
        p.title,
        p.passage_number,
        p.body,
        b.title AS book_title
    FROM passages p
    JOIN chapters c ON p.chapter_id = c.id
    JOIN books b ON c.book_id = b.id
    WHERE p.id = ?
""", (selected_passage_id,))

translation = fetch_one("""
    SELECT translation_text
    FROM translations
    WHERE passage_id = ?
      AND language_code = 'ja'
""", (selected_passage_id,))


# --------------------------------------------------
# 原文の表示
# --------------------------------------------------

st.divider()

st.subheader(
    passage["title"]
    if passage["title"]
    else f'文章 {passage["passage_number"]}'
)

st.markdown("### 原文")
st.text(passage["body"])


# --------------------------------------------------
# 翻訳生成
# --------------------------------------------------

st.divider()
st.markdown("### 日本語訳")

# 文章ごとに編集内容を保持する
editor_key = f"translation_editor_{selected_passage_id}"

if editor_key not in st.session_state:
    st.session_state[editor_key] = (
        translation["translation_text"] if translation else ""
    )

if st.button("日本語訳を生成", type="primary"):
    try:
        with st.spinner("PLaMoで翻訳しています..."):
            # 段落単位で翻訳して結合する
            paragraphs = [
                p.strip()
                for p in passage["body"].split("\n\n")
                if p.strip()
            ]

            translated_paragraphs = []

            for paragraph in paragraphs:
                result = translate_to_japanese(paragraph)
                translated_paragraphs.append(result)

            generated_text = "\n\n".join(translated_paragraphs)

        st.session_state[editor_key] = generated_text
        st.success("翻訳が完了しました。内容を確認してください。")

    except Exception as e:
        st.error(f"翻訳中にエラーが発生しました: {e}")


# --------------------------------------------------
# 翻訳結果の編集
# --------------------------------------------------

edited_translation = st.text_area(
    "翻訳結果（編集できます）",
    key=editor_key,
    height=400
)


# --------------------------------------------------
# DBへの保存
# --------------------------------------------------

if st.button("日本語訳を保存"):
    if not edited_translation.strip():
        st.warning("翻訳結果が空です。")
    else:
        existing = fetch_one("""
            SELECT id
            FROM translations
            WHERE passage_id = ?
              AND language_code = 'ja'
        """, (selected_passage_id,))

        if existing:
            execute("""
                UPDATE translations
                SET translation_text = ?
                WHERE passage_id = ?
                  AND language_code = 'ja'
            """, (edited_translation, selected_passage_id))
        else:
            execute("""
                INSERT INTO translations (
                    passage_id,
                    language_code,
                    translation_text
                )
                VALUES (?, 'ja', ?)
            """, (selected_passage_id, edited_translation))

        st.success("日本語訳を保存しました。")
