from django.db import models
from django.utils import timezone


class Book(models.Model):
    """参考書・教材マスター"""

    title = models.TextField("参考書名")
    author = models.TextField("著者", null=True, blank=True)
    language_code = models.TextField("対象言語コード")
    description = models.TextField("説明", null=True, blank=True)

    class Meta:
        db_table = "books"
        ordering = ["id"]
        verbose_name = "参考書"
        verbose_name_plural = "参考書"

    def __str__(self):
        return f"{self.title} ({self.language_code})"


class Chapter(models.Model):
    """章"""

    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="chapters",
        db_column="book_id",
        verbose_name="参考書",
    )
    chapter_number = models.IntegerField("章番号")
    title = models.TextField("章タイトル", null=True, blank=True)
    sort_order = models.IntegerField("表示順", default=0)

    class Meta:
        db_table = "chapters"
        ordering = ["sort_order", "chapter_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["book", "chapter_number"],
                name="uq_chapters_book_number",
            ),
        ]
        indexes = [
            models.Index(fields=["book"], name="idx_chapters_book"),
        ]
        verbose_name = "章"
        verbose_name_plural = "章"

    def __str__(self):
        suffix = f"：{self.title}" if self.title else ""
        return f"第{self.chapter_number}章{suffix}"


class Passage(models.Model):
    """読解文章"""

    chapter = models.ForeignKey(
        Chapter,
        on_delete=models.CASCADE,
        related_name="passages",
        db_column="chapter_id",
        verbose_name="章",
    )
    passage_number = models.IntegerField("文章番号")
    title = models.TextField("タイトル", null=True, blank=True)
    body = models.TextField("読解本文")
    sort_order = models.IntegerField("表示順", default=0)

    class Meta:
        db_table = "passages"
        ordering = ["sort_order", "passage_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["chapter", "passage_number"],
                name="uq_passages_chapter_number",
            ),
        ]
        indexes = [
            models.Index(fields=["chapter"], name="idx_passages_chapter"),
        ]
        verbose_name = "読解文章"
        verbose_name_plural = "読解文章"

    def __str__(self):
        title_part = f"：{self.title}" if self.title else ""
        return f"No.{self.passage_number}{title_part}"


class Translation(models.Model):
    """訳文"""

    passage = models.ForeignKey(
        Passage,
        on_delete=models.CASCADE,
        related_name="translations",
        db_column="passage_id",
        verbose_name="読解文章",
    )
    language_code = models.TextField("訳文言語コード")
    translation_text = models.TextField("日本語訳")
    title_translation_text = models.TextField("タイトル訳", null=True, blank=True)

    class Meta:
        db_table = "translations"
        constraints = [
            models.UniqueConstraint(
                fields=["passage", "language_code"],
                name="uq_translations_passage_lang",
            ),
        ]
        verbose_name = "訳文"
        verbose_name_plural = "訳文"

    def __str__(self):
        return f"{self.passage} ({self.language_code})"


class Vocabulary(models.Model):
    """単語マスター"""

    language_code = models.TextField("言語コード")
    word = models.TextField("見出し語")
    reading = models.TextField("読み・発音", null=True, blank=True)

    class Meta:
        db_table = "vocabulary"
        ordering = ["word", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["language_code", "word"],
                name="uq_vocabulary_lang_word",
            ),
        ]
        verbose_name = "単語"
        verbose_name_plural = "単語"

    def __str__(self):
        return f"{self.word} ({self.language_code})"


class VocabularyMeaning(models.Model):
    """単語ごとの語義"""

    vocabulary = models.ForeignKey(
        Vocabulary,
        on_delete=models.CASCADE,
        related_name="meanings",
        db_column="vocabulary_id",
        verbose_name="単語",
    )
    meaning = models.TextField("意味")
    part_of_speech = models.TextField("品詞", default="", blank=True)
    created_at = models.DateTimeField("作成日時", default=timezone.now)

    class Meta:
        db_table = "vocabulary_meanings"
        constraints = [
            models.UniqueConstraint(
                fields=["vocabulary", "meaning", "part_of_speech"],
                name="uq_vocabulary_meanings_unique",
            ),
        ]
        verbose_name = "語義"
        verbose_name_plural = "語義"

    def __str__(self):
        pos = f" [{self.part_of_speech}]" if self.part_of_speech else ""
        return f"{self.vocabulary.word}: {self.meaning}{pos}"


class AnkiNote(models.Model):
    """AnkiノートID管理（語義1件につきAnkiノート1件）"""

    vocabulary_meaning = models.OneToOneField(
        VocabularyMeaning,
        on_delete=models.CASCADE,
        related_name="anki_note",
        db_column="vocabulary_meaning_id",
        verbose_name="語義",
    )
    note_id = models.TextField("Anki NoteID", unique=True)
    created_at = models.DateTimeField("作成日時", default=timezone.now)

    class Meta:
        db_table = "anki_notes"
        verbose_name = "Ankiノート"
        verbose_name_plural = "Ankiノート"

    def __str__(self):
        return self.note_id


class PassageVocabulary(models.Model):
    """文章と単語の関連付け"""

    passage = models.ForeignKey(
        Passage,
        on_delete=models.CASCADE,
        related_name="passage_vocabularies",
        db_column="passage_id",
        verbose_name="読解文章",
    )
    vocabulary = models.ForeignKey(
        Vocabulary,
        on_delete=models.PROTECT,
        related_name="passage_vocabularies",
        db_column="vocabulary_id",
        verbose_name="単語",
    )
    vocabulary_meaning = models.ForeignKey(
        VocabularyMeaning,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="passage_vocabularies",
        db_column="vocabulary_meaning_id",
        verbose_name="語義",
    )
    display_form = models.TextField("本文中の表記", null=True, blank=True)
    note = models.TextField("補足", null=True, blank=True)
    sort_order = models.IntegerField("表示順", default=0)

    class Meta:
        db_table = "passage_vocabulary"
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["passage", "vocabulary"],
                name="uq_passage_vocabulary_passage_word",
            ),
        ]
        indexes = [
            models.Index(fields=["passage"], name="idx_passage_vocabulary_passage"),
            models.Index(fields=["vocabulary"], name="idx_passage_vocabulary_word"),
            models.Index(fields=["vocabulary_meaning"], name="idx_passage_vocabulary_meaning"),
        ]
        verbose_name = "文章新出単語"
        verbose_name_plural = "文章新出単語"

    def __str__(self):
        return f"{self.passage} - {self.vocabulary.word}"
