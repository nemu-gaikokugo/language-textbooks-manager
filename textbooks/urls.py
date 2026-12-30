from django.urls import path

from . import views

app_name = "textbooks"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("export-anki/", views.export_anki_action, name="export_anki"),
    path("books/", views.book_management, name="book_management"),
    path("passages/", views.passage_management, name="passage_management"),
    path("vocabulary/", views.vocabulary_management, name="vocabulary_management"),
    path("search/", views.search_view, name="search"),
    path("reader/", views.reader_view, name="reader"),
    path("translation/", views.translation_view, name="translation"),
    # JSON APIs
    path(
        "api/reader/<int:passage_id>/add-word/",
        views.api_reader_add_word,
        name="api_reader_add_word",
    ),
    path(
        "api/reader/vocab/<int:pv_id>/update/",
        views.api_reader_update_vocab,
        name="api_reader_update_vocab",
    ),
    path(
        "api/translation/<int:passage_id>/generate/",
        views.api_generate_translation,
        name="api_generate_translation",
    ),
]
