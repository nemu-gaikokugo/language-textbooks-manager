from django.db import transaction
from django.db.models import Max

from textbooks.models import (
    AnkiNote,
    PassageVocabulary,
    Vocabulary,
    VocabularyMeaning,
)


def ensure_anki_note(vocabulary_meaning):
    """語義に対応するAnki NoteIDを確保する。"""
    with transaction.atomic():
        existing = AnkiNote.objects.filter(
            vocabulary_meaning=vocabulary_meaning
        ).first()
        if existing:
            return existing

        anki_note = AnkiNote.objects.create(
            vocabulary_meaning=vocabulary_meaning,
            note_id="",
        )
        anki_note.note_id = f"LTM-{anki_note.id:08d}"
        anki_note.save(update_fields=["note_id"])
        return anki_note


def get_or_create_vocabulary_meaning(vocabulary, meaning, part_of_speech=None):
    """単語と語義の組み合わせを取得・作成し、NoteIDを確保する。"""
    cleaned_meaning = (meaning or "").strip()
    if not cleaned_meaning:
        return None

    pos = (part_of_speech or "").strip()

    with transaction.atomic():
        obj, _ = VocabularyMeaning.objects.get_or_create(
            vocabulary=vocabulary,
            meaning=cleaned_meaning,
            part_of_speech=pos,
        )
        ensure_anki_note(obj)
        return obj


def _next_sort_order(passage):
    current_max = (
        PassageVocabulary.objects.filter(passage=passage)
        .aggregate(m=Max("sort_order"))["m"]
    )
    return (current_max or 0) + 1


def add_unknown_word_to_passage(passage, word):
    """リーダー画面で選択した未知語をDBに登録し文章へ紐付ける。"""
    cleaned_word = (word or "").strip()
    if not cleaned_word:
        return False, "単語が空です。", None

    language_code = passage.chapter.book.language_code

    with transaction.atomic():
        vocab, _ = Vocabulary.objects.get_or_create(
            language_code=language_code,
            word=cleaned_word,
            defaults={"reading": None},
        )

        existing_link = PassageVocabulary.objects.filter(
            passage=passage,
            vocabulary=vocab,
        ).first()
        if existing_link:
            return False, f"「{cleaned_word}」は既にこの文章に登録されています。", existing_link

        pv = PassageVocabulary.objects.create(
            passage=passage,
            vocabulary=vocab,
            vocabulary_meaning=None,
            display_form=cleaned_word,
            note=None,
            sort_order=_next_sort_order(passage),
        )
        return True, f"「{cleaned_word}」を未知語一覧に追加しました。", pv


def update_passage_vocabulary_entry(
    pv,
    word_text,
    display_form="",
    reading="",
    part_of_speech="",
    meaning_text="",
    note="",
):
    """文章に紐付いた単語・語義・補足情報を更新する。

    綴りが変更された場合は、他文章との共有や既存単語との重複を考慮して
    Vocabularyとの紐付けを切り替える（単独利用かつ未登録語の場合はそのまま改名しNoteIDを維持する）。
    """
    cleaned_word = (word_text or "").strip()
    if not cleaned_word:
        raise ValueError("単語を入力してください。")

    cleaned_reading = (reading or "").strip()
    cleaned_pos = (part_of_speech or "").strip()
    cleaned_meaning = (meaning_text or "").strip()
    cleaned_display = (display_form or "").strip()
    cleaned_note = (note or "").strip()

    with transaction.atomic():
        old_vocab = pv.vocabulary
        word_changed = cleaned_word != old_vocab.word

        if not word_changed:
            old_vocab.reading = cleaned_reading
            old_vocab.save(update_fields=["reading"])
            target_vocab = old_vocab
        else:
            existing_target = Vocabulary.objects.filter(
                language_code=old_vocab.language_code,
                word=cleaned_word,
            ).first()

            if existing_target is not None:
                already_linked = (
                    PassageVocabulary.objects.filter(
                        passage=pv.passage,
                        vocabulary=existing_target,
                    )
                    .exclude(id=pv.id)
                    .exists()
                )
                if already_linked:
                    raise ValueError(f"「{cleaned_word}」は既にこの文章に登録されています。")

                target_vocab = existing_target
                if not (target_vocab.reading or "").strip() and cleaned_reading:
                    target_vocab.reading = cleaned_reading
                    target_vocab.save(update_fields=["reading"])
            else:
                is_shared = (
                    PassageVocabulary.objects.filter(vocabulary=old_vocab)
                    .exclude(id=pv.id)
                    .exists()
                )
                if is_shared:
                    target_vocab = Vocabulary.objects.create(
                        language_code=old_vocab.language_code,
                        word=cleaned_word,
                        reading=cleaned_reading,
                    )
                else:
                    old_vocab.word = cleaned_word
                    old_vocab.reading = cleaned_reading
                    old_vocab.save(update_fields=["word", "reading"])
                    target_vocab = old_vocab

        target_meaning = None
        current_meaning = pv.vocabulary_meaning
        if (
            target_vocab.id == old_vocab.id
            and current_meaning is not None
            and cleaned_meaning == current_meaning.meaning.strip()
        ):
            duplicate = (
                VocabularyMeaning.objects.filter(
                    vocabulary=target_vocab,
                    meaning=cleaned_meaning,
                    part_of_speech=cleaned_pos,
                )
                .exclude(id=current_meaning.id)
                .first()
            )
            if duplicate:
                target_meaning = duplicate
            else:
                current_meaning.part_of_speech = cleaned_pos
                current_meaning.save(update_fields=["part_of_speech"])
                target_meaning = current_meaning

        if target_meaning is None:
            target_meaning = get_or_create_vocabulary_meaning(
                target_vocab,
                cleaned_meaning,
                cleaned_pos,
            )

        pv.vocabulary = target_vocab
        pv.display_form = cleaned_display
        pv.vocabulary_meaning = target_meaning
        pv.note = cleaned_note
        pv.save(
            update_fields=[
                "vocabulary",
                "display_form",
                "vocabulary_meaning",
                "note",
            ]
        )

        # 旧単語が他文章からも語義からも参照されなくなった不要データなら整理する
        if (
            old_vocab.id != target_vocab.id
            and not old_vocab.passage_vocabularies.exists()
            and not old_vocab.meanings.exists()
        ):
            old_vocab.delete()

        return pv
