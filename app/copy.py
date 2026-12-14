"""Normative student-facing copy. Single source for pages and claim-lint tests.

Required claim points follow AI-CHECK-ETHICS-IR-001.
The persistent bilingual caution is required by AI-CHECK-ES2-IR-01 (not modal-only).
"""

DISCLAIMER_VERSION = "ETH-IR-001-v3"
SCHEMA = "ai-check-score-v2"
L0_METHOD_ID = "local_heuristic_v0"

# Exact EN sentences from ETH-IR required claim language.
ETH_POINTS_EN: tuple[str, ...] = (
    "Independent AI-style risk signal only. Not your school’s Moodle / Turnitin / Copyleaks result.",
    "Score ≠ misconduct determination; school may use a different tool, threshold, and human process.",
    "Not academic advice; follow your school’s AI and integrity policy. Do not submit AI-generated or AI-rewritten work as your own.",
    "Suggestions are light process / structure / rubric-reflection tips — not a rewrite or evasion service.",
    "Detectors can err; non-native and bilingual English writing is especially at risk of false flags (research-backed caution).",
)

ETH_POINTS_ZH: tuple[str, ...] = (
    "這只是獨立的 AI 風格風險信號，並非你學校的 Moodle／Turnitin／Copyleaks 結果。",
    "分數不等於不當行為的判定；學校可能使用不同工具、門檻與人手程序。",
    "這不是學術意見；請遵守學校的人工智能與誠信政策。不要把人工智能生成或改寫的作業當作自己的作品提交。",
    "建議只是輕量的寫作過程、結構或對照評分準則的反思提示，不是改寫服務，也不是規避偵測的服務。",
    "偵測器會出錯；非母語與雙語英文寫作特別容易被誤判（此提醒有研究依據）。",
)

# Canonical short banner from ENGSPEC-002 §3 (first-run ack).
FIRST_RUN_BANNER_ZH = (
    "這個數字只供參考，不等於學校的 Moodle 或 Turnitin 結果，也不保證可以交。"
    "提示只幫你改功課，不會教你避過檢查，也不會代寫。請遵守學校的學術誠信規則。"
    "使用限制和免責聲明在說明頁，請先讀完再使用。"
)

ONE_LINER_ZH = "這是這部電腦估的 AI 率，不是學校的檢查結果。"
ONE_LINER_EN = "This is this computer’s AI rate. It is not your school’s check."

# Soft honesty badge for fused headline (ENGSPEC-007). Not a product Soft PASS; never 「可交作業」.
HEADLINE_BADGE_ZH = "綜合風險參考分（非正式認證）"
HEADLINE_BADGE_EN = "Combined risk reference only (not a formal certification)"

HEADLINE_FAIL_ZH = "失敗／未能完成所選偵測"
HEADLINE_FAIL_EN = "Failed / could not finish the selected detection"

CONFLICT_TITLE_ZH = "來源差異較大"
CONFLICT_TITLE_EN = "Sources differ widely"

CONFLICT_PRO_OVERRIDE_ZH = "上面的數字跟從專業偵測的平均，仍不是學校的判定。"
CONFLICT_PRO_OVERRIDE_EN = (
    "The number above follows the professional detectors’ average. It is still not a school finding."
)

CONFLICT_GAP_NOTE_ZH = "各來源差距達 30 個百分點或以上。上面仍是綜合風險參考分，不是學校結果。"
CONFLICT_GAP_NOTE_EN = (
    "Sources differ by 30 percentage points or more. The number above is still only a combined "
    "risk reference, not a school result."
)

BREAKDOWN_TITLE_ZH = "各來源數字"
BREAKDOWN_TITLE_EN = "Component readings"

ROLE_L0_ZH = "本機估算（L0）"
ROLE_L0_EN = "On-device estimate (L0)"
ROLE_LANE_A_ZH = "專業偵測"
ROLE_LANE_A_EN = "Professional detection"
ROLE_ASSIST_ZH = "輔助檢查"
ROLE_ASSIST_EN = "Auxiliary check"
ROLE_CHECK_V2_ZH = "AI 檢查"
ROLE_CHECK_V2_EN = "AI check"

METHOD_WEIGHTED_ZH = "上面是綜合風險參考分（非正式認證），不是學校結果。"
METHOD_WEIGHTED_EN = "The number above is a combined risk reference only (not a formal certification), not a school result."
METHOD_PRO_OVERRIDE_ZH = "上面跟從專業偵測的平均（綜合風險參考分，非正式認證），不是學校結果。"
METHOD_PRO_OVERRIDE_EN = (
    "The number above follows the professional detectors’ average "
    "(combined risk reference only, not a formal certification). It is not a school result."
)

# ES2-IR-01: persistent, under the percent, bilingual, false-flag caution.
CAUTION_ZH = "這個數字會出錯。不是以英語為母語、或中英夾雜的文章，特別容易被看成 AI。它不是學校的結果，也不代表可以交功課。"
CAUTION_EN = (
    "This number can be wrong. Writing that is not native English, or that mixes languages, "
    "is easier to misread as AI. It is not a school result, and it does not mean the work is ready to hand in."
)

# A17-02: upload replay is normalize_essay(extracted), not a PDF/DOCX/PPTX facsimile.
LAYOUT_MAY_DIFFER_ZH = "排版可能同原本檔案唔一樣"
LAYOUT_MAY_DIFFER_EN = "Layout may differ from the original file."

# A17-16: accessible name on a highlight. Readable without color. Not a school finding.
HL_SUSPICIOUS_ZH = "可疑（來源：{source}）"
HL_SUSPICIOUS_EN = "Suspicious (source: {source})"

REPLAY_REASONS_TITLE_ZH = "各來源的理由"
REPLAY_REASONS_TITLE_EN = "Reasons by source"

APP_TITLE = "ai-check"
ACK_BUTTON = "我明白／I understand"

REFUSAL_ZH = "這裡不會改寫你的文章，不會把它改成看起來像人手寫的，也不會教你把數字壓低或避過檢查。"
REFUSAL_EN = (
    "This tool will not rewrite a draft, will not restyle it to imitate a person, "
    "and will not explain how to push the percent down or avoid detection."
)

GATE_ZH = "還沒有作業要求之前，不會給功課提示。請貼上至少 40 字，或上傳 .txt、.md、.pdf 並成功讀出文字。"
GATE_EN = "Homework tips stay off until assignment rules are present (at least 40 characters, or a .txt, .md, or .pdf text extract)."

PDF_FAIL_ZH = "這份 PDF 抽不出可用文字。請改為貼上作業要求。"
PDF_FAIL_EN = "No usable text came out of this PDF. Paste the assignment rules instead."

ESSAY_HINT_ZH = "可一次選多份。每份讀取成功後顯示為芯片，內容用於估算，不會貼進框內。同一區最多 8 份。舊版 .doc（1997–2003）與 .ppt（1997–2003）不支援。"
ESSAY_HINT_EN = "Several files can be chosen at once. Each file that is read appears as a chip and is used for the estimate. Text is not pasted into the box. At most 8 files in this section. Legacy .doc (1997–2003) and .ppt (1997–2003) are not supported."

RULES_FILE_HINT_ZH = "可一次選多份。每份讀取成功後顯示為芯片，內容用於功課提示，不會貼進框內。同一區最多 8 份。"
RULES_FILE_HINT_EN = "Several files can be chosen at once. Each file that is read appears as a chip and is used for homework tips. Text is not pasted into the box. At most 8 files in this section."

ESSAY_EMPTY_ZH = "這份檔案抽不出文字，所以不會估算。請改為貼上草稿。"
ESSAY_EMPTY_EN = "No text was extracted, so nothing was estimated. Paste the draft instead."

ESSAY_FAIL_ZH = "這份檔案抽不出文字，所以不會估算。請改為貼上草稿。"
ESSAY_FAIL_EN = "No text came out of this file, so nothing was estimated. Paste the draft instead."

ESSAY_LARGE_ZH = "檔案超過 5MB，所以不會估算。"
ESSAY_LARGE_EN = "The file is over 5MB, so nothing was estimated."

ESSAY_TYPE_ZH = "只接受 .txt、.md、PDF、Word（.docx）或 PowerPoint（.pptx）。"
ESSAY_TYPE_EN = "Only .txt, .md, PDF, Word (.docx), or PowerPoint (.pptx) files are accepted."

ESSAY_LEGACY_DOC_ZH = "舊版 .doc 抽不出文字，所以不會估算。請另存為 .docx，或改為貼上草稿。"
ESSAY_LEGACY_DOC_EN = "Legacy .doc files are not extracted, so nothing was estimated. Save as .docx or paste the draft."

ESSAY_LEGACY_PPT_ZH = "舊版 .ppt 抽不出文字，所以不會估算。請另存為 .pptx，或改為貼上草稿。"
ESSAY_LEGACY_PPT_EN = "Legacy .ppt files are not extracted, so nothing was estimated. Save as .pptx or paste the draft."

COST_LINE_ZH = (
    "預設路徑在這部機器上免費（ZERO_COST，L0）。"
    "L1 只用你已經放在磁碟上的模型，本程式不會自動下載。"
    "L2 使用你自己的金鑰，費用由你的供應商向你收取。"
    "伺服器不把金鑰寫入紀錄。金鑰只留在這個分頁的輸入框，重新整理後即消失。"
    "這不是 PDPO 等級的加密儲存。"
)
COST_LINE_EN = (
    "The default path is free on this machine (ZERO_COST, L0). "
    "L1 uses a model you already installed on disk; this app does not download one. "
    "L2 uses your own key and your provider bills you. "
    "The server does not write keys into logs. The key stays in this tab’s field and is gone after refresh. "
    "This is not PDPO-grade encrypted storage."
)

# Settings no longer carry the method wall; the explanation belongs to /about (ABOUT_GUIDE_*).
LADDER_NOTE_ZH = ""
LADDER_NOTE_EN = ""

NOT_A_PRODUCT_PASS_ZH = (
    "非正式產品／非校方認證：這個程式只是你改草稿時的私人參考工具，"
    "不是正式產品，也不是學校的 Moodle／Turnitin 結果。"
)
NOT_A_PRODUCT_PASS_EN = (
    "Not a formal product, not school-certified: this program is only a private reference while you revise a draft. "
    "It is not a finished product, and it is not your school’s Moodle or Turnitin result."
)

# Plain-language guide and terms shown on /about. Traditional Chinese is the primary text.
# These sentences are not a solicitor’s advice and do not remove liability the law forbids waiving.
ABOUT_GUIDE_ZH: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "兩件事",
        (
            "這個程式有兩個功能：AI 檢查率和核對。頁面上方的兩個分頁一次只顯示其中一個；「文章草稿」和「作業要求」放在分頁外面，切換分頁不會清走草稿。兩個功能都不是學校的結果。",
            "AI 檢查率：按一次就得出一個百分比。它以這部電腦的估算為底，再由背後的 Check 信號加強；你在設定選了專業偵測或輔助檢查，也會一併計入。核對（實驗性）：把文字裡的主張逐條對照你貼上的來源，標出每條的狀態；核對的結果不會改動 AI 檢查率。",
        ),
    ),
    (
        "點用 AI 檢查率",
        (
            "第一步：在「文章草稿」貼上或上傳草稿；第一次使用時，讀完提示再按「我明白」。第二步：在「AI 檢查率」分頁按「估算 AI 檢查率」。上面會出現一個百分比，例如 26.8；只有剛好滿額才顯示 100。",
            "這部電腦的估算預設不收費。它看句子長短勻不勻、套語多不多、段落和標點的節奏整不整齊。數字越高，只表示文章讀起來更均勻、更像常見套語；它不是「這篇文章有幾成由 AI 寫成」。本機方法代號見 README。",
            "同一個按鈕會在背後跑 Check（實驗性）：看草稿有沒有幾類 AI 痕跡信號（格式痕跡、已知浮水印家族、統計風格、內容空泛程度、模型讀數），得出「低」「中／不確定」「高似 AI」其中一級。量到的信號足夠時，這三級分別當作 25、55、85 計入 AI 檢查率，並在結果裡列成「Check 信號」。這三個數只是換算用的參考值，不是「有幾成由 AI 寫成」，也不是學校的分數。",
            "如果量到的信號不夠，畫面會寫「訊號不足，唔代表低風險」。這時 Check 不計入 AI 檢查率，數字只由其餘來源得出；意思是這次沒有足夠信號下判斷，不是說文章低風險，也不是說可以交。現時 Check 只接上部分信號，所以常常會見到這句。",
            "想多看幾個來源，可以在設定裡選專業偵測（最多兩家）或輔助檢查；每一個來源的讀數都會各自列出。有可用的 Check 信號或其他來源時，上面改成綜合風險參考分（非正式認證）：本機估算佔一成，其餘九成由 Check 信號和其他來源平分；來源相差 30 個百分點或以上，而又有可用的專業偵測時，改跟專業偵測的平均，並顯示「來源差異較大」。任何一家已選來源失敗，或 Check 本身出錯，整次估算標成失敗，不會用別的數字頂替。",
            "文章太短或標點很少時，畫面會寫證據不足，並給一個上下可能差多少的幅度；那不是學校公布的誤差範圍。",
            "Check 不能當法律證據，不能證明作者是誰或由 AI 寫成，不保證找得到所有浮水印，也不是學校的判定。",
            "如果你同時在「作業要求」貼上至少 40 字，或上傳 .txt、.md、.pdf 並成功讀出文字，就會出現功課提示。提示只談過程、結構，以及草稿有沒有對上要求裡的某一點；它不會代你改寫，也不會教你把數字壓低或避開學校的檢查。模型可能講錯或漏掉要求；提示不是老師的評語，也不是學術意見。",
        ),
    ),
    (
        "點用核對",
        (
            "第一步：按上面的「核對」分頁。第二步：在「要核對的文字」貼上你想核對的句子或段落。第三步：在「你的來源」貼上來源原文；多份來源之間用單獨一行 --- 分隔。第四步：選來源類型（套用到所有貼上的來源），可選填來源日期。第五步：按「執行 Verify（實驗性）」。",
            "核對會把文字拆成一條條主張，每條標成四種狀態之一：有支援、有反證、證據不足、有爭議。意見或問題會標成非事實主張；意思不清的會暫停判斷。畫面另列各狀態的數量。",
            "核對不會上網搜尋，只對照你貼上的來源；它沒有總體可信分數，不會把各條合成一個百分比，也不會改動 AI 檢查率。單一社群貼文或 AI 回答不算獨立來源。核對不偵測 AI，也不是法律上的核證。",
        ),
    ),
    (
        "誠實同限制",
        (
            "本頁下面「請同時記住這五點」必須同時成立，請先讀完。使用限制、費用和免責聲明在本頁較後位置。",
            "AI 檢查率下面固定有三樣提醒：一句「這是這部電腦估的 AI 率，不是學校的檢查結果」，說明數字從哪裡來；一段誤判提醒，說明非母語或中英夾雜的文章特別容易被看成 AI，數字也不代表可以交功課；合併多個來源時還有「綜合風險參考分（非正式認證）」標籤，說明那只是參考，不是準確率認證。",
            "不要只用任何一個數字或狀態，決定交不交、改不改，或判斷某個人有沒有作弊。",
        ),
    ),
    (
        "設定同金鑰",
        (
            "設定裡的專業偵測和輔助檢查預設都是「不使用」。選了一家之後，才會出現要填的欄；沒有填完整就不會連線。文章短過你設的最短字數就不會送去專業偵測；預設 255 字，是 Copyleaks 文件要求的最短長度，不是準確率保證。",
            "GPTZero 和 Copyleaks 用你自己的帳號。本地模型只接受這部電腦自己的 127.0.0.1、localhost 或 ::1；雲端位址要用 https，並且要有金鑰。這個程式不會替你下載模型；模型權重和帳號是否容許你這樣用，要你自己確認。",
            "未選任何雲端服務時，AI 檢查率在這部電腦上計算，不會為此呼叫付費介面。你一旦選了雲端服務，草稿、作業要求和上傳檔案裡抽出的文字就會離開這部電腦，送到那一家的伺服器。之後怎樣保存、用作訓練或再轉移，由那一家的條款和私隱政策決定，不是由這個程式決定。",
            "金鑰只留在這個分頁的輸入框。重新整理頁面就會清掉。程式不會把金鑰寫進伺服器紀錄，也不會放進瀏覽器的長期儲存。這仍然不是《個人資料（私隱）條例》（香港法例第486章）所說的加密儲存，也不表示你已經完成法例要求的通知或同意。草稿裡如果有姓名、學號、成績或其他個人資料，送出之前應先自行刪去。",
        ),
    ),
)
ABOUT_LIMITS_ZH: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "使用限制",
        (
            "你只可把本程式當作自己改草稿時的私人參考。你要同時遵守學校的人工智能和學術誠信規則，以及你所在地的法律。",
            "不可以把 AI 率、專業偵測或輔助檢查的結果，當成作弊證據、紀律處分、評分、錄取、僱用、解僱，或向任何人或機構指控別人的依據。不可以把它交給學校，並說成 Moodle、Turnitin 或其他官方報告。不可以把它印成或說成有準確率認證的鑑定。",
            "不可以叫本程式代寫、改寫全文、把文章改成像另一個人寫的，或教你降低偵測數字、避開學校檢查。程式遇到這類要求會拒絕。你也不可以改程式來做這些事，再把結果說成是本程式的正式功能。",
            "不可以把別人的私隱資料、未獲授權的文章，或你無權使用的模型、金鑰、帳號接進來。第三方服務的帳號被停用、超額或被收取費用，由你和該公司處理。",
            "本程式不是給未滿 13 歲的兒童用來收集個人資料的。未成年學生使用前，應先符合學校規則，並由家長或監護人讀過這些限制。",
        ),
    ),
    (
        "費用",
        (
            "預設的 AI 率在這部電腦上不收費。你自己填上的金鑰，費用由該供應商向你收取。NVIDIA 免費額度以每分鐘 40 次請求為上限，程式會在達到上限前停止，不再送出。Copyleaks 的真實檢查會使用你的額度，不是試用沙盒。",
            "供應商改價、停機、拒絕請求或回傳錯誤時，本程式不會用另一個數字假裝成功。你應自行保留帳單和帳號設定的紀錄。",
        ),
    ),
    (
        "免責聲明與責任限制",
        (
            "以下是使用條款的一部分，不是律師向你提供的法律意見。版權人見本倉庫 LICENSE：Copyright (c) 2026 Chi Pan WA。作者不是你的律師、不是你的學校、也不是任何偵測公司的代表。不要依賴本程式做會影響學業、紀律或名譽的決定。本聲明不能保證沒有人興訟，也不能保證法院會接受每一句。",
            "本程式和說明依 MIT 授權按現狀提供，沒有任何明示或默示保證，包括準確率、適銷性、適合某一用途、不侵權、不中斷，以及與任何學校、僱主或偵測服務的結果一致。AI 率、概率、標籤和「不確定」都可能錯誤。你自願使用，並自行承擔學業處分、分數損失、延遲交件、名譽損害、帳號停用、第三方收費，以及資料離開這部電腦之後的風險。",
            "在適用法律允許的最大範圍內，版權人、作者和貢獻者無須就任何直接、間接、附帶、特殊、懲罰性或後果性的損害負責。這些損害包括利潤、資料、商譽、學業後果、紀律後果，以及第三方向你或向作者提出的索賠，不論依合約、侵權或其他法律理由提出，即使已被告知可能發生。",
            "法律不允許用合約除掉的責任，本條款不會除掉。這包括欺詐，以及《管制免責條款條例》（香港法例第71章）和其他強制性條文所保留的責任。某句若被有管轄權的法院判定不能執行，其餘句子仍然有效。",
            "若因為你使用、展示、轉發或依賴本程式的結果，導致第三方向版權人或貢獻者提出索賠、起訴或要求賠償，你同意在法律允許的範圍內自行處理，並補償他們因此合理付出的損失和費用。你和第三方服務之間的合約，由你和該公司負責。",
            "本條款以香港特別行政區法律解釋。條款日期是 2026-10-10。程式或說明更新之後，你繼續使用，即表示你接受當時說明頁和倉庫 TERMS.md 裡的版本。按「我明白」或繼續估算，表示你已讀過說明頁的五點、使用限制和本免責聲明。",
        ),
    ),
)
ABOUT_GUIDE_EN: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Two features",
        (
            "This program has two features: the AI check rate and Verify. The two tabs at the top show one of them at a time; “Draft” and “Assignment requirements” sit outside the tabs, so switching tabs does not clear your draft. Neither feature is a school result.",
            "The AI check rate gives one percentage per run. It starts from the estimate made on this computer and is strengthened by the Check signals behind it; professional detection or an auxiliary check you pick in settings is counted too. Verify (experimental) splits text into claims and compares each one with the sources you paste; its results do not change the AI check rate.",
        ),
    ),
    (
        "How to use the AI check rate",
        (
            "Step 1: paste or upload your draft under “Draft”; on first use, read the notice and choose “I understand”. Step 2: on the “AI check rate” tab, choose “Estimate AI check rate”. A percentage appears above, such as 26.8; only a full reading is shown as 100.",
            "The estimate made on this computer costs nothing by default. It looks at how even the sentences are, how often stock phrases appear, and how regular the paragraphs and punctuation feel. A higher number only means the draft reads more evenly and more like common stock phrasing; it is not the share of the draft written by AI. The on-device method name is in the README.",
            "The same button runs Check (experimental) behind the number. Check looks for several kinds of AI-trace signals in the draft (format traces, known watermark families, statistical style, content vagueness, model reading) and lands on one of three levels: low, mid / uncertain, or high AI-like. When enough signals were measured, those levels count as 25, 55, and 85 in the AI check rate, and the result lists them as “Check signals”. These three numbers are only conversion values. They are not the share of the draft written by AI, and they are not a school score.",
            "If too few signals were measured, the screen says “Not enough signals — this does not mean low risk”. Check is then left out of the AI check rate, and the number comes only from the other sources. It means there was not enough to judge this time. It does not mean the draft is low risk, and it does not mean the draft is ready to hand in. Check has only some of its signals connected for now, so you will often see this line.",
            "To see more sources, pick professional detection (up to two) or an auxiliary check in settings; each source’s reading is listed on its own. When Check signals or another source return a usable number, the figure above becomes a combined risk reference only (not a formal certification): the on-device estimate counts for one tenth, and the Check signals and the other sources share the remaining nine tenths equally. When usable sources differ by 30 percentage points or more and a professional detector is usable, the figure follows the professional detectors’ average and “Sources differ widely” is shown. If any selected source fails, or Check itself errors, the whole estimate is marked as failed; no other number is put in its place.",
            "A short draft, or one with little punctuation, is marked as thin evidence and given a span; that span is not a school tool’s error range.",
            "Check is not legal evidence, cannot show who wrote a text or that AI wrote it, does not promise to find every watermark, and is not a school decision.",
            "If you also put at least 40 characters under “Assignment requirements”, or upload a .txt, .md, or .pdf whose text is read, homework tips appear. Tips cover process, structure, and whether the draft meets one stated requirement. They do not rewrite the draft and do not explain how to push the number down or get around a school integrity process. A model can be wrong or miss a requirement; a tip is not a teacher’s comment and not academic advice.",
        ),
    ),
    (
        "How to use Verify",
        (
            "Step 1: open the “Verify” tab at the top. Step 2: paste the sentences or paragraphs you want checked under “Text to verify”. Step 3: paste the source text under “Your sources”; put a line containing only --- between sources. Step 4: pick the source type (it applies to every pasted source) and, if you know it, the source date. Step 5: choose “Run Verify (experimental)”.",
            "Verify splits the text into claims and gives each one of four states: supported by a pasted source, contradicted by a pasted source, not enough evidence, or disputed. Opinions and questions are marked as not a factual claim; unclear claims are stopped. A count of each state is shown too.",
            "Verify does not search the web; it only compares against the sources you paste. It has no overall credibility score, never blends the claims into one percentage, and does not change the AI check rate. A single community post or AI answer does not count as an independent source. Verify does not detect AI, and it is not legal verification.",
        ),
    ),
    (
        "Honesty and limits",
        (
            "The “Five points that all apply” below must all hold; read them first. The use limits, fees, and disclaimer come later on this page.",
            "Three reminders always sit under the AI check rate: the line “This is this computer’s AI rate. It is not your school’s check.”, which says where the number comes from; a false-flag caution, which says writing that is not native English or that mixes languages is easier to misread as AI and that the number does not mean the work is ready to hand in; and, when several sources are combined, the label “Combined risk reference only (not a formal certification)”, which says the figure is only a reference and not an accuracy certification.",
            "Do not use any single number or state to decide whether to hand work in or revise it, or to decide that a person cheated.",
        ),
    ),
    (
        "Settings and keys",
        (
            "Professional detection and the auxiliary check both start on “Do not use”. Fields appear only after you pick a provider; an incomplete form is not contacted. A draft shorter than the minimum you set is not sent to professional detection; the default of 255 characters is the documented Copyleaks minimum, not an accuracy guarantee.",
            "GPTZero and Copyleaks use your own account. A local model must be at 127.0.0.1, localhost, or ::1 on this computer; a cloud address must be https and must include a key. This app does not download a model. You must confirm that you are allowed to use the weights and the account.",
            "With no cloud service selected, the AI check rate is computed on this computer and no paid API is called for it. If you pick a cloud service, the draft, the assignment requirements, and text extracted from uploaded files leave this computer and go to that service. What happens after that is governed by that service’s terms and privacy policy, not by this program.",
            "A key stays in this tab’s field. Refreshing clears it. The server does not write keys into logs or into the browser’s long-term storage. This is still not encrypted storage under the Personal Data (Privacy) Ordinance (Cap. 486 of the Laws of Hong Kong), and it does not mean you have given any notice or consent that ordinance requires. Remove names, student numbers, grades, and other personal data before you send a draft.",
        ),
    ),
)
ABOUT_LIMITS_EN: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Use limits",
        (
            "Use this program only as a private reference while you revise your own draft. You must follow your school’s AI and integrity rules and the law where you are.",
            "Do not use the AI rate, a professional-detection result, or an auxiliary check as evidence of cheating, as a basis for discipline, marking, admission, hiring, or dismissal, or as a basis for accusing any person or institution. Do not give it to a school and describe it as a Moodle, Turnitin, or other official report. Do not present it as a certified appraisal.",
            "Do not ask the program to ghostwrite, rewrite a whole draft, restyle a draft to imitate another person, or explain how to push a detector’s number down or get around a school integrity process. Those requests are refused. Do not modify the program to do those things and then describe the result as an official feature.",
            "Do not connect another person’s private data, a text you are not allowed to use, or a model, key, or account you are not allowed to use. A suspended account, an over-limit bill, or a charge from a third-party service is between you and that company.",
            "This program is not for collecting personal data from children under 13. A younger student should meet the school’s rules, and a parent or guardian should read these limits first.",
        ),
    ),
    (
        "Fees",
        (
            "The default AI rate costs nothing on this computer. A key you type is billed by that provider to you. The NVIDIA free allowance stops at 40 requests a minute, and the program stops before sending past that cap. A real Copyleaks check uses your credits; it is not a sandbox run.",
            "If a provider changes a price, goes offline, refuses a call, or returns an error, this program does not pretend that another number succeeded. Keep your own record of bills and account settings.",
        ),
    ),
    (
        "Disclaimer and limit of liability",
        (
            "The following is part of the terms of use. It is not legal advice to you. The copyright holder is named in LICENSE: Copyright (c) 2026 Chi Pan WA. The author is not your lawyer, not your school, and not a representative of any detector company. Do not rely on this program for a decision that can affect studies, discipline, or reputation. This notice cannot promise that nobody will sue, and it cannot promise that a court will accept every sentence.",
            "The program and these notes are provided as is under the MIT License, without any warranty of any kind, express or implied, including accuracy, merchantability, fitness for a particular purpose, non-infringement, uninterrupted operation, or agreement with any school, employer, or detector. The AI rate, a probability, a label, and “uncertain” can all be wrong. You use the program voluntarily and you bear the risk of academic penalties, lost marks, late submission, harm to reputation, a closed account, third-party charges, and what happens to text after it leaves this computer.",
            "To the maximum extent permitted by applicable law, the copyright holder, the author, and contributors are not liable for any direct, indirect, incidental, special, punitive, or consequential damages. That includes profits, data, goodwill, academic consequences, disciplinary consequences, and claims by a third party against you or against the author, whether in contract, tort, or any other theory, even if the possibility was known.",
            "Liability that the law does not allow a contract to remove is not removed. That includes fraud and liability preserved by the Control of Exemption Clauses Ordinance (Cap. 71 of the Laws of Hong Kong) and by other mandatory rules. If a court with jurisdiction holds one sentence unenforceable, the other sentences remain.",
            "If your use, display, forwarding, or reliance on a result leads a third party to claim against, sue, or seek payment from the copyright holder or a contributor, you will, to the extent the law allows, deal with that claim and cover their reasonable losses and costs. Your contract with a third-party service is between you and that company.",
            "These terms are read under the law of the Hong Kong Special Administrative Region. The terms are dated 2026-10-10. If the program or the notes change, continuing to use them means you accept the version then shown on the about page and in TERMS.md. Choosing “I understand” or continuing to estimate means you have read the five points, the use limits, and this disclaimer.",
        ),
    ),
)

# Use-surface glosses (ENGSPEC-014 DELTA-001 §1): at most 5 Chinese characters / 3 English words,
# empty preferred. Feature intros and how-to live on /about. ES13-IR-03: never "full Check".
# ENGSPEC-015: exactly two exclusive entries; Check reads inside the AI check rate panel.
AI_CHECK_RATE_TITLE_ZH = "AI 檢查率"
AI_CHECK_RATE_TITLE_EN = "AI check rate"
AI_CHECK_RATE_BLURB_ZH = ""
AI_CHECK_RATE_BLURB_EN = ""
# Check signals are a risk reference row under the AI check rate, never a school score.
CHECK_SIGNALS_ROW_ZH = "Check 信號"
CHECK_SIGNALS_ROW_EN = "Check signals"
DETAILS_TITLE_ZH = "明細"
DETAILS_TITLE_EN = "Details"
# The experimental / partial-signal phase note is explained on /about, not on the use surface.
CHECK_PHASE_ZH = ""
CHECK_PHASE_EN = ""

VERIFY_ENTRY_TITLE_ZH = "核對"
VERIFY_ENTRY_TITLE_EN = "Verify"
VERIFY_ENTRY_BLURB_ZH = "對來源"
VERIFY_ENTRY_BLURB_EN = "against sources"

SHORT_TEXT_CAUTION_PRIMARY_ZH = "呢篇文偏短，呢個百分比信心較低，參考價值有限。"
SHORT_TEXT_CAUTION_PRIMARY_EN = (
    "This text is short, so this percentage has low confidence and limited reference value."
)
SHORT_TEXT_CAUTION_SUPPORTING_ZH = "呢個分數係綜合風險參考分（非正式認證），唔係校方或官方判斷。"
SHORT_TEXT_CAUTION_SUPPORTING_EN = (
    "This score is a combined risk reference (not an official certification). "
    "It is not a school or official determination."
)

CONFIDENCE_NOTE_ZH = "參考幅度 ±{band}（短文或標點很少時較寬）。這不是校方的誤差範圍。"
CONFIDENCE_NOTE_EN = "Indicative span ±{band} (wider on short or lightly punctuated text). This is not a school tool’s error range."
