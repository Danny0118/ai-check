# 參與

ai-check 在你自己的電腦上跑。預設路徑 ZERO_COST，不需要付費 API，也不下載模型。沒有公開網站。服務只綁 `127.0.0.1:8741`。

授權是 MIT（`LICENSE`）。使用限制在 `TERMS.md`，沒有放寬。

## 本地安裝

完整步驟在 `README.md`。摘要如下。

Windows 先試 `py -3 -m venv .venv`，沒有 `py` 再用 `python -m venv .venv`。命令提示字元用 `.venv\Scripts\activate.bat`。PowerShell 用 `.venv\Scripts\Activate.ps1`。如果執行原則擋住啟動腳本，改開 cmd.exe，不要改機構的安全原則。

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --host 127.0.0.1 --port 8741
```

瀏覽器打開 <http://127.0.0.1:8741>。不要綁 `0.0.0.0`，也不要把它寫成一個公開網站。

## 測試

虛擬環境啟動之後：

```text
pytest
```

改文件時，README 仍要通過 `claim_lint`（`tests/test_acceptance.py` 的 `test_m10_readme_honesty` 會讀 README）。不要為了文件去改偵測、分數，或那些釘住準確度的測試。

## 誠實標示

文件可以改措辭，不可以改現況：

- 官方 48 個例子：45 個正確，3 個不正確（A04、A06、A16）。
- error_rate 0.0625。
- 45/48 = 93.75% 是同一組結果，不是新的量度，也不表示準確度提高。
- 比較尚未對外部公開基準量度。
- 不要寫獨特性聲稱，也不要把它寫成學校偵測器或作弊判定。

## 不要送進 git 的東西

不要提交 API 金鑰、權杖、私鑰、密碼、`.env`，或本機量度包。金鑰只留在瀏覽器分頁，說明見 README。

## 拉取請求

用一個專注的分支，對著 `main` 開拉取請求。說明改了什麼、怎樣在本地驗過。維護者合併前，拉取請求可以維持開放。
