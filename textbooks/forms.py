from django import forms

from .models import Book, Chapter, Passage


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ["title", "author", "language_code", "description"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "例：基礎ベトナム語"}),
            "author": forms.TextInput(attrs={"placeholder": "著者名（任意）"}),
            "language_code": forms.TextInput(attrs={"placeholder": "vi / my / th / zh / ko"}),
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "教材のメモ（任意）"}),
        }

    def clean_title(self):
        val = (self.cleaned_data.get("title") or "").strip()
        if not val:
            raise forms.ValidationError("参考書名は必須です。")
        return val

    def clean_language_code(self):
        val = (self.cleaned_data.get("language_code") or "").strip()
        if not val:
            raise forms.ValidationError("言語コードは必須です。")
        return val

    def clean_author(self):
        return (self.cleaned_data.get("author") or "").strip()

    def clean_description(self):
        return (self.cleaned_data.get("description") or "").strip()


class ChapterForm(forms.ModelForm):
    class Meta:
        model = Chapter
        fields = ["chapter_number", "title", "sort_order"]
        widgets = {
            "chapter_number": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "title": forms.TextInput(attrs={"placeholder": "章タイトル（任意）"}),
            "sort_order": forms.NumberInput(attrs={"min": 0, "step": 1}),
        }

    def clean_title(self):
        return (self.cleaned_data.get("title") or "").strip()


class PassageEditorForm(forms.Form):
    passage_number = forms.IntegerField(label="文章番号", min_value=1)
    title = forms.CharField(
        label="文章タイトル",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "文章タイトル（任意）"}),
    )
    title_translation = forms.CharField(
        label="タイトルの日本語訳",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "タイトルの日本語訳を入力してください。"}),
    )
    body = forms.CharField(
        label="読解本文",
        required=True,
        error_messages={"required": "読解本文を入力してください。"},
        widget=forms.Textarea(
            attrs={"rows": 12, "placeholder": "ここに読解文章を入力してください。"}
        ),
    )
    translation_text = forms.CharField(
        label="日本語訳",
        required=False,
        widget=forms.Textarea(
            attrs={"rows": 8, "placeholder": "ここに訳文を入力してください。"}
        ),
    )

    def clean_body(self):
        val = (self.cleaned_data.get("body") or "").strip()
        if not val:
            raise forms.ValidationError("読解本文を入力してください。")
        return val

    def clean_title(self):
        return (self.cleaned_data.get("title") or "").strip()

    def clean_title_translation(self):
        return (self.cleaned_data.get("title_translation") or "").strip()

    def clean_translation_text(self):
        return (self.cleaned_data.get("translation_text") or "").strip()
