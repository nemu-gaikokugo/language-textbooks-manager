import json
from urllib.parse import urlencode

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import BookForm, ChapterForm, PassageEditorForm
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
from .services.anki_export import export_anki_books
from .services.text_processing import split_paragraphs
from .services.translator import translate_passage_by_paragraphs
from .services.vocabulary import (
    add_unknown_word_to_passage,
    get_or_create_vocabulary_meaning,
    update_passage_vocabulary_entry,
)


def _redirect_with_params(view_name, **params):
    clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
    url = reverse(view_name)
    if clean_params:
        url = f"{url}?{urlencode(clean_params)}"
    return redirect(url)


def _parse_int(value):
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _resolve_hierarchy(request, require_passage=False):
    """GET/POSTパラメータから参考書・章・文章の選択状態を解決する。"""
    source = request.POST if request.method == "POST" else request.GET
    books = list(Book.objects.order_by("id"))

    selected_book = None
    book_id = _parse_int(source.get("book"))
    if book_id is not None:
        selected_book = next((b for b in books if b.id == book_id), None)
    if selected_book is None and books:
        selected_book = books[0]

    chapters = (
        list(
            Chapter.objects.filter(book=selected_book).order_by(
                "sort_order", "chapter_number", "id"
            )
        )
        if selected_book
        else []
    )

    selected_chapter = None
    chapter_id = _parse_int(source.get("chapter"))
    if chapter_id is not None:
        selected_chapter = next((c for c in chapters if c.id == chapter_id), None)
    if selected_chapter is None and chapters:
        selected_chapter = chapters[0]

    passages = (
        list(
            Passage.objects.filter(chapter=selected_chapter).order_by(
                "sort_order", "passage_number", "id"
            )
        )
        if selected_chapter
        else []
    )

    selected_passage = None
    passage_id = _parse_int(source.get("passage"))
    if passage_id is not None:
        selected_passage = next((p for p in passages if p.id == passage_id), None)
    if selected_passage is None and require_passage and passages:
        selected_passage = passages[0]

    return {
        "books": books,
        "selected_book": selected_book,
        "chapters": chapters,
        "selected_chapter": selected_chapter,
        "passages": passages,
        "selected_passage": selected_passage,
    }


def _save_passage_translation(passage, translation_text, title_translation):
    if translation_text or title_translation:
        Translation.objects.update_or_create(
            passage=passage,
            language_code="ja",
            defaults={
                "translation_text": translation_text,
                "title_translation_text": title_translation or None,
            },
        )
    else:
        Translation.objects.filter(passage=passage, language_code="ja").delete()


# ==========================================
# ダッシュボード & Ankiエクスポート
# ==========================================


def dashboard(request):
    books = Book.objects.annotate(chapter_count=Count("chapters", distinct=True)).order_by("id")
    stats = {
        "books": Book.objects.count(),
        "chapters": Chapter.objects.count(),
        "passages": Passage.objects.count(),
        "translations": Translation.objects.count(),
        "vocabulary": Vocabulary.objects.count(),
        "meanings": VocabularyMeaning.objects.count(),
        "anki_notes": AnkiNote.objects.count(),
    }
    recent_passages = (
        Passage.objects.select_related("chapter", "chapter__book")
        .order_by("-id")[:5]
    )
    return render(
        request,
        "textbooks/dashboard.html",
        {
            "active_nav": "dashboard",
            "stats": stats,
            "books": books,
            "recent_passages": recent_passages,
        },
    )


@require_POST
def export_anki_action(request):
    book_id = _parse_int(request.POST.get("book"))
    include_header = request.POST.get("include_header") == "1"
    results = export_anki_books(book_id=book_id, include_header=include_header)
    written = [r for r in results if r["count"] > 0]
    total_rows = sum(r["count"] for r in written)
    if written:
        files_desc = " / ".join(
            f"{r['book'].title} ({r['count']}件)" for r in written
        )
        messages.success(
            request,
            f"Anki用CSVを{len(written)}ファイル（計{total_rows}件）出力しました: {files_desc}",
        )
    else:
        messages.warning(request, "出力対象の語彙がありませんでした。")
    return redirect("textbooks:dashboard")


# ==========================================
# 参考書・章管理
# ==========================================


def book_management(request):
    books = list(
        Book.objects.annotate(chapter_count=Count("chapters", distinct=True)).order_by("id")
    )
    selected_book_id = _parse_int(
        request.POST.get("selected_book") or request.GET.get("book")
    )
    selected_book = next((b for b in books if b.id == selected_book_id), None)
    if selected_book is None and books:
        selected_book = books[0]

    new_book_form = BookForm(prefix="new_book")
    new_chapter_form = ChapterForm(prefix="new_chapter", initial={"chapter_number": 1, "sort_order": 1})

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create_book":
            new_book_form = BookForm(request.POST, prefix="new_book")
            if new_book_form.is_valid():
                created = new_book_form.save()
                messages.success(request, f"参考書「{created.title}」を登録しました。")
                return _redirect_with_params("textbooks:book_management", book=created.id)
            messages.error(request, "参考書の入力内容を確認してください。")

        elif action == "update_book":
            book = get_object_or_404(Book, id=request.POST.get("book_id"))
            form = BookForm(request.POST, instance=book)
            if form.is_valid():
                form.save()
                messages.success(request, f"参考書「{book.title}」を更新しました。")
                return _redirect_with_params("textbooks:book_management", book=book.id)
            messages.error(request, "参考書名と言語コードは必須です。")

        elif action == "delete_book":
            book = get_object_or_404(Book, id=request.POST.get("book_id"))
            title = book.title
            book.delete()
            messages.success(request, f"参考書「{title}」を削除しました。")
            return redirect("textbooks:book_management")

        elif action == "create_chapter":
            book = get_object_or_404(Book, id=request.POST.get("book_id"))
            new_chapter_form = ChapterForm(request.POST, prefix="new_chapter")
            if new_chapter_form.is_valid():
                try:
                    chapter = new_chapter_form.save(commit=False)
                    chapter.book = book
                    chapter.save()
                    messages.success(request, f"{chapter} を登録しました。")
                    return _redirect_with_params("textbooks:book_management", book=book.id)
                except IntegrityError:
                    messages.error(request, "同じ章番号が既に登録されています。")
            else:
                messages.error(request, "章の入力内容を確認してください。")

        elif action == "update_chapter":
            chapter = get_object_or_404(Chapter, id=request.POST.get("chapter_id"))
            form = ChapterForm(request.POST, instance=chapter)
            if form.is_valid():
                try:
                    form.save()
                    messages.success(request, f"{chapter} を更新しました。")
                    return _redirect_with_params("textbooks:book_management", book=chapter.book_id)
                except IntegrityError:
                    messages.error(request, "同じ章番号が既に存在するため更新できませんでした。")
            else:
                messages.error(request, "章の入力内容を確認してください。")

        elif action == "delete_chapter":
            chapter = get_object_or_404(Chapter, id=request.POST.get("chapter_id"))
            book_id = chapter.book_id
            label = str(chapter)
            chapter.delete()
            messages.success(request, f"{label} を削除しました。")
            return _redirect_with_params("textbooks:book_management", book=book_id)

    chapters = (
        list(
            Chapter.objects.filter(book=selected_book).order_by(
                "sort_order", "chapter_number", "id"
            )
        )
        if selected_book
        else []
    )
    if chapters and request.method != "POST":
        next_num = max(c.chapter_number for c in chapters) + 1
        new_chapter_form = ChapterForm(
            prefix="new_chapter",
            initial={"chapter_number": next_num, "sort_order": next_num},
        )

    return render(
        request,
        "textbooks/book_management.html",
        {
            "active_nav": "books",
            "books": books,
            "selected_book": selected_book,
            "chapters": chapters,
            "new_book_form": new_book_form,
            "new_chapter_form": new_chapter_form,
        },
    )


# ==========================================
# 読解文章管理
# ==========================================


def passage_management(request):
    ctx = _resolve_hierarchy(request, require_passage=False)
    selected_book = ctx["selected_book"]
    selected_chapter = ctx["selected_chapter"]
    passages = ctx["passages"]
    selected_passage = ctx["selected_passage"]

    active_tab = request.POST.get("tab") or request.GET.get("tab") or (
        "edit" if selected_passage else "create"
    )

    new_form = PassageEditorForm(
        prefix="new",
        initial={"passage_number": len(passages) + 1},
    )
    edit_form = None
    if selected_passage:
        trans = Translation.objects.filter(
            passage=selected_passage, language_code="ja"
        ).first()
        edit_form = PassageEditorForm(
            prefix="edit",
            initial={
                "passage_number": selected_passage.passage_number,
                "title": selected_passage.title or "",
                "title_translation": (trans.title_translation_text or "") if trans else "",
                "body": selected_passage.body,
                "translation_text": trans.translation_text if trans else "",
            },
        )

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create_passage" and selected_chapter:
            active_tab = "create"
            new_form = PassageEditorForm(request.POST, prefix="new")
            if new_form.is_valid():
                data = new_form.cleaned_data
                try:
                    with transaction.atomic():
                        passage = Passage.objects.create(
                            chapter=selected_chapter,
                            passage_number=data["passage_number"],
                            title=data["title"],
                            body=data["body"],
                            sort_order=data["passage_number"],
                        )
                        _save_passage_translation(
                            passage,
                            data["translation_text"],
                            data["title_translation"],
                        )
                    messages.success(request, "文章を登録しました。")
                    return _redirect_with_params(
                        "textbooks:passage_management",
                        book=selected_book.id,
                        chapter=selected_chapter.id,
                        tab="create",
                    )
                except IntegrityError:
                    messages.error(request, "同じ文章番号が既に登録されています。")
            else:
                messages.error(request, "入力内容を確認してください。")

        elif action == "update_passage" and selected_passage:
            active_tab = "edit"
            edit_form = PassageEditorForm(request.POST, prefix="edit")
            if edit_form.is_valid():
                data = edit_form.cleaned_data
                try:
                    with transaction.atomic():
                        selected_passage.passage_number = data["passage_number"]
                        selected_passage.title = data["title"]
                        selected_passage.body = data["body"]
                        selected_passage.sort_order = data["passage_number"]
                        selected_passage.save()
                        _save_passage_translation(
                            selected_passage,
                            data["translation_text"],
                            data["title_translation"],
                        )
                    messages.success(request, "文章を更新しました。")
                    return _redirect_with_params(
                        "textbooks:passage_management",
                        book=selected_book.id,
                        chapter=selected_chapter.id,
                        passage=selected_passage.id,
                        tab="edit",
                    )
                except IntegrityError:
                    messages.error(request, "同じ文章番号が既に存在するため更新できませんでした。")
            else:
                messages.error(request, "入力内容を確認してください。")

        elif action == "delete_passage" and selected_passage:
            selected_passage.delete()
            messages.success(request, "文章を削除しました。")
            return _redirect_with_params(
                "textbooks:passage_management",
                book=selected_book.id,
                chapter=selected_chapter.id,
                tab="create",
            )

    return render(
        request,
        "textbooks/passage_management.html",
        {
            "active_nav": "passages",
            **ctx,
            "active_tab": active_tab,
            "new_form": new_form,
            "edit_form": edit_form,
        },
    )


# ==========================================
# 新出単語管理
# ==========================================


def vocabulary_management(request):
    ctx = _resolve_hierarchy(request, require_passage=True)
    selected_book = ctx["selected_book"]
    selected_chapter = ctx["selected_chapter"]
    selected_passage = ctx["selected_passage"]

    linked_words = []
    existing_words = []
    if selected_passage and selected_book:
        linked_words = list(
            PassageVocabulary.objects.filter(passage=selected_passage)
            .select_related("vocabulary", "vocabulary_meaning")
            .order_by("sort_order", "id")
        )
        existing_words = list(
            Vocabulary.objects.filter(language_code=selected_book.language_code).order_by("word")
        )

    if request.method == "POST" and selected_passage and selected_book:
        action = request.POST.get("action")

        if action == "unlink_word":
            link = get_object_or_404(
                PassageVocabulary,
                id=request.POST.get("link_id"),
                passage=selected_passage,
            )
            link.delete()
            messages.success(request, "紐付けを解除しました。")
            return _redirect_with_params(
                "textbooks:vocabulary_management",
                book=selected_book.id,
                chapter=selected_chapter.id,
                passage=selected_passage.id,
            )

        elif action == "link_existing":
            vocab = get_object_or_404(Vocabulary, id=request.POST.get("vocabulary_id"))
            display_form = (request.POST.get("display_form") or "").strip()
            meaning = (request.POST.get("meaning") or "").strip()
            part_of_speech = (request.POST.get("part_of_speech") or "").strip()
            note = (request.POST.get("note") or "").strip()
            sort_order = _parse_int(request.POST.get("sort_order")) or (len(linked_words) + 1)

            try:
                with transaction.atomic():
                    meaning_obj = get_or_create_vocabulary_meaning(
                        vocab, meaning, part_of_speech
                    )
                    PassageVocabulary.objects.create(
                        passage=selected_passage,
                        vocabulary=vocab,
                        vocabulary_meaning=meaning_obj,
                        display_form=display_form,
                        note=note,
                        sort_order=sort_order,
                    )
                messages.success(request, "単語を紐付けました。")
                return _redirect_with_params(
                    "textbooks:vocabulary_management",
                    book=selected_book.id,
                    chapter=selected_chapter.id,
                    passage=selected_passage.id,
                )
            except IntegrityError:
                messages.error(request, "この単語は既にこの文章に登録されています。")

        elif action == "create_and_link":
            new_word = (request.POST.get("word") or "").strip()
            new_reading = (request.POST.get("reading") or "").strip()
            new_pos = (request.POST.get("part_of_speech") or "").strip()
            display_form = (request.POST.get("display_form") or "").strip()
            meaning = (request.POST.get("meaning") or "").strip()
            note = (request.POST.get("note") or "").strip()
            sort_order = _parse_int(request.POST.get("sort_order")) or (len(linked_words) + 1)

            if not new_word:
                messages.error(request, "見出し語を入力してください。")
            else:
                try:
                    with transaction.atomic():
                        vocab, created = Vocabulary.objects.get_or_create(
                            language_code=selected_book.language_code,
                            word=new_word,
                            defaults={"reading": new_reading},
                        )
                        if not created and not (vocab.reading or "").strip() and new_reading:
                            vocab.reading = new_reading
                            vocab.save(update_fields=["reading"])

                        meaning_obj = get_or_create_vocabulary_meaning(
                            vocab, meaning, new_pos
                        )
                        PassageVocabulary.objects.create(
                            passage=selected_passage,
                            vocabulary=vocab,
                            vocabulary_meaning=meaning_obj,
                            display_form=display_form,
                            note=note,
                            sort_order=sort_order,
                        )
                    messages.success(request, "単語を登録・紐付けしました。")
                    return _redirect_with_params(
                        "textbooks:vocabulary_management",
                        book=selected_book.id,
                        chapter=selected_chapter.id,
                        passage=selected_passage.id,
                    )
                except IntegrityError:
                    messages.error(request, "この単語は既にこの文章に登録されています。")

    return render(
        request,
        "textbooks/vocabulary_management.html",
        {
            "active_nav": "vocabulary",
            **ctx,
            "linked_words": linked_words,
            "existing_words": existing_words,
            "next_sort_order": len(linked_words) + 1,
        },
    )


# ==========================================
# 教材検索
# ==========================================


def search_view(request):
    books = list(Book.objects.order_by("title", "id"))
    book_id = _parse_int(request.GET.get("book"))
    chapter_id = _parse_int(request.GET.get("chapter"))
    search_type = request.GET.get("target") or "all"
    keyword = (request.GET.get("q") or "").strip()

    chapters_qs = Chapter.objects.select_related("book").order_by(
        "book__title", "sort_order", "chapter_number"
    )
    if book_id is not None:
        chapters_qs = chapters_qs.filter(book_id=book_id)
    chapters = list(chapters_qs)

    body_results = []
    translation_results = []
    vocab_results = []
    searched = "q" in request.GET

    if searched:
        if not keyword:
            messages.warning(request, "検索キーワードを入力してください。")
        else:
            scope_q = Q()
            if book_id is not None:
                scope_q &= Q(chapter__book_id=book_id)
            if chapter_id is not None:
                scope_q &= Q(chapter_id=chapter_id)

            if search_type in ("all", "body"):
                passages = (
                    Passage.objects.filter(scope_q, body__icontains=keyword)
                    .select_related("chapter", "chapter__book")
                    .prefetch_related("translations", "passage_vocabularies__vocabulary", "passage_vocabularies__vocabulary_meaning")
                    .order_by("chapter__book__title", "chapter__chapter_number", "sort_order")
                )
                body_results = [_build_search_passage_card(p) for p in passages]

            if search_type in ("all", "translation"):
                trans_scope_q = Q()
                if book_id is not None:
                    trans_scope_q &= Q(passage__chapter__book_id=book_id)
                if chapter_id is not None:
                    trans_scope_q &= Q(passage__chapter_id=chapter_id)

                translations = (
                    Translation.objects.filter(trans_scope_q, translation_text__icontains=keyword)
                    .select_related("passage", "passage__chapter", "passage__chapter__book")
                    .order_by(
                        "passage__chapter__book__title",
                        "passage__chapter__chapter_number",
                        "passage__sort_order",
                    )
                )
                translation_results = [
                    _build_search_passage_card(t.passage) for t in translations
                ]

            if search_type in ("all", "vocabulary"):
                vocab_scope_q = Q()
                if book_id is not None:
                    vocab_scope_q &= Q(passage__chapter__book_id=book_id)
                if chapter_id is not None:
                    vocab_scope_q &= Q(passage__chapter_id=chapter_id)

                vocab_results = list(
                    PassageVocabulary.objects.filter(
                        vocab_scope_q
                        & (
                            Q(vocabulary__word__icontains=keyword)
                            | Q(display_form__icontains=keyword)
                            | Q(vocabulary_meaning__meaning__icontains=keyword)
                        )
                    )
                    .select_related(
                        "vocabulary",
                        "vocabulary_meaning",
                        "passage",
                        "passage__chapter",
                        "passage__chapter__book",
                    )
                    .order_by(
                        "passage__chapter__book__title",
                        "passage__chapter__chapter_number",
                        "passage__sort_order",
                        "sort_order",
                    )
                )

    total_count = len(body_results) + len(translation_results) + len(vocab_results)

    return render(
        request,
        "textbooks/search.html",
        {
            "active_nav": "search",
            "books": books,
            "chapters": chapters,
            "selected_book_id": book_id,
            "selected_chapter_id": chapter_id,
            "search_type": search_type,
            "keyword": keyword,
            "searched": searched,
            "total_count": total_count,
            "body_results": body_results,
            "translation_results": translation_results,
            "vocab_results": vocab_results,
        },
    )


def _build_search_passage_card(passage):
    ja_trans = Translation.objects.filter(passage=passage, language_code="ja").first()
    words = (
        PassageVocabulary.objects.filter(passage=passage)
        .select_related("vocabulary", "vocabulary_meaning")
        .order_by("sort_order", "id")
    )
    return {
        "passage": passage,
        "translation": ja_trans,
        "words": list(words),
    }


# ==========================================
# 読解リーダー & API
# ==========================================


def _serialize_passage_vocab(pv):
    meaning_obj = pv.vocabulary_meaning
    return {
        "passage_vocabulary_id": pv.id,
        "vocabulary_id": pv.vocabulary_id,
        "word": pv.vocabulary.word,
        "reading": pv.vocabulary.reading or "",
        "display_form": pv.display_form or "",
        "highlight_term": (pv.display_form or "").strip() or pv.vocabulary.word,
        "part_of_speech": meaning_obj.part_of_speech if meaning_obj else "",
        "meaning": meaning_obj.meaning if meaning_obj else "",
        "note": pv.note or "",
    }


def reader_view(request):
    ctx = _resolve_hierarchy(request, require_passage=True)
    selected_passage = ctx["selected_passage"]
    passages = ctx["passages"]

    show_translation = request.GET.get("show_translation") == "1"

    prev_passage = None
    next_passage = None
    if selected_passage and passages:
        idx = next((i for i, p in enumerate(passages) if p.id == selected_passage.id), 0)
        if idx > 0:
            prev_passage = passages[idx - 1]
        if idx < len(passages) - 1:
            next_passage = passages[idx + 1]

    translation = None
    reader_payload = None
    vocab_items = []

    if selected_passage:
        translation = Translation.objects.filter(
            passage=selected_passage, language_code="ja"
        ).first()
        pv_qs = (
            PassageVocabulary.objects.filter(passage=selected_passage)
            .select_related("vocabulary", "vocabulary_meaning")
            .order_by("sort_order", "id")
        )
        vocab_items = [_serialize_passage_vocab(pv) for pv in pv_qs]
        highlight_words = sorted(
            {item["highlight_term"] for item in vocab_items if item["highlight_term"]},
            key=len,
            reverse=True,
        )
        reader_payload = {
            "passage_id": selected_passage.id,
            "title": selected_passage.title or f"文章 {selected_passage.passage_number}",
            "title_translation": (
                (translation.title_translation_text or "") if translation else ""
            ),
            "paragraphs": split_paragraphs(selected_passage.body),
            "translations": split_paragraphs(
                translation.translation_text if translation else ""
            ),
            "show_translation": show_translation,
            "highlight_words": highlight_words,
        }

    return render(
        request,
        "textbooks/reader.html",
        {
            "active_nav": "reader",
            **ctx,
            "show_translation": show_translation,
            "prev_passage": prev_passage,
            "next_passage": next_passage,
            "translation": translation,
            "vocab_items": vocab_items,
            "reader_payload": reader_payload,
        },
    )


@require_POST
def api_reader_add_word(request, passage_id):
    passage = get_object_or_404(Passage.objects.select_related("chapter__book"), id=passage_id)
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        data = request.POST

    word = (data.get("word") or "").strip()
    created, message, pv = add_unknown_word_to_passage(passage, word)
    status = 200 if created else 400
    return JsonResponse(
        {
            "ok": created,
            "message": message,
            "item": _serialize_passage_vocab(pv) if pv else None,
        },
        status=status,
    )


@require_POST
def api_reader_update_vocab(request, pv_id):
    pv = get_object_or_404(
        PassageVocabulary.objects.select_related("vocabulary", "vocabulary_meaning"),
        id=pv_id,
    )
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        data = request.POST

    try:
        updated = update_passage_vocabulary_entry(
            pv,
            word_text=data.get("word", ""),
            display_form=data.get("display_form", ""),
            reading=data.get("reading", ""),
            part_of_speech=data.get("part_of_speech", ""),
            meaning_text=data.get("meaning", ""),
            note=data.get("note", ""),
        )
        return JsonResponse(
            {
                "ok": True,
                "message": "変更を保存しました。",
                "item": _serialize_passage_vocab(updated),
            }
        )
    except ValueError as exc:
        return JsonResponse({"ok": False, "message": str(exc)}, status=400)


# ==========================================
# 日本語訳の生成 & API
# ==========================================


def translation_view(request):
    ctx = _resolve_hierarchy(request, require_passage=True)
    selected_book = ctx["selected_book"]
    selected_chapter = ctx["selected_chapter"]
    selected_passage = ctx["selected_passage"]

    translation_text = ""
    if selected_passage:
        existing = Translation.objects.filter(
            passage=selected_passage, language_code="ja"
        ).first()
        if existing:
            translation_text = existing.translation_text

    if request.method == "POST" and selected_passage:
        edited_translation = request.POST.get("translation_text") or ""
        if not edited_translation.strip():
            messages.warning(request, "翻訳結果が空です。")
            translation_text = edited_translation
        else:
            Translation.objects.update_or_create(
                passage=selected_passage,
                language_code="ja",
                defaults={"translation_text": edited_translation},
            )
            messages.success(request, "日本語訳を保存しました。")
            return _redirect_with_params(
                "textbooks:translation",
                book=selected_book.id,
                chapter=selected_chapter.id,
                passage=selected_passage.id,
            )

    return render(
        request,
        "textbooks/translation.html",
        {
            "active_nav": "translation",
            **ctx,
            "translation_text": translation_text,
        },
    )


@require_POST
def api_generate_translation(request, passage_id):
    passage = get_object_or_404(Passage, id=passage_id)
    try:
        generated = translate_passage_by_paragraphs(passage.body)
        return JsonResponse({"ok": True, "translation_text": generated})
    except Exception as exc:
        return JsonResponse(
            {"ok": False, "message": f"翻訳中にエラーが発生しました: {exc}"},
            status=500,
        )
