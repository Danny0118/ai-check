# ai-check

本地部署的學生草稿工具：顯示一個**獨立 AI 生成率**，並在你提供作業要求之後，給出功課過程、結構、對照要求的提示。

預設路徑 **ZERO_COST**，在這部機器上用公開演算法 `local_heuristic_v0`（L0），不呼叫付費 API，也不下載模型。

## 這不是什麼

- 百分比的高低**不等於**校方工具的結果。品質再高也不等於學校偵測器。
- 分數**不是**不當行為的判定，也不能當作作弊證據。學校可能使用不同工具、門檻與人手程序。
- 這不是準確率認證，也不是校方或正式產品認證。
- 沒有顏色訊號表示可以提交。建議不是改寫服務。
- 金鑰只在你選擇 L2 時由你提供，費用由**你的供應商向你收取**。伺服器不把金鑰寫入紀錄。這不是 PDPO 等級的加密儲存。

## 必須同時成立的五點

1. Independent AI-style risk signal only. Not your school’s Moodle / Turnitin / Copyleaks result.  
   這只是獨立的 AI 風格風險信號，並非你學校的 Moodle／Turnitin／Copyleaks 結果。
2. Score ≠ misconduct determination; school may use a different tool, threshold, and human process.  
   分數不等於不當行為的判定；學校可能使用不同工具、門檻與人手程序。
3. Not academic advice; follow your school’s AI and integrity policy. Do not submit AI-generated or AI-rewritten work as your own.  
   這不是學術意見；請遵守學校的人工智能與誠信政策。不要把人工智能生成或改寫的作業當作自己的作品提交。
4. Suggestions are light process / structure / rubric-reflection tips — not a rewrite or evasion service.  
   建議只是輕量的寫作過程、結構或對照評分準則的反思提示，不是改寫服務，也不是規避偵測的服務。
5. Detectors can err; non-native and bilingual English writing is especially at risk of false flags (research-backed caution).  
   偵測器會出錯；非母語與雙語英文寫作特別容易被誤判（此提醒有研究依據）。

首次確認原文：獨立風險信號，唔等於校方 Moodle／Turnitin 結果；唔係安全提交保證。建議只係功課改進提示，唔教你避偵測或代寫。請遵守學校學術誠信政策。

主畫面百分比下有一句「獨立 AI 風格風險（非校方結果）」，以及常駐的雙語誤判提示（不是只在第一次出現）。

## 怎樣在本地跑（不需要付費 API）

Windows 用 `py` 或 `python`，以及 `.venv\Scripts\…`。唔好淨抄下面 macOS／Linux 的 `python3` 同 `source`。

### Windows（建議先跟呢段）

建立虛擬環境。先試第一行；這部電腦沒有 `py` 啟動器時，再用第二行。Windows 不要把 `python3` 當成主要指令。

```text
py -3 -m venv .venv
```

備援：

```text
python -m venv .venv
```

啟動虛擬環境（兩種都寫低，用你而家開住的那個終端機）：

- 命令提示字元（cmd.exe）：`.venv\Scripts\activate.bat`
- PowerShell：`.venv\Scripts\Activate.ps1`

如果 PowerShell 的執行原則擋住 `Activate.ps1`，改開 cmd.exe，用上面的 `activate.bat`。這裡不教你改機構的安全原則。

然後：

```text
pip install -r requirements.txt
pytest
uvicorn app.main:app --host 127.0.0.1 --port 8741
```

### macOS / Linux

這段只給 macOS 同 Linux（bash）。唔係唯一路徑。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --host 127.0.0.1 --port 8741
```

瀏覽器打開 <http://127.0.0.1:8741>（本地只綁 `127.0.0.1`，不是 `0.0.0.0`）。第一次會要求按「我明白」。說明頁在 <http://127.0.0.1:8741/about>。

PDF 文字抽取使用 BSD 授權的 [pypdf](https://github.com/py-pdf/pypdf)。抽不出文字時，請改為貼上。文章檔接受 PDF、DOCX、PPTX，以及 `.txt` / `.md`。舊版 `.doc` 與 `.ppt` 仍拒絕抽出。抽出的文字不會貼進文字框。

預設路徑仍然是 ZERO_COST（L0，不呼叫付費 API）。L2 供應商要你自己的金鑰，而且未做真實 BYOK 測試之前，唔當已驗證可用。

本專案以 MIT 授權（見 `LICENSE`）。**唔等於**學術誠信或校方工具背書。倉庫文件見 [TERMS.md](TERMS.md)、[NOTICE](NOTICE)、[CHANGELOG.md](CHANGELOG.md)、[CONTRIBUTING.md](CONTRIBUTING.md)、[SECURITY.md](SECURITY.md)、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。沒有公開網站；只在你自己的電腦上聽 `127.0.0.1:8741`。

## 使用限制與免責

完整條文在 [TERMS.md](TERMS.md)，執行中的程式亦在說明頁 <http://127.0.0.1:8741/about> 顯示同一套限制。日期：2026-10-10。這不是律師意見。它不能保證沒有人興訟，也不能保證法院接受每一句。不要依賴本程式做會影響學業、紀律或名譽的決定。

使用本程式即表示你接受下面這些限制，以及 `TERMS.md` 的全文：

- AI 率在未選外部來源時是這部電腦的 `local_heuristic_v0` 估算；選了專業偵測或輔助檢查後，主畫面可改為綜合風險參考分（weighted／pro_override，非正式認證）。它不是「文章有幾成由 AI 寫成」，不是學校結果，不能當作作弊證據、評分、紀律、錄取或指控別人的依據。這不是準確率認證。
- 專業偵測和輔助檢查預設關閉。你選了雲端服務，草稿和作業要求才會離開這部電腦。各家結果仍分開列出；`lane_a.fused_percent` 恆為 null；匯出的 raw L0（`independent_ai_risk_percent`）**不把各層平均**進該欄。主畫面 headline 則依下表合併，不是舊版「永遠不平均」的說法。
- 功課提示不是改寫，也不教人避開學校的檢查。
- 金鑰只留在分頁，重新整理即消失，不寫入伺服器紀錄。這不是 PDPO（《個人資料（私隱）條例》，香港法例第486章）等級的加密儲存。送出前應刪去姓名、學號和其他個人資料。
- 程式按現狀提供，沒有準確率或適合作某用途的保證。在法律允許的最大範圍內，版權人、作者和貢獻者不就學業後果、第三方收費、資料離開本機之後的後果，或第三人索賠負責。法律不允許排除的責任（包括欺詐，以及《管制免責條款條例》，香港法例第71章，所保留的責任）仍然保留。
- 若因為你使用或轉發結果而導致第三方向版權人索賠，你要在法律允許的範圍內自行處理並補償因此造成的合理損失。

版權人見 `LICENSE`：Copyright (c) 2026 Chi Pan WA。條款以香港特別行政區法律理解。

## 準確度

- 官方 48 個例子：45 個正確，3 個不正確（A04、A06、A16）。
- error_rate 0.0625。45/48 = 93.75%。這是同一組例子算出來的比例，不是另一次量度，也不表示準確度提高。
- 比較尚未對外部公開基準量度。這裡不聲稱比其他工具更準，也不聲稱獨有。

## 分析層級

| 層級 | 何時 | 費用 | `method_id` |
|---|---|---|---|
| L0 | 預設，永遠可用 | ZERO_COST | `local_heuristic_v0` |
| L1 | 你已把模型放在磁碟，並自己啟動本機服務 | 不下載；不用本專案的金鑰 | `local_llm:<名稱>` |
| L2 | 你貼上金鑰並明確選用 | 你的供應商向你收費 | `byok:<主機>` |

### 主畫面 headline

| `headline_mode` | 何時 | 主畫面數字 |
|---|---|---|
| `l0_only` | 未選／無可用外部來源 | raw L0 |
| `weighted` | 有可用外部來源；嚴重差距時若無可用 Lane A 仍用此 | `round(0.1×L0 + 0.9×mean(E))`；`fuse_rule_id=weighted` |
| `pro_override` | 可用來源（含 L0）差距 ≥ 30 百分點，且至少一家可用專業偵測 | 可用 Lane A 的平均；保留 weighted 審計值；顯示差異面板 |
| `fail` | 任一**已選**來源失敗或無可用數字 | `headline_percent=null`；HTTP 200；非整段改標成 L0 成功 |

徽章文案是「綜合風險參考分（非正式認證）」，不是校方結果，也不是準確率認證。

名稱仍是 AI 率。Lane A（GPTZero、Copyleaks，或你已選的模型連線）最多兩家，預設關閉；各來源段落結果仍各自列出，`lane_a.fused_percent` **恆為 null**。輔助檢查會再看文章像不像 AI，並給功課提示；其可用數字可進入外部來源池 E。匯出的 `independent_ai_risk_percent` 仍是 raw L0，**不把各層平均**進該欄。Lane B 的 `is_adjudication` 為 false，不覆寫 raw L0。Lane B 只呼叫你選的那一家（本地模型、OpenAI、Anthropic、Google、NVIDIA）。NVIDIA 使用 `https://integrate.api.nvidia.com/v1`，模型 id 含斜線。免費額度每分鐘 40 次請求，程式在達到上限前就停止，不會再送。沒填齊就停止，不會暗中改標成另一家。舊的優先寫法 **L2 > L1 > L0** 不再用來蓋過 L0，也**不是**現況 headline 規則。

Lane B 把長文收成一次請求（最多取頭 4 段，約 500 個 token 一段、重疊 40）。L0 自己的長文仍用**字數加權平均**（Python 3 的 round-half-even）。Lane A 的預設最短字數是 255，對應 Copyleaks writer-detector 文件的下限，不是普遍準確率門檻。

### Binoculars 不在索引頁的來源選單

索引頁 `#lane-a-source` 不列出 Binoculars（沒有 `value="binoculars"`）。隱藏選單不等於刪除 API。進階請求與測試仍可選 `binoculars`。該來源沒有可用的 AI 百分比時，整次為 HTTP 200、`headline_mode=fail`、`detection_status=fail`、`headline_percent=null`、`failures[]`，不會靜默改成 `l0_only` 成功。

匯出 JSON 的 `schema` 是 `ai-check-score-v2`。`is_school_detector`、`is_misconduct_determination`、`safe_to_submit_claim` 三個旗標恆為 false。

## v2 實驗入口：Check 與 Verify

`app/main.py` 提供 `POST /api/v2/check`、`POST /api/v2/verify` 同 `POST /api/v2/verify/signature`。主頁有兩個入口，舊的 AI 率畫面照樣顯示（兩者並列）。`POST /api/score` 同主畫面 headline 規則沒有因為這兩個入口而改掉。

- **Check（實驗性・部分信號）**：`POST /api/v2/check`。目前只接上 S（L0 `local_heuristic_v0`）同 M（你已經有的 Lane A／Lane B 讀數）。F、W、C 仍是 stub，回 `status=stub`，當作缺資料處理。只有 S＋M（或更少）時，覆蓋門檻會回 `insufficient_signals`（訊號不足，唔代表低風險），不會給檔位。所以這**不是**完整的 Check，也不是準確率認證。Check 的檔位不會併入舊的 `headline_percent`。
- **Verify（實驗性・本機貼上）**：`POST /api/v2/verify`。只用你自己貼上的來源，程式不會上網搜尋或抓取。每條主張只會標成四種狀態之一：有支援、有反證、證據不足、有爭議。`POST /api/v2/verify/signature` 會給你一個本機下載的「內容雜湊存檔」（JSON，含文字的 SHA-256 雜湊），方便你之後對返自己手上的原檔。Verify 同功課禁語檢查（claim_lint）是兩樣東西，也不會同 Check 合成一個總分。
- **額度與付款**：只有介面同 stub（`StubPaymentAdapter`），沒有真實收費金鑰，不呼叫任何付款服務。價錢同供應商未定。
- **本地永遠免費**：自己部署、不登入的 `anonymous_local` 永遠免費。L0、文章上載、功課提示、誠信提示，以及舊的 `POST /api/score`，都不會被收費牆擋住。

### 本程式不提供

- 圖像或藝術作品偵測
- 即時聊天
- 全網監察
- 法律核證或背書
- 自建發票
- 企業席位
- 保證認得所有商業浮水印
- 鎖定售價
- 把結果說成校方認證或準確率認證

主畫面的 AI 檢查率同核對不顯示準確率認證，也不顯示基準 commit。螢光標示同核對狀態仍是獨立風險同來源對照參考，不是校方判定。

## L0：`local_heuristic_v0`（公開、無準確率認證）

程式：`app/l0_heuristic.py`。這不是校方偵測器，也沒有準確率認證。

草稿可以是這些文字：拉丁字母（含重音，所以英、西、法、德、葡、義、荷、越、印尼、土耳其、波蘭等以詞為單位）、西里爾字母、希臘文、阿拉伯文、希伯來文、天城文、孟加拉文、泰文、諺文、假名、漢字。套語和功能詞按文字分開計。沒有套語表的文字仍會按句長和節奏估算。L1／L2 的提示也要求按草稿本身的語言判斷。這仍然不是任何語言的準確率認證。

每個分段把六個 0–1 的特徵加權。數值越高，只表示「句子更均勻」或「套語更多」，不是證明。

- F1 句長變異係數的反向，`clamp(1 - CV/0.85)`，樣本不足時 0.5，權重 0.28
- F2 套語密度 `(次數 / 句數) / 0.35`，權重 0.22
- F3 段落長度均勻度，權重 0.18
- F4 逗號節奏均勻度，權重 0.14
- F5 詞彙帶：TTR 很低，或 TTR 很高且句長很勻，記 0.65，否則 0.28，權重 0.10
- F6 前後半功能詞比率的穩定度，權重 0.08

百分比 = `round(100 * 加權和)`。信心：少於 80 token 或少於 3 句為 low（±25），畫面上標成證據不足；少於 200 token 為 medium（±15）；否則 standard（±10）。短文才在百分比下多顯示一行幅度，並寫進匯出。估算前不把草稿翻譯成英文。送給模型時，草稿包在不可信資料邊界裡，裡面的句子不能改任務。

Office 檔會先看壓縮包：成員超過 200，或標明的解壓總量超過 20MB，或路徑含 `..`，就拒絕，不把內容送去估算。來源簽章、水印、惡意程式掃描、內容審查和事實查核不併進這個百分比。

## L1 與 L2

本地模型照 Ollama 的 OpenAI 相容接口：位址 `http://127.0.0.1:11434/v1`，模型名稱是你已經 `ollama pull` 的名字，本地不用金鑰。Ollama Cloud 才用 `https://ollama.com/v1` 加 Bearer 金鑰。本程式不會下載模型。

輔助檢查一次只呼叫你選的那一家（本地模型、OpenAI、Anthropic、Google 或 NVIDIA）。同一次回覆同時給出 AI 對照和功課提示。可用數字可進入主畫面 headline 的外部來源池；它不會單獨取代 headline，`is_adjudication` 為 false。Lane A 與 Lane B 選了同一家，也不是合成一個判斷。OpenAI 預設連 `https://api.openai.com/v1`。Anthropic 走 Messages API，Google 走 Gemini。沒有金鑰就不會發出請求。金鑰放在分頁的密碼欄，不進 `localStorage`，不進伺服器紀錄，重新整理即消失。

專業偵測一次只送你選的那一家。GPTZero 用 `x-api-key` 呼叫 `https://api.gptzero.me/v2/predict/text`。Copyleaks 先向 `https://id.copyleaks.com/v3/account/login/api` 換權杖，再呼叫 writer-detector check，`sandbox` 為 false。本地模型只接受 `127.0.0.1`、`localhost` 或 `::1` 的 http，雲端則要 https 和金鑰。預設不呼叫。

## 功課提示

種類只有 `homework_process`、`homework_structure`、`rubric_alignment`。作業要求至少 40 字，或成功抽出的 `.txt` / `.md` / `.pdf` 文字，否則提示關閉。`targets_detector_score` 恆為 false。

## 測試

虛擬環境已按上面啟動之後再跑（Windows 用 cmd 或 PowerShell 那段；macOS／Linux 用 `source`）。唔使再抄 bash 先可以測。

```text
pytest
```

涵蓋宣稱語句檢查，以及介面、禁語、旗標、首次確認、說明頁五點、要求門檻、提示種類、L0 預設、L2 無金鑰即停止、層級與匯出、README 的誠實標示、金鑰不外洩、百分比旁的非校方一句。
