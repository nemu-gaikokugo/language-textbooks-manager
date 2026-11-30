
import streamlit as st

from modules.database import fetch_all

st.set_page_config(
    page_title="教材検索",
    page_icon="🔍",
    layout="wide"
)

st.title("🔍 教材検索")


# ==========================================
# 検索条件
# ==========================================

books = fetch_all("""
    SELECT * FROM books
    ORDER BY title
""")

if not books:
    st.info("参考書が登録されていません。")
    st.stop()

book_options = {
    "すべて": None,
    **{
        b["title"]: b["id"]
        for b in books
    }
}

selected_book = st.selectbox(
    "参考書",
    list(book_options.keys())
)

book_id = book_options[selected_book]

# 章による絞り込み
if book_id is not None:

    chapters = fetch_all("""
        SELECT * FROM chapters
        WHERE book_id = ?
        ORDER BY sort_order, chapter_number
    """, (book_id,))

else:

    chapters = fetch_all("""
        SELECT c.*
        FROM chapters c
        JOIN books b ON c.book_id = b.id
        ORDER BY b.title, c.sort_order, c.chapter_number
    """)

chapter_options = {
    "すべて": None,
    **{
        f"第{c['chapter_number']}章 {c['title'] or ''}": c["id"]
        for c in chapters
    }
}

selected_chapter = st.selectbox(
    "章",
    list(chapter_options.keys())
)

chapter_id = chapter_options[selected_chapter]


# ==========================================
# 検索条件入力
# ==========================================

st.divider()

search_type = st.radio(
    "検索対象",
    ["すべて", "読解本文", "日本語訳", "新出単語"],
    horizontal=True
)

keyword = st.text_input(
    "検索キーワード",
    placeholder="キーワードを入力してください"
)

search_button = st.button(
    "検索",
    type="primary"
)


# ==========================================
# 検索処理
# ==========================================

if search_button:

    if not keyword.strip():

        st.warning("検索キーワードを入力してください。")

    else:

        conditions = []
        params = []

        if book_id is not None:
            conditions.append("b.id = ?")
            params.append(book_id)

        if chapter_id is not None:
            conditions.append("c.id = ?")
            params.append(chapter_id)

        scope = ""

        if conditions:
            scope = " AND " + " AND ".join(conditions)

        results = {}

        # ----------------------------------
        # 読解本文
        # ----------------------------------

        if search_type in ["すべて", "読解本文"]:

            results["読解本文"] = fetch_all(f"""
                SELECT
                    p.*,
                    c.chapter_number,
                    c.title AS chapter_title,
                    b.title AS book_title
                FROM passages p
                JOIN chapters c ON p.chapter_id = c.id
                JOIN books b ON c.book_id = b.id
                WHERE p.body LIKE ?
                {scope}
                ORDER BY b.title, c.chapter_number, p.sort_order
            """, tuple([f"%{keyword.strip()}%"] + params))

        # ----------------------------------
        # 日本語訳
        # ----------------------------------

        if search_type in ["すべて", "日本語訳"]:

            results["日本語訳"] = fetch_all(f"""
                SELECT
                    p.*,
                    t.translation_text,
                    c.chapter_number,
                    c.title AS chapter_title,
                    b.title AS book_title
                FROM translations t
                JOIN passages p ON t.passage_id = p.id
                JOIN chapters c ON p.chapter_id = c.id
                JOIN books b ON c.book_id = b.id
                WHERE t.translation_text LIKE ?
                {scope}
                ORDER BY b.title, c.chapter_number, p.sort_order
            """, tuple([f"%{keyword.strip()}%"] + params))

        # ----------------------------------
        # 新出単語
        # ----------------------------------

        if search_type in ["すべて", "新出単語"]:

            results["新出単語"] = fetch_all(f"""
                SELECT
                    vm.meaning,
                    pv.display_form,
                    pv.note,
                    v.word,
                    v.reading,
                    vm.part_of_speech,
                    p.id AS passage_id,
                    p.passage_number,
                    p.title AS passage_title,
                    c.chapter_number,
                    c.title AS chapter_title,
                    b.title AS book_title
                FROM passage_vocabulary pv
                JOIN vocabulary v
                    ON pv.vocabulary_id = v.id
                LEFT JOIN vocabulary_meanings vm
                    ON pv.vocabulary_meaning_id = vm.id
                JOIN passages p
                    ON pv.passage_id = p.id
                JOIN chapters c
                    ON p.chapter_id = c.id
                JOIN books b
                    ON c.book_id = b.id
                WHERE (
                    v.word LIKE ?
                    OR pv.display_form LIKE ?
                    OR vm.meaning LIKE ?
                )
                {scope}
                ORDER BY b.title, c.chapter_number, p.sort_order,
                         pv.sort_order
            """, tuple(
                [f"%{keyword.strip()}%"] * 3 + params
            ))

        # ==================================
        # 検索結果表示
        # ==================================

        total = sum(len(v) for v in results.values())

        st.divider()
        st.subheader(f"検索結果：{total}件")

        if total == 0:

            st.info("該当するデータはありません。")

        # ----------------------------------
        # 本文・訳文検索結果
        # ----------------------------------

        for category in ["読解本文", "日本語訳"]:

            if category not in results:
                continue

            st.subheader(category)

            for p in results[category]:

                with st.expander(
                    f"{p['book_title']} / "
                    f"第{p['chapter_number']}章 / "
                    f"No.{p['passage_number']} "
                    f"{p['title'] or ''}"
                ):

                    st.markdown("**読解本文**")
                    st.write(p["body"])

                    translation = fetch_all("""
                        SELECT translation_text
                        FROM translations
                        WHERE passage_id = ?
                        AND language_code = 'ja'
                    """, (p["id"],))

                    if translation:
                        st.divider()
                        st.markdown("**日本語訳**")
                        st.write(
                            translation[0]["translation_text"]
                        )

                    words = fetch_all("""
                        SELECT
                            v.word,
                            v.reading,
                            vm.meaning,
                            pv.display_form
                        FROM passage_vocabulary pv
                        JOIN vocabulary v
                            ON pv.vocabulary_id = v.id
                        LEFT JOIN vocabulary_meanings vm
                            ON pv.vocabulary_meaning_id = vm.id
                        WHERE pv.passage_id = ?
                        ORDER BY pv.sort_order
                    """, (p["id"],))

                    if words:

                        st.divider()
                        st.markdown("**新出単語**")

                        st.dataframe(
                            [
                                {
                                    "単語": w["word"],
                                    "読み": w["reading"],
                                    "本文中の表記": w["display_form"],
                                    "意味": w["meaning"]
                                }
                                for w in words
                            ],
                            use_container_width=True,
                            hide_index=True
                        )

        # ----------------------------------
        # 単語検索結果
        # ----------------------------------

        if "新出単語" in results:

            st.subheader("新出単語")

            for w in results["新出単語"]:

                with st.expander(
                    f"{w['word']} / {w['meaning'] or ''}"
                ):

                    st.write(f"読み：{w['reading'] or '-'}")
                    st.write(f"品詞：{w['part_of_speech'] or '-'}")
                    st.write(f"本文中の表記：{w['display_form'] or '-'}")
                    st.write(f"補足：{w['note'] or '-'}")

                    st.caption(
                        f"{w['book_title']} / "
                        f"第{w['chapter_number']}章 / "
                        f"No.{w['passage_number']} "
                        f"{w['passage_title'] or ''}"
                    )

                    passage = fetch_all("""
                        SELECT body
                        FROM passages
                        WHERE id = ?
                    """, (w["passage_id"],))

                    if passage:
                        st.write(passage[0]["body"])
