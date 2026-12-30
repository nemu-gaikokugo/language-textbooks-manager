import html
import re

import regex

NON_SPACED_SCRIPT_PATTERN = regex.compile(
    r"[\p{Script=Myanmar}\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}"
    r"\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Tibetan}]"
)


def auto_line_break(text):
    """句読点の後に改行を挿入する。既存の改行・段落は維持する。"""
    if not text:
        return text

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 半角の . ? ! は、直後にスペースがある場合のみ改行
    text = re.sub(r"([.!?])[ \t]+(?=\S)", r"\1\n", text)

    # 全角の句読点は、直後に文章が続く場合に改行
    text = re.sub(r"([。！？])[ \t]*(?=\S)", r"\1\n", text)

    return text.strip()


def split_paragraphs(text):
    """空行（\\n\\n）単位で段落に分割する。"""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    return [p.strip() for p in normalized.split("\n\n") if p.strip()]


def split_lines(text):
    """改行単位で分割する。"""
    if not text:
        return []
    return text.splitlines()


def split_display_forms(display_form):
    """パイプ区切りの表示対象をリストにする。"""
    return [
        part.strip()
        for part in str(display_form or "").split("|")
        if part.strip()
    ]


def build_word_pattern(word):
    """単語の文字種に応じた検索用正規表現を組み立てる。"""
    escaped = regex.escape(word)

    if NON_SPACED_SCRIPT_PATTERN.search(word):
        return r"(?<!\u1039)" + escaped + r"(?![\p{M}])"

    return (
        r"(?<![\p{L}\p{M}\p{N}_])"
        + escaped
        + r"(?![\p{L}\p{M}\p{N}_])"
    )


def build_pattern(words):
    """複数の表示対象から検索用正規表現を作成する。"""
    sorted_words = sorted(set(words), key=len, reverse=True)
    if not sorted_words:
        return None
    alternatives = "|".join(build_word_pattern(word) for word in sorted_words)
    return f"(?:{alternatives})"


def contains_word(sentence, words):
    """複数の表示対象がすべて文章中に含まれるか判定する。"""
    for word in words:
        pattern = build_word_pattern(word)
        if not regex.search(pattern, sentence, flags=regex.IGNORECASE):
            return False
    return bool(words)


def underline_word(sentence, words):
    """文章中の表示対象すべてに下線を付ける。"""
    pattern = build_pattern(words)
    if not pattern:
        return html.escape(sentence)

    parts = []
    last_index = 0
    for match in regex.finditer(pattern, sentence, flags=regex.IGNORECASE):
        parts.append(html.escape(sentence[last_index:match.start()]))
        parts.append(f"<u>{html.escape(match.group(0))}</u>")
        last_index = match.end()

    parts.append(html.escape(sentence[last_index:]))
    return "".join(parts)
