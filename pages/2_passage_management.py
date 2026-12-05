
import streamlit as st
import re

from modules.database import fetch_all, fetch_one, execute

st.set_page_config(
    page_title="読解文章管理",
    page_icon="📖",
    layout="wide"
)

st.title("📖 読解文章管理")

# Ctrl+Enter送信時はフォーム先頭のform_submit_buttonが押されるため、
# 「登録」「更新」をPython側で先頭に配置し、見た目のみ最下部へ移動する。
st.html("""
<style>
div[data-testid="stForm"] div[class*="st-key-submit_new_passage"],
div[data-testid="stForm"] div[class*="st-key-submit_edit_passage_"] {
    order: 999;
}
</style>
""")

def auto_line_break(text):
    """
    句読点の後に改行を挿入する。
    既存の改行・段落は維持する。
    """

    if not text:
        return text

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 半角の . ? ! は、直後にスペースがある場合のみ改行
    text = re.sub(
        r'([.!?])[ \t]+(?=\S)',
        r'\1\n',
        text
    )

    # 全角の句読点は、直後に文章が続く場合に改行
    text = re.sub(
        r'([。！？])[ \t]*(?=\S)',
        r'\1\n',
        text
    )

    return text.strip()


def apply_auto_line_break(key):
    st.session_state[key] = auto_line_break(
        st.session_state[key]
    )


# ==========================================
# 参考書・章の選択
# ==========================================

books = fetch_all("""
    SELECT * FROM books
    ORDER BY id
""")

if not books:
    st.warning("先に参考書を登録してください。")
    st.stop()

book_options = {
    f"{book['title']} ({book['language_code']})": book["id"]
    for book in books
}

selected_book_name = st.selectbox(
    "参考書",
    options=list(book_options.keys())
)

selected_book_id = book_options[selected_book_name]

chapters = fetch_all("""
    SELECT * FROM chapters
    WHERE book_id = ?
    ORDER BY sort_order, chapter_number
""", (selected_book_id,))

if not chapters:
    st.warning("この参考書には章が登録されていません。")
    st.stop()

chapter_options = {
    (
        f"第{chapter['chapter_number']}章"
        + (f"：{chapter['title']}" if chapter["title"] else "")
    ): chapter["id"]
    for chapter in chapters
}

selected_chapter_name = st.selectbox(
    "章",
    options=list(chapter_options.keys())
)

selected_chapter_id = chapter_options[selected_chapter_name]


# ==========================================
# 文章一覧
# ==========================================

st.divider()
st.header("登録済み文章")

passages = fetch_all("""
    SELECT *
    FROM passages
    WHERE chapter_id = ?
    ORDER BY sort_order, passage_number
""", (selected_chapter_id,))

if passages:

    passage_options = {
        (
            f"No.{p['passage_number']} "
            + (p["title"] or "タイトルなし")
        ): p["id"]
        for p in passages
    }

    selected_passage_name = st.selectbox(
        "編集する文章",
        options=list(passage_options.keys()),
        index=None,
        placeholder="文章を選択してください"
    )

    selected_passage_id = (
        passage_options[selected_passage_name]
        if selected_passage_name
        else None
    )

else:
    st.info("まだ文章が登録されていません。")
    selected_passage_id = None


# ==========================================
# 新規登録・編集
# ==========================================

st.divider()

tab1, tab2 = st.tabs(["新規登録", "編集・削除"])


# ------------------------------------------
# 新規登録
# ------------------------------------------

with tab1:

    st.subheader("新しい文章を登録")

    if st.session_state.pop("clear_new_passage_form", False):
        st.session_state["new_title"] = ""
        st.session_state["new_title_translation"] = ""
        st.session_state["new_body"] = ""
        st.session_state["new_translation"] = ""

    if "new_passage_success" in st.session_state:
        st.success(st.session_state.pop("new_passage_success"))

    with st.form("new_passage_form"):

        submitted = st.form_submit_button(
            "登録",
            key="submit_new_passage"
        )

        passage_number = st.number_input(
            "文章番号",
            min_value=1,
            value=len(passages) + 1,
            step=1
        )

        title = st.text_input(
            "文章タイトル",
            placeholder="文章タイトルを入力してください。",
            key="new_title"
            )

        title_translation = st.text_input(
            "タイトルの日本語訳",
            placeholder="タイトルの日本語訳を入力してください。",
            key="new_title_translation"
        )

        # 原文
        st.text_area(
            "読解本文",
            height=300,
            placeholder="ここに読解文章を入力してください。",
            key="new_body"
        )

        body_auto_clicked = st.form_submit_button(
            "原文を自動改行",
            on_click=apply_auto_line_break,
            args=("new_body",)
        )

        # 日本語訳
        st.text_area(
            "日本語訳",
            height=200,
            placeholder="ここに訳文を入力してください。",
            key="new_translation"
        )

        translation_auto_clicked = st.form_submit_button(
            "訳文を自動改行",
            on_click=apply_auto_line_break,
            args=("new_translation",)
        )

        if body_auto_clicked or translation_auto_clicked:
            st.info("自動改行しました。内容を確認してください。")

        elif submitted:

            body = st.session_state["new_body"]
            translation_text = st.session_state["new_translation"]

            if not body.strip():
                st.error("読解本文を入力してください。")

            else:

                try:

                    passage_id = execute("""
                        INSERT INTO passages (
                            chapter_id,
                            passage_number,
                            title,
                            body,
                            sort_order
                        )
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        selected_chapter_id,
                        passage_number,
                        title.strip(),
                        body.strip(),
                        passage_number
                    ))

                    if translation_text.strip() or title_translation.strip():

                        execute("""
                            INSERT INTO translations (
                                passage_id,
                                language_code,
                                translation_text,
                                title_translation_text
                            )
                            VALUES (?, ?, ?, ?)
                        """, (
                            passage_id,
                            "ja",
                            translation_text.strip(),
                            title_translation.strip() or None
                        ))

                    st.session_state["clear_new_passage_form"] = True
                    st.session_state["new_passage_success"] = "文章を登録しました。"
                    st.rerun()

                except Exception as e:

                    st.error(f"登録に失敗しました: {e}")


# ------------------------------------------
# 編集・削除
# ------------------------------------------

with tab2:

    if selected_passage_id is None:

        st.info("編集する文章を選択してください。")

    else:

        passage = fetch_one("""
            SELECT * FROM passages
            WHERE id = ?
        """, (selected_passage_id,))

        translation = fetch_one("""
            SELECT * FROM translations
            WHERE passage_id = ?
            AND language_code = 'ja'
        """, (selected_passage_id,))

        st.subheader("文章を編集")

        with st.form(f"edit_passage_{selected_passage_id}"):

            submitted = st.form_submit_button(
                "更新",
                key=f"submit_edit_passage_{selected_passage_id}"
            )

            edit_number = st.number_input(
                "文章番号",
                min_value=1,
                value=passage["passage_number"],
                step=1
            )

            edit_title = st.text_input(
                "文章タイトル",
                value=passage["title"] or ""
            )

            edit_title_translation_key = (
                f"edit_title_translation_{selected_passage_id}"
            )

            st.text_input(
                "タイトルの日本語訳",
                value=(
                    translation["title_translation_text"] or ""
                    if translation else ""
                ),
                key=edit_title_translation_key
            )

            edit_body_key = f"edit_body_{selected_passage_id}"
            edit_translation_key = f"edit_translation_{selected_passage_id}"

            # 原文
            st.text_area(
                "読解本文",
                value=passage["body"],
                height=300,
                key=edit_body_key
            )

            body_auto_clicked = st.form_submit_button(
                "原文を自動改行",
                on_click=apply_auto_line_break,
                args=(edit_body_key,)
            )

            # 日本語訳
            st.text_area(
                "日本語訳",
                value=translation["translation_text"] if translation else "",
                height=200,
                key=edit_translation_key
            )

            translation_auto_clicked = st.form_submit_button(
                "訳文を自動改行",
                on_click=apply_auto_line_break,
                args=(edit_translation_key,)
            )

            if body_auto_clicked or translation_auto_clicked:
                st.info("自動改行しました。内容を確認してください。")

            elif submitted:

                edit_body = st.session_state[edit_body_key]
                edit_translation = st.session_state[edit_translation_key]
                edit_title_translation = st.session_state[
                    edit_title_translation_key
                ]

                if not edit_body.strip():
                    st.error("読解本文を入力してください。")

                else:

                    try:

                        execute("""
                            UPDATE passages
                            SET
                                passage_number = ?,
                                title = ?,
                                body = ?,
                                sort_order = ?
                            WHERE id = ?
                        """, (
                            edit_number,
                            edit_title.strip(),
                            edit_body.strip(),
                            edit_number,
                            selected_passage_id
                        ))

                        if edit_translation.strip() or edit_title_translation.strip():

                            if translation:

                                execute("""
                                    UPDATE translations
                                    SET
                                        translation_text = ?,
                                        title_translation_text = ?
                                    WHERE id = ?
                                """, (
                                    edit_translation.strip(),
                                    edit_title_translation.strip() or None,
                                    translation["id"]
                                ))

                            else:

                                execute("""
                                    INSERT INTO translations (
                                        passage_id,
                                        language_code,
                                        translation_text,
                                        title_translation_text
                                    )
                                    VALUES (?, 'ja', ?, ?)
                                """, (
                                    selected_passage_id,
                                    edit_translation.strip(),
                                    edit_title_translation.strip() or None
                                ))

                        elif translation:

                            execute("""
                                DELETE FROM translations
                                WHERE id = ?
                            """, (translation["id"],))

                        st.success("文章を更新しました。")
                        st.rerun()

                    except Exception as e:

                        st.error(f"更新に失敗しました: {e}")

        st.divider()

        if st.button(
            "この文章を削除",
            type="secondary",
            key=f"delete_passage_{selected_passage_id}"
        ):

            execute("""
                DELETE FROM passages
                WHERE id = ?
            """, (selected_passage_id,))

            st.success("文章を削除しました。")
            st.rerun()
