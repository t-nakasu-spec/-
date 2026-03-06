# 生産計画負荷可視化アプリ：ポータブル版（Pythonインストール不要版）の作り方

この方法は、USBメモリや共有フォルダに「Pythonそのもの」を同梱してしまうことで、他のパソコンでPythonのインストールを一切行わずにアプリを動かすためのものです。

## 1. 準備：ポータブルPythonのダウンロード
1.  [python.org のダウンロードページ](https://www.python.org/downloads/windows/) へアクセスします。
2.  **"Windows embeddable package (64-bit)"** という名前のZIPファイルをダウンロードします（例: python-3.13.x-embed-amd64.zip）。
3.  現在のアプリフォルダ（`生産計画負荷算出`）の中に、新しく `python_env` というフォルダを作り、そこにZIPの中身をすべて展開します。

## 2. ライブラリの組み込み
ポータブル版にライブラリを追加するために、以下の手順を行います。
1.  現在のパソコン（Pythonが入っている環境）のコマンドプロンプトで、アプリフォルダに移動します。
2.  以下のコマンドを実行して、ライブラリを `python_env` 内に直接インストールします：
    ```powershell
    .\python_env\python.exe -m pip install streamlit pandas plotly openpyxl
    ```
    ※もし上記でエラーが出る場合は、一度 `python_env` 内の `python3xx._pth` というファイルをメモ帳で開き、最後の行の `#import site` の `#` を消して `import site` にしてから実行してください。

## 3. 起動用バッチの作成
ポータブル版専用の起動バッチ `start_portable.bat` を作成します（下記の内容で作成済みです）。

---

### メリット
- このフォルダ（`生産計画負荷算出`）をまるごと共有フォルダに置けば、他の人は何もインストールせずに `start_portable.bat` を叩くだけでアプリが使えます。
- バージョン管理が完璧に固定されるため、Windowsの環境に左右されず安定して動きます。
