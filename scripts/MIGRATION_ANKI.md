# 語義分離・Anki NoteID 導入手順

## 変更内容

- `vocabulary` は言語・見出し語・読みを管理します。
- `vocabulary_meanings` は単語ごとの意味・品詞を管理します。
- `passage_vocabulary` は文章中の出現情報を管理し、`vocabulary_meaning_id` で語義を参照します。
- `anki_notes` を追加し、語義ごとに固定の `note_id` を保持します。
- Anki CSVの先頭列に `NoteID` を追加します。
- 同じ単語でも語義が異なれば別カード、同じ語義が複数の文章に登場する場合は1カードになります。

## 適用手順

1. アプリを終了します。
2. プロジェクトのソースファイルを、このパッチに含まれるファイルで置き換えます。
3. まだ語義分離の移行をしていないDBでは、先に次を実行します。

   ```bash
   python scripts/migrate_vocabulary_meanings.py
   ```

4. 続けて品詞の移行を実行します。

   ```bash
   python scripts/migrate_vocabulary_part_of_speech.py
   ```

5. それぞれのスクリプトは `database/reading.db` のバックアップを自動作成してから移行します。
6. 2つの移行が完了したらアプリを起動します。

最初の移行スクリプトは、旧 `passage_vocabulary.meaning` を `vocabulary_meanings` に移し、旧カラムを削除します。2つ目の移行スクリプトは、旧 `vocabulary.part_of_speech` の値を該当するすべての語義へ引き継いだうえで、`vocabulary` テーブルを再構築して品詞カラムを削除します。新しい `vocabulary` の一意制約は `UNIQUE(language_code, word)`、`vocabulary_meanings` の一意制約は `UNIQUE(vocabulary_id, meaning, part_of_speech)` です。同じ訳語でも品詞が異なる語義は別々に保持できます。

同じ言語・見出し語で複数の `vocabulary` レコードが存在する場合、2つ目のスクリプトは安全のため自動統合せず中止します。その場合はバックアップを保持したまま、重複データの整理が必要です。

## Anki側の設定

新しいノートタイプに、`NoteID` フィールドを追加し、フィールド一覧の先頭に配置してください。カードテンプレートには `NoteID` を書く必要はありません。表示用フィールドは従来どおり `Word`、`Meaning` などを使います。

CSVインポート時は、CSVの `NoteID` 列をノートタイプの `NoteID` フィールドに割り当てます。以後はNoteIDを照合キーとして更新できます。

**注意：既存Ankiノートの初回移行は別途必要です。**
既存ノートの先頭フィールドが `Word` のままなら、新CSVの `NoteID` とは一致しないため、そのままインポートすると既存ノートの更新ではなく新規ノートになる可能性があります。既存カードの復習履歴を維持したい場合は、既存ノートにNoteIDを割り当てる移行手順を先に決めてください。移行方針が決まるまでは、既存デッキへ新CSVをインポートしないでください。

## NoteIDの仕様

- `LTM-00000001` のような形式です。
- 一度発行したIDは、語義の文章表記や例文が変更されても変わりません。
- 同じ単語・同じ意味の組み合わせには同じ `vocabulary_meanings.id` とNoteIDを再利用します。
- 同じ単語でも異なる意味には別々のNoteIDを発行します。
