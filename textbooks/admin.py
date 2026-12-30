from django.contrib import admin

from .models import (
    AnkiNote,
    Book,
    Chapter,
    Passage,
    PassageVocabulary,
    Translation,
    Vocabulary,
    VocabularyMeaning,
)


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "language_code", "author")
    search_fields = ("title", "author", "language_code")


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = ("id", "book", "chapter_number", "title", "sort_order")
    list_filter = ("book",)
    search_fields = ("title",)


@admin.register(Passage)
class PassageAdmin(admin.ModelAdmin):
    list_display = ("id", "chapter", "passage_number", "title", "sort_order")
    list_filter = ("chapter__book",)
    search_fields = ("title", "body")


@admin.register(Translation)
class TranslationAdmin(admin.ModelAdmin):
    list_display = ("id", "passage", "language_code", "title_translation_text")
    list_filter = ("language_code",)
    search_fields = ("translation_text", "title_translation_text")


@admin.register(Vocabulary)
class VocabularyAdmin(admin.ModelAdmin):
    list_display = ("id", "word", "language_code", "reading")
    list_filter = ("language_code",)
    search_fields = ("word", "reading")


@admin.register(VocabularyMeaning)
class VocabularyMeaningAdmin(admin.ModelAdmin):
    list_display = ("id", "vocabulary", "meaning", "part_of_speech", "created_at")
    list_filter = ("vocabulary__language_code",)
    search_fields = ("vocabulary__word", "meaning", "part_of_speech")


@admin.register(AnkiNote)
class AnkiNoteAdmin(admin.ModelAdmin):
    list_display = ("id", "note_id", "vocabulary_meaning", "created_at")
    search_fields = ("note_id", "vocabulary_meaning__vocabulary__word")


@admin.register(PassageVocabulary)
class PassageVocabularyAdmin(admin.ModelAdmin):
    list_display = ("id", "passage", "vocabulary", "display_form", "vocabulary_meaning", "sort_order")
    list_filter = ("passage__chapter__book",)
    search_fields = ("vocabulary__word", "display_form", "note")
