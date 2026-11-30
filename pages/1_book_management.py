
import streamlit as st

from modules.database import fetch_all, fetch_one, execute

st.set_page_config(
    page_title="参考書管理",
    page_icon="📚",
    layout="wide"
)

st.title("📚 参考書・章管理")


# ==========================================
# 参考書管理
# ==========================================

st.header("参考書")

tab1, tab2 = st.tabs(["参考書一覧・編集", "参考書の新規登録"])


# ------------------------------------------
# 参考書一覧・編集
# ------------------------------------------

with tab1:

    books = fetch_all("""
        SELECT
            b.*,
            COUNT(DISTINCT c.id) AS chapter_count
        FROM books b
        LEFT JOIN chapters c ON b.id = c.book_id
        GROUP BY b.id
        ORDER BY b.id
    """)

    if not books:
        st.info("参考書がまだ登録されていません。")

    for book in books:

        with st.expander(
            f"{book['title']}（{book['language_code']}）"
            f" / 章数：{book['chapter_count']}"
        ):

            with st.form(f"edit_book_{book['id']}"):

                title = st.text_input(
                    "参考書名",
                    value=book["title"]
                )

                author = st.text_input(
                    "著者",
                    value=book["author"] or ""
                )

                language_code = st.text_input(
                    "対象言語コード",
                    value=book["language_code"]
                )

                description = st.text_area(
                    "説明",
                    value=book["description"] or ""
                )

                submitted = st.form_submit_button("更新")

                if submitted:

                    if not title.strip() or not language_code.strip():
                        st.error("参考書名と言語コードは必須です。")
                    else:
                        execute("""
                            UPDATE books
                            SET
                                title = ?,
                                author = ?,
                                language_code = ?,
                                description = ?
                            WHERE id = ?
                        """, (
                            title.strip(),
                            author.strip(),
                            language_code.strip(),
                            description.strip(),
                            book["id"]
                        ))

                        st.success("参考書を更新しました。")
                        st.rerun()

            if st.button(
                "この参考書を削除",
                key=f"delete_book_{book['id']}"
            ):

                execute(
                    "DELETE FROM books WHERE id = ?",
                    (book["id"],)
                )

                st.success("参考書を削除しました。")
                st.rerun()


# ------------------------------------------
# 参考書の新規登録
# ------------------------------------------

with tab2:

    with st.form("new_book_form"):

        new_title = st.text_input("参考書名")
        new_author = st.text_input("著者")

        new_language = st.text_input(
            "対象言語コード",
            placeholder="th / vi / zh / ko"
        )

        new_description = st.text_area("説明")

        submitted = st.form_submit_button("登録")

        if submitted:

            if not new_title.strip() or not new_language.strip():
                st.error("参考書名と言語コードは必須です。")

            else:

                execute("""
                    INSERT INTO books (
                        title,
                        author,
                        language_code,
                        description
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    new_title.strip(),
                    new_author.strip(),
                    new_language.strip(),
                    new_description.strip()
                ))

                st.success("参考書を登録しました。")
                st.rerun()


# ==========================================
# 章管理
# ==========================================

st.divider()

st.header("章管理")

books = fetch_all("""
    SELECT * FROM books
    ORDER BY id
""")

if not books:

    st.info("先に参考書を登録してください。")

else:

    book_options = {
        f"{book['title']} ({book['language_code']})": book["id"]
        for book in books
    }

    selected_book_name = st.selectbox(
        "参考書を選択",
        options=list(book_options.keys())
    )

    selected_book_id = book_options[selected_book_name]

    chapter_tab1, chapter_tab2 = st.tabs(
        ["章一覧・編集", "章の新規登録"]
    )

    # --------------------------------------
    # 章一覧・編集
    # --------------------------------------

    with chapter_tab1:

        chapters = fetch_all("""
            SELECT *
            FROM chapters
            WHERE book_id = ?
            ORDER BY sort_order, chapter_number
        """, (selected_book_id,))

        if not chapters:

            st.info("章がまだ登録されていません。")

        for chapter in chapters:

            chapter_label = (
                f"第{chapter['chapter_number']}章"
                + (
                    f"：{chapter['title']}"
                    if chapter["title"]
                    else ""
                )
            )

            with st.expander(chapter_label):

                with st.form(f"edit_chapter_{chapter['id']}"):

                    chapter_number = st.number_input(
                        "章番号",
                        min_value=0,
                        value=chapter["chapter_number"],
                        step=1
                    )

                    chapter_title = st.text_input(
                        "章タイトル",
                        value=chapter["title"] or ""
                    )

                    sort_order = st.number_input(
                        "表示順",
                        min_value=0,
                        value=chapter["sort_order"],
                        step=1
                    )

                    submitted = st.form_submit_button("更新")

                    if submitted:

                        try:
                            execute("""
                                UPDATE chapters
                                SET
                                    chapter_number = ?,
                                    title = ?,
                                    sort_order = ?
                                WHERE id = ?
                            """, (
                                chapter_number,
                                chapter_title.strip(),
                                sort_order,
                                chapter["id"]
                            ))

                            st.success("章を更新しました。")
                            st.rerun()

                        except Exception as e:
                            st.error(f"更新できませんでした: {e}")

                if st.button(
                    "この章を削除",
                    key=f"delete_chapter_{chapter['id']}"
                ):

                    execute(
                        "DELETE FROM chapters WHERE id = ?",
                        (chapter["id"],)
                    )

                    st.success("章を削除しました。")
                    st.rerun()

    # --------------------------------------
    # 章の新規登録
    # --------------------------------------

    with chapter_tab2:

        with st.form("new_chapter_form"):

            new_chapter_number = st.number_input(
                "章番号",
                min_value=0,
                value=1,
                step=1
            )

            new_chapter_title = st.text_input(
                "章タイトル"
            )

            new_sort_order = st.number_input(
                "表示順",
                min_value=0,
                value=1,
                step=1
            )

            submitted = st.form_submit_button("章を登録")

            if submitted:

                try:

                    execute("""
                        INSERT INTO chapters (
                            book_id,
                            chapter_number,
                            title,
                            sort_order
                        )
                        VALUES (?, ?, ?, ?)
                    """, (
                        selected_book_id,
                        new_chapter_number,
                        new_chapter_title.strip(),
                        new_sort_order
                    ))

                    st.success("章を登録しました。")
                    st.rerun()

                except Exception as e:

                    st.error(
                        f"章を登録できませんでした: {e}"
                    )
