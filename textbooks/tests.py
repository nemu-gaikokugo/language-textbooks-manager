import csv
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from textbooks.models import (
    AnkiNote,
    Book,
    Chapter,
    Passage,
    PassageVocabulary,
    Translation,
    Vocabulary,
    VocabularyMeaning,
)
from textbooks.services.anki_export import export_anki_books
from textbooks.services.text_processing import (
    auto_line_break,
    contains_word,
    underline_word,
)


class TextProcessingTests(TestCase):
    def test_auto_line_break(self):
        src = "Xin chào. Tôi tên là Nam!Bạn khỏe không？はい。元気です。"
        out = auto_line_break(src)
        self.assertEqual(
            out,
            "Xin chào.\nTôi tên là Nam!Bạn khỏe không？\nはい。\n元気です。",
        )

    def test_burmese_and_spaced_word_matching(self):
        self.assertTrue(contains_word("အဲဒါသရက်ပင်ပါ။", ["သရက်"]))
        self.assertTrue(contains_word("အဲဒါသရက်ပင်ပါ။", ["ပင်"]))
        self.assertEqual(
            underline_word("အဲဒါသရက်ပင်ပါ။", ["သရက်", "ပင်"]),
            "အဲဒါ<u>သရက်</u><u>ပင်</u>ပါ။",
        )
        self.assertFalse(contains_word("ပါး", ["ပါ"]))
        self.assertFalse(contains_word("ကုမ္ပဏီ", ["ကုမ"]))
        self.assertFalse(contains_word("bạn", ["ăn"]))
        self.assertEqual(
            underline_word("Hello သရက် world", ["Hello", "သရက်", "or"]),
            "<u>Hello</u> <u>သရက်</u> world",
        )


class TextbooksWorkflowTests(TestCase):
    def setUp(self):
        self.book = Book.objects.create(
            title="ニューエクスプレス+ビルマ語",
            author="著者",
            language_code="my",
            description="テスト教材",
        )
        self.chapter = Chapter.objects.create(
            book=self.book,
            chapter_number=1,
            title="第1課",
            sort_order=1,
        )
        self.passage = Passage.objects.create(
            chapter=self.chapter,
            passage_number=1,
            title="これはココヤシの木ですか？",
            body="အောင်ထွန်း\tဒါအုန်းပင်လား။\nဖြူဖြူ\tအဲဒါသရက်ပင်ပါ။",
            sort_order=1,
        )
        Translation.objects.create(
            passage=self.passage,
            language_code="ja",
            title_translation_text="これはココヤシの木ですか？",
            translation_text="アウントゥン：これはココヤシの木ですか？\nピューピュー：それはマンゴーの木です。",
        )

    def test_dashboard_and_books_crud(self):
        res = self.client.get(reverse("textbooks:dashboard"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "ニューエクスプレス+ビルマ語")

        res = self.client.post(
            reverse("textbooks:book_management"),
            {
                "action": "create_book",
                "new_book-title": "基礎ベトナム語",
                "new_book-author": "A",
                "new_book-language_code": "vi",
                "new_book-description": "",
            },
        )
        self.assertEqual(res.status_code, 302)
        self.assertTrue(Book.objects.filter(title="基礎ベトナム語").exists())

    def test_passage_create_clears_fields_except_number(self):
        url = reverse("textbooks:passage_management")
        res = self.client.post(
            url,
            {
                "action": "create_passage",
                "book": self.book.id,
                "chapter": self.chapter.id,
                "tab": "create",
                "new-passage_number": 2,
                "new-title": "タイトル2",
                "new-title_translation": "訳2",
                "new-body": "မင်္ဂလာပါ။",
                "new-translation_text": "こんにちは。",
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Passage.objects.filter(chapter=self.chapter, passage_number=2).exists())
        # Next default passage_number advances to len(passages) + 1 = 3, body is cleared
        self.assertEqual(res.context["new_form"].initial["passage_number"], 3)
        self.assertNotIn("မင်္ဂလာပါ။", res.content.decode("utf-8"))

    def test_reader_add_and_update_vocab_preserves_note_id(self):
        add_url = reverse("textbooks:api_reader_add_word", args=[self.passage.id])
        res = self.client.post(
            add_url,
            data=json.dumps({"word": "သရက်"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertTrue(payload["ok"])
        pv_id = payload["item"]["passage_vocabulary_id"]

        # Duplicate blocked
        dup_res = self.client.post(
            add_url,
            data=json.dumps({"word": "သရက်"}),
            content_type="application/json",
        )
        self.assertEqual(dup_res.status_code, 400)

        # Update meaning & reading
        upd_url = reverse("textbooks:api_reader_update_vocab", args=[pv_id])
        res2 = self.client.post(
            upd_url,
            data=json.dumps(
                {
                    "word": "သရက်",
                    "display_form": "သရက်",
                    "reading": "thayet",
                    "part_of_speech": "名詞",
                    "meaning": "マンゴー",
                    "note": "果物",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(res2.status_code, 200)
        pv = PassageVocabulary.objects.get(id=pv_id)
        note_id_before = pv.vocabulary_meaning.anki_note.note_id
        self.assertTrue(note_id_before.startswith("LTM-"))

        # Update POS only -> NoteID must remain the same
        res3 = self.client.post(
            upd_url,
            data=json.dumps(
                {
                    "word": "သရက်",
                    "display_form": "သရက်",
                    "reading": "thayet",
                    "part_of_speech": "普通名詞",
                    "meaning": "マンゴー",
                    "note": "果物",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(res3.status_code, 200)
        pv.refresh_from_db()
        self.assertEqual(pv.vocabulary_meaning.anki_note.note_id, note_id_before)

    def test_update_vocab_spelling_when_shared_or_target_exists(self):
        passage2 = Passage.objects.create(
            chapter=self.chapter,
            passage_number=2,
            title="文章2",
            body="သရက် ပါ။",
            sort_order=2,
        )
        add1 = self.client.post(
            reverse("textbooks:api_reader_add_word", args=[self.passage.id]),
            data=json.dumps({"word": "သရက်"}),
            content_type="application/json",
        )
        add2 = self.client.post(
            reverse("textbooks:api_reader_add_word", args=[passage2.id]),
            data=json.dumps({"word": "သရက်"}),
            content_type="application/json",
        )
        pv1_id = add1.json()["item"]["passage_vocabulary_id"]
        pv2_id = add2.json()["item"]["passage_vocabulary_id"]

        # 1) Change spelling in passage 1 from shared 'သရက်' -> 'သရက်သီး'
        res1 = self.client.post(
            reverse("textbooks:api_reader_update_vocab", args=[pv1_id]),
            data=json.dumps(
                {
                    "word": "သရက်သီး",
                    "display_form": "သရက်",
                    "reading": "thayet-thi",
                    "part_of_speech": "名詞",
                    "meaning": "マンゴーの実",
                    "note": "",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(res1.status_code, 200)
        pv1 = PassageVocabulary.objects.get(id=pv1_id)
        pv2 = PassageVocabulary.objects.get(id=pv2_id)
        self.assertEqual(pv1.vocabulary.word, "သရက်သီး")
        self.assertEqual(pv2.vocabulary.word, "သရက်")  # untouched!

        # 2) Change spelling in passage 2 to existing 'သရက်သီး' -> re-links cleanly without IntegrityError
        res2 = self.client.post(
            reverse("textbooks:api_reader_update_vocab", args=[pv2_id]),
            data=json.dumps(
                {
                    "word": "သရက်သီး",
                    "display_form": "သရက်",
                    "reading": "",
                    "part_of_speech": "名詞",
                    "meaning": "マンゴーの実",
                    "note": "",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(res2.status_code, 200)
        pv2.refresh_from_db()
        self.assertEqual(pv2.vocabulary_id, pv1.vocabulary_id)
        self.assertEqual(pv2.vocabulary_meaning_id, pv1.vocabulary_meaning_id)
        # Unused orphan 'သရက်' (with no meanings/links) was cleaned up
        self.assertFalse(Vocabulary.objects.filter(language_code="my", word="သရက်").exists())

        # 3) If another word in same passage tries to rename to already-linked 'သရက်သီး', returns 400 cleanly
        add3 = self.client.post(
            reverse("textbooks:api_reader_add_word", args=[self.passage.id]),
            data=json.dumps({"word": "ပင်"}),
            content_type="application/json",
        )
        pv3_id = add3.json()["item"]["passage_vocabulary_id"]
        res3 = self.client.post(
            reverse("textbooks:api_reader_update_vocab", args=[pv3_id]),
            data=json.dumps({"word": "သရက်သီး"}),
            content_type="application/json",
        )
        self.assertEqual(res3.status_code, 400)
        self.assertFalse(res3.json()["ok"])

    def test_search_and_anki_export_with_reading_column(self):
        vocab = Vocabulary.objects.create(language_code="my", word="သရက်", reading="thayet")
        meaning = VocabularyMeaning.objects.create(
            vocabulary=vocab, meaning="マンゴー", part_of_speech="名詞"
        )
        AnkiNote.objects.create(vocabulary_meaning=meaning, note_id="LTM-00000001")
        PassageVocabulary.objects.create(
            passage=self.passage,
            vocabulary=vocab,
            vocabulary_meaning=meaning,
            display_form="သရက်",
            sort_order=1,
        )

        search_res = self.client.get(
            reverse("textbooks:search"),
            {"target": "all", "q": "သရက်"},
        )
        self.assertEqual(search_res.status_code, 200)
        self.assertContains(search_res, "マンゴー")

        with tempfile.TemporaryDirectory() as tmpdir:
            results = export_anki_books(include_header=False, output_dir=tmpdir)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["count"], 1)
            with open(results[0]["file"], encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][0], "LTM-00000001")
            self.assertEqual(rows[0][1], "သရက်")
            self.assertEqual(rows[0][2], "thayet")
            self.assertEqual(rows[0][3], "マンゴー")
            self.assertIn("<u>သရက်</u>", rows[0][4])

            results_hdr = export_anki_books(include_header=True, output_dir=tmpdir)
            with open(results_hdr[0]["file"], encoding="utf-8-sig", newline="") as f:
                rows_hdr = list(csv.reader(f))
            self.assertEqual(
                rows_hdr[0],
                ["NoteID", "Word", "Reading", "Meaning", "Sentence", "SentenceJP", "Source"],
            )

    @patch("textbooks.views.translate_passage_by_paragraphs", return_value="モック翻訳結果")
    def test_translation_generate_and_save(self, mock_translate):
        gen_url = reverse("textbooks:api_generate_translation", args=[self.passage.id])
        res = self.client.post(gen_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["translation_text"], "モック翻訳結果")
        mock_translate.assert_called_once()

        save_res = self.client.post(
            reverse("textbooks:translation"),
            {
                "book": self.book.id,
                "chapter": self.chapter.id,
                "passage": self.passage.id,
                "translation_text": "保存する翻訳",
            },
        )
        self.assertEqual(save_res.status_code, 302)
        t = Translation.objects.get(passage=self.passage, language_code="ja")
        self.assertEqual(t.translation_text, "保存する翻訳")
