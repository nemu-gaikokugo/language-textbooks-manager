const NON_SPACED_SCRIPT_REGEX =
    /[\p{Script=Myanmar}\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Tibetan}]/u;

function buildWordPattern(word) {
    const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (NON_SPACED_SCRIPT_REGEX.test(word)) {
        return `(?<!\\u1039)${escaped}(?![\\p{M}])`;
    }
    return `(?<![\\p{L}\\p{M}\\p{N}_])${escaped}(?![\\p{L}\\p{M}\\p{N}_])`;
}

function highlightText(element, text, words) {
    element.textContent = "";

    const wordGroups = words
        .map((word) =>
            String(word)
                .split("|")
                .map((part) => part.trim())
                .filter((part) => part.length > 0)
        )
        .filter((group) => group.length > 0);

    function containsPart(sentence, word) {
        const pattern = new RegExp(buildWordPattern(word), "iu");
        return pattern.test(sentence);
    }

    const activeWords = wordGroups
        .filter((group) => group.every((part) => containsPart(text, part)))
        .flat();

    const sortedWords = [...new Set(activeWords)].sort((a, b) => b.length - a.length);
    if (sortedWords.length === 0) {
        element.textContent = text;
        return;
    }

    const pattern = new RegExp(`(?:${sortedWords.map(buildWordPattern).join("|")})`, "giu");
    let lastIndex = 0;
    let match;

    while ((match = pattern.exec(text)) !== null) {
        if (match.index > lastIndex) {
            element.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
        }
        const mark = document.createElement("span");
        mark.className = "vocab-highlight";
        mark.textContent = match[0];
        element.appendChild(mark);
        lastIndex = pattern.lastIndex;
    }

    if (lastIndex < text.length) {
        element.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const payloadEl = document.getElementById("reader-payload");
    const surface = document.getElementById("reader-surface");
    if (!payloadEl || !surface) return;

    const state = JSON.parse(payloadEl.textContent);
    const showTranslationCheckbox = document.getElementById("toggle-translation");
    const feedbackEl = document.getElementById("reader-feedback");
    const vocabListEl = document.getElementById("vocab-list");
    const vocabEmptyEl = document.getElementById("vocab-empty");

    let selectedText = "";

    function showFeedback(message, kind = "success") {
        if (!feedbackEl) return;
        feedbackEl.className = `alert alert-${kind}`;
        feedbackEl.textContent = message;
        feedbackEl.style.display = "block";
    }

    function renderReader() {
        surface.replaceChildren();
        selectedText = "";

        const showTranslation = Boolean(state.show_translation);
        const titleEl = document.createElement("div");
        titleEl.className = "reader-title";
        highlightText(titleEl, state.title || "", state.highlight_words || []);
        surface.appendChild(titleEl);

        if (showTranslation && state.title_translation) {
            const titleTransEl = document.createElement("div");
            titleTransEl.className = "reader-title-translation";
            titleTransEl.textContent = state.title_translation;
            surface.appendChild(titleTransEl);
        }

        const originals = state.paragraphs || [];
        const translations = state.translations || [];
        const paragraphCount = showTranslation
            ? Math.max(originals.length, translations.length)
            : originals.length;

        for (let p = 0; p < paragraphCount; p++) {
            const origSentences = (originals[p] || "") ? originals[p].split(/\r?\n/) : [];
            const transSentences = (translations[p] || "") ? translations[p].split(/\r?\n/) : [];
            const sentenceCount = showTranslation
                ? Math.max(origSentences.length, transSentences.length)
                : origSentences.length;

            for (let s = 0; s < sentenceCount; s++) {
                const pair = document.createElement("div");
                pair.className = showTranslation
                    ? "reader-sentence-pair"
                    : "reader-sentence-pair single-col";

                const origCol = document.createElement("div");
                origCol.className = "reader-column original-column";
                if (p === 0 && s === 0) {
                    const lbl = document.createElement("div");
                    lbl.className = "reader-label";
                    lbl.textContent = "原文";
                    origCol.appendChild(lbl);
                }
                const origSentence = document.createElement("div");
                origSentence.className = "reader-sentence";
                if (origSentences[s] !== undefined) {
                    highlightText(origSentence, origSentences[s], state.highlight_words || []);
                }
                origCol.appendChild(origSentence);
                pair.appendChild(origCol);

                if (showTranslation) {
                    const transCol = document.createElement("div");
                    transCol.className = "reader-column translation-column";
                    if (p === 0 && s === 0) {
                        const lbl = document.createElement("div");
                        lbl.className = "reader-label";
                        lbl.textContent = "日本語訳";
                        transCol.appendChild(lbl);
                    }
                    const transSentence = document.createElement("div");
                    transSentence.className = "reader-sentence";
                    if (transSentences[s] !== undefined) {
                        transSentence.textContent = transSentences[s];
                    }
                    transCol.appendChild(transSentence);
                    pair.appendChild(transCol);
                }

                surface.appendChild(pair);
            }

            if (p < paragraphCount - 1) {
                const spacer = document.createElement("div");
                spacer.className = "reader-paragraph-space";
                surface.appendChild(spacer);
            }
        }

        // Selection bar
        const selectionBar = document.createElement("div");
        selectionBar.className = "selection-bar";

        const selectedBox = document.createElement("div");
        selectedBox.className = "selected-word-box";
        selectedBox.id = "selected-word";
        selectedBox.textContent = "原文から単語をドラッグ選択してください";

        const addBtn = document.createElement("button");
        addBtn.type = "button";
        addBtn.className = "btn btn-primary";
        addBtn.id = "add-word-button";
        addBtn.disabled = true;
        addBtn.textContent = "＋ 未知語に追加";
        addBtn.addEventListener("click", submitSelectedWord);

        const hint = document.createElement("span");
        hint.className = "hint-kbd";
        hint.textContent = "Ctrl + Enter でも登録";

        selectionBar.appendChild(selectedBox);
        selectionBar.appendChild(addBtn);
        selectionBar.appendChild(hint);
        surface.appendChild(selectionBar);
    }

    function createVocabCardElement(item, index) {
        const card = document.createElement("div");
        card.className = "vocab-card";
        card.dataset.pvId = item.passage_vocabulary_id;
        card.innerHTML = `
            <div class="vocab-card-head">
                <span class="vocab-word">${index}. <span class="js-word"></span></span>
                <span class="badge js-pos" style="${item.part_of_speech ? "" : "display:none;"}"></span>
            </div>
            <div class="muted js-reading" style="${item.reading ? "" : "display:none;"}"></div>
            <div class="js-meaning" style="${item.meaning ? "margin-top:0.35rem;" : "display:none;"}"></div>
            <div class="muted js-note" style="${item.note ? "margin-top:0.25rem;" : "display:none;"}"></div>
            <details class="accordion" style="margin-top:0.75rem; margin-bottom:0;">
                <summary>✏️ 編集</summary>
                <form class="js-vocab-edit-form" data-pv-id="${item.passage_vocabulary_id}">
                    <div class="form-group"><label>単語</label><input type="text" name="word" required></div>
                    <div class="form-group"><label>表示形</label><input type="text" name="display_form"></div>
                    <div class="form-group"><label>読み</label><input type="text" name="reading"></div>
                    <div class="form-group"><label>品詞</label><input type="text" name="part_of_speech"></div>
                    <div class="form-group"><label>意味</label><input type="text" name="meaning"></div>
                    <div class="form-group"><label>補足</label><textarea name="note" rows="2"></textarea></div>
                    <button type="submit" class="btn btn-primary btn-sm">変更を保存</button>
                </form>
            </details>
        `;
        syncCardFields(card, item);
        return card;
    }

    function syncCardFields(card, item) {
        card.querySelector(".js-word").textContent = item.word;
        const posEl = card.querySelector(".js-pos");
        posEl.textContent = item.part_of_speech || "";
        posEl.style.display = item.part_of_speech ? "inline-block" : "none";

        const readingEl = card.querySelector(".js-reading");
        readingEl.textContent = item.reading ? `読み：${item.reading}` : "";
        readingEl.style.display = item.reading ? "block" : "none";

        const meaningEl = card.querySelector(".js-meaning");
        meaningEl.textContent = item.meaning ? `意味：${item.meaning}` : "";
        meaningEl.style.display = item.meaning ? "block" : "none";

        const noteEl = card.querySelector(".js-note");
        noteEl.textContent = item.note ? `補足：${item.note}` : "";
        noteEl.style.display = item.note ? "block" : "none";

        const form = card.querySelector(".js-vocab-edit-form");
        if (form) {
            form.elements.word.value = item.word || "";
            form.elements.display_form.value = item.display_form || "";
            form.elements.reading.value = item.reading || "";
            form.elements.part_of_speech.value = item.part_of_speech || "";
            form.elements.meaning.value = item.meaning || "";
            form.elements.note.value = item.note || "";
        }
    }

    async function submitSelectedWord() {
        const word = selectedText.trim();
        if (!word) return;

        const addBtn = document.getElementById("add-word-button");
        if (addBtn) addBtn.disabled = true;

        try {
            const res = await fetch(`/api/reader/${state.passage_id}/add-word/`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCsrfToken(),
                },
                body: JSON.stringify({ word }),
            });
            const data = await res.json();
            if (!res.ok || !data.ok) {
                showFeedback(data.message || "登録できませんでした。", "info");
                return;
            }

            if (data.item && data.item.highlight_term) {
                if (!state.highlight_words.includes(data.item.highlight_term)) {
                    state.highlight_words = [...state.highlight_words, data.item.highlight_term]
                        .sort((a, b) => b.length - a.length);
                }
            }
            renderReader();

            if (vocabEmptyEl) vocabEmptyEl.style.display = "none";
            if (vocabListEl && data.item) {
                const index = vocabListEl.querySelectorAll(".vocab-card").length + 1;
                const card = createVocabCardElement(data.item, index);
                vocabListEl.appendChild(card);
            }
            showFeedback(data.message, "success");
        } catch (err) {
            showFeedback(`通信エラー: ${err}`, "error");
        }
    }

    // Mouse text selection inside title or original column
    document.addEventListener("mouseup", () => {
        const selection = window.getSelection();
        if (!selection) return;
        const text = selection.toString().trim();
        if (!text) return;

        const anchor = selection.anchorNode;
        if (!anchor) return;
        const parent = anchor.nodeType === Node.TEXT_NODE ? anchor.parentElement : anchor;
        if (!parent) return;

        if (!parent.closest(".reader-title") && !parent.closest(".original-column")) {
            return;
        }

        selectedText = text;
        const display = document.getElementById("selected-word");
        const button = document.getElementById("add-word-button");
        if (display && button) {
            display.textContent = selectedText;
            button.disabled = false;
        }
    });

    // Ctrl+Enter shortcut to add selected word
    document.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
            const activeTag = document.activeElement ? document.activeElement.tagName : "";
            if (activeTag === "INPUT" || activeTag === "TEXTAREA") return;
            if (!selectedText.trim()) return;
            event.preventDefault();
            submitSelectedWord();
        }
    });

    // Translation toggle
    if (showTranslationCheckbox) {
        showTranslationCheckbox.addEventListener("change", () => {
            state.show_translation = showTranslationCheckbox.checked;
            const url = new URL(window.location.href);
            if (state.show_translation) {
                url.searchParams.set("show_translation", "1");
            } else {
                url.searchParams.delete("show_translation");
            }
            window.history.replaceState({}, "", url.toString());
            renderReader();
        });
    }

    // Delegated vocab edit submit
    if (vocabListEl) {
        vocabListEl.addEventListener("submit", async (event) => {
            const form = event.target.closest(".js-vocab-edit-form");
            if (!form) return;
            event.preventDefault();

            const pvId = form.dataset.pvId;
            const payload = {
                word: form.elements.word.value,
                display_form: form.elements.display_form.value,
                reading: form.elements.reading.value,
                part_of_speech: form.elements.part_of_speech.value,
                meaning: form.elements.meaning.value,
                note: form.elements.note.value,
            };

            try {
                const res = await fetch(`/api/reader/vocab/${pvId}/update/`, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken(),
                    },
                    body: JSON.stringify(payload),
                });
                const data = await res.json();
                if (!res.ok || !data.ok) {
                    showFeedback(data.message || "保存に失敗しました。", "error");
                    return;
                }

                const card = form.closest(".vocab-card");
                if (card && data.item) {
                    syncCardFields(card, data.item);
                    const details = form.closest("details");
                    if (details) details.open = false;
                }

                // Recompute highlight words from all cards
                const terms = [];
                vocabListEl.querySelectorAll(".vocab-card").forEach((c) => {
                    const f = c.querySelector(".js-vocab-edit-form");
                    if (f) {
                        const term = (f.elements.display_form.value || "").trim() ||
                            (f.elements.word.value || "").trim();
                        if (term) terms.push(term);
                    }
                });
                state.highlight_words = [...new Set(terms)].sort((a, b) => b.length - a.length);
                renderReader();
                showFeedback(data.message, "success");
            } catch (err) {
                showFeedback(`通信エラー: ${err}`, "error");
            }
        });
    }

    renderReader();
});
