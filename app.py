
import streamlit as st

from modules.database import init_db

st.set_page_config(
    page_title="読解教材管理",
    page_icon="📚",
    layout="wide"
)

# DB初期化
init_db()

st.title("📚 読解教材管理アプリ")

st.write("参考書の読解文章・新出単語・訳文を管理します。")

st.info("左側のメニューから各機能を選択してください。")
