from pathlib import Path
import streamlit.components.v1 as components


_COMPONENT_DIR = Path(__file__).parent / "word_selector_frontend"

_word_selector = components.declare_component(
    "word_selector",
    path=str(_COMPONENT_DIR)
)


def word_selector(
    paragraphs,
    translations=None,
    show_translation=False,
    highlight_words=None,
    title="",
    title_translation="",
    key=None
):
    return _word_selector(
        paragraphs=paragraphs,
        translations=translations or [],
        show_translation=show_translation,
        highlight_words=highlight_words or [],
        title=title,
        title_translation=title_translation,
        key=key,
        default=None
    )