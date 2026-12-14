# 使用條款、使用限制與免責聲明

日期：2026-10-10

本文件適用於 ai-check 這個程式、它的說明，以及倉庫裡的相關文件。本地執行時，同一套內容顯示在說明頁 `/about`。版權人見 `LICENSE`：Copyright (c) 2026 Chi Pan WA。

本文件不是律師向你提供的法律意見。作者不是你的律師，不是你的學校，也不是任何偵測公司的代表。它不能保證沒有人興訟，也不能保證法院會接受每一句。不要依賴本程式做會影響學業、紀律或名譽的決定。

按說明頁的「我明白」，或在讀過本文件之後繼續使用，即表示你接受當時的說明頁和本文件。

## 1. 這個程式是什麼

最上面的小數叫 AI 率。它是這部電腦用公開方法 `local_heuristic_v0` 算出來的：句子長短勻不勻、套語多不多、段落和標點的節奏像不像很整齊。數字越高，只表示文章讀起來更均勻、更像常見套語。它不是「這篇文章有幾成由 AI 寫成」，也不是學校、老師或任何偵測公司的正式結果。

小數通常留一位。只有剛好滿額時才顯示 100。文章太短或標點很少時，畫面會寫證據不足，並給一個上下幅度。那個幅度不是學校公布的誤差範圍。

這個數字會出錯。不是以英語為母語的文章、中英夾雜的文章、很正式的學術句子，都可能被看成偏高。不要只用這一個數字決定交不交、改不改，或判斷某個人有沒有作弊。

這個數字不是學校的偵測結果，不是不當行為的判定，也不是準確率認證。

## 2. 專業偵測與輔助檢查

兩項都預設「不使用」。你選了一家，文章才會送到那一家。可選的連線包括 GPTZero、Copyleaks、本地模型、OpenAI、Anthropic、Google 和 NVIDIA。各家結果仍分開列出。匯出欄 `independent_ai_risk_percent` 是本機的 raw L0，不把各層平均進該欄；`lane_a.fused_percent` 恆為 null。你選了可用的外部來源之後，主畫面可以改為綜合風險參考分（非正式認證）：本機估算佔一成，其餘可用來源佔九成。可用來源（含本機估算）相差 30 個百分點或以上，而且至少有一家可用的專業偵測時，主畫面改跟那些專業偵測的平均，並顯示差異。任何一家已選來源失敗或沒有可用數字時，主畫面標成失敗，不會改標成本機估算成功。這不是學校結果。

輔助檢查在你提供作業要求之後，還會給功課提示。提示只談過程、結構，以及草稿有沒有對上要求裡的某一點。它不會代寫，不會把文章改成看起來像另一個人寫的，也不會教你把偵測數字壓低或避開學校的檢查。模型可能講錯。提示不是老師的評語，也不是可以提交的保證。

文章短過你設的最短字數就不會送去專業偵測。預設 255 字，是 Copyleaks 文件的下限，不是準確率保證。功課提示要有至少 40 字的作業要求，或成功抽出的文字。

## 3. 資料、金鑰與第三方

只計算 AI 率時，計算留在這部電腦，不會為了這個小數去呼叫付費介面。你一旦選擇雲端服務，草稿、作業要求，以及從上傳檔案抽出的文字，就會離開這部電腦，送到那一家。之後如何保存、是否用作訓練，由那一家的條款和私隱政策決定。

本地位址只接受 127.0.0.1、localhost 或 ::1。雲端位址要用 https，並且要有金鑰。本程式不會替你下載模型。你要自行確認有權使用該模型和該帳號。

金鑰只留在這個分頁。重新整理就會清掉。程式不會把金鑰寫進伺服器紀錄，也不會放進瀏覽器的長期儲存。這仍然不是《個人資料（私隱）條例》（香港法例第486章）所說的加密儲存，也不表示你已經完成該條例要求的通知或同意。送出前應刪去姓名、學號、成績和其他個人資料。

## 4. 使用限制

你只可把本程式當作自己改草稿時的私人參考。你要同時遵守學校的人工智能和學術誠信規則，以及你所在地的法律。

你不可以：

- 把 AI 率、專業偵測或輔助檢查的結果，當成作弊證據、紀律處分、評分、錄取、僱用、解僱，或向任何人或機構指控別人的依據。
- 把它交給學校，並說成 Moodle、Turnitin 或其他官方報告，或說成有準確率認證的鑑定。
- 叫本程式代寫、改寫全文、把文章改成像另一個人寫的，或教你降低偵測數字、避開學校檢查。你也不可以改程式來做這些事，再把結果說成是本程式的正式功能。
- 接上別人的私隱資料、你無權使用的文章，或你無權使用的模型、金鑰、帳號。

本程式不是給未滿 13 歲的兒童用來收集個人資料的。未成年學生使用前，應先符合學校規則，並由家長或監護人讀過這些限制。

## 5. 費用

預設的 AI 率在這部電腦上不收費（ZERO_COST）。你自己填上的金鑰，費用由該供應商向你收取。NVIDIA 免費額度以每分鐘 40 次請求為上限，程式會在達到上限前停止。Copyleaks 的真實檢查會使用你的額度，不是試用沙盒。供應商改價、停機或回傳錯誤時，本程式不會用另一個數字假裝成功。

## 6. 免責聲明與責任限制

本程式和說明依 MIT 授權按現狀提供，沒有任何明示或默示保證，包括準確率、適銷性、適合某一用途、不侵權、不中斷，以及與任何學校、僱主或偵測服務的結果一致。AI 率、概率、標籤和「不確定」都可能錯誤。你自願使用，並自行承擔學業處分、分數損失、延遲交件、名譽損害、帳號停用、第三方收費，以及資料離開這部電腦之後的風險。

在適用法律允許的最大範圍內，版權人、作者和貢獻者無須就任何直接、間接、附帶、特殊、懲罰性或後果性的損害負責。這些損害包括利潤、資料、商譽、學業後果、紀律後果，以及第三方向你或向作者提出的索賠，不論依合約、侵權或其他法律理由提出，即使已被告知可能發生。

法律不允許用合約除掉的責任，本條款不會除掉。這包括欺詐，以及《管制免責條款條例》（香港法例第71章）和其他強制性條文所保留的責任。某句若被有管轄權的法院判定不能執行，其餘句子仍然有效。

若因為你使用、展示、轉發或依賴本程式的結果，導致第三方向版權人或貢獻者提出索賠、起訴或要求賠償，你同意在法律允許的範圍內自行處理，並補償他們因此合理付出的損失和費用。你和第三方服務之間的合約，由你和該公司負責。

## 7. 適用法律

本條款以香港特別行政區法律解釋。程式或本文件更新之後，你繼續使用，即表示你接受當時說明頁和本文件的版本。

---

# Terms of use, limits, and disclaimer

Dated 2026-10-10.

These terms cover the ai-check program, its about page, and the notes in this repository. The same limits are shown at `/about` when the program is running. The copyright holder is named in `LICENSE`: Copyright (c) 2026 Chi Pan WA.

This document is not legal advice. The author is not your lawyer, not your school, and not a representative of any detector company. It cannot promise that nobody will sue, and it cannot promise that a court will accept every sentence. Do not rely on this program for a decision that can affect studies, discipline, or reputation.

Choosing “I understand” on the about page, or continuing to use the program after reading this file, means you accept the version then in force.

## 1. What the program is

The large decimal is an AI rate from `local_heuristic_v0` on this computer. It looks at evenness of sentences, stock phrases, and regular paragraph and punctuation rhythm. A higher number means the draft reads more evenly and more like common stock phrasing. It is not the share of the draft written by AI, and it is not an official result from a school, a teacher, or a detector company.

The decimal usually keeps one place. A full reading is shown as 100. A short draft, or one with little punctuation, is marked as thin evidence and given a span. That span is not a school tool’s error range.

The number can be wrong. Writing that is not native English, that mixes languages, or that is formally academic can score high. Do not use this one number to decide whether to hand work in, or to decide that a person cheated.

This number is not your school’s detector result, not a misconduct finding, and not an accuracy certification.

## 2. Professional detection and the auxiliary check

Both start off. The draft is sent only after you pick a provider: GPTZero, Copyleaks, a local model, OpenAI, Anthropic, Google, or NVIDIA. Each result stays listed on its own. The export field `independent_ai_risk_percent` is the on-device raw L0 and does not average the layers into that field; `lane_a.fused_percent` is always null. After you select a usable external source, the number on the main screen can become a combined risk reference only (not a formal certification): the on-device estimate counts for one tenth, and the other usable sources share the remaining nine tenths. When usable sources (including the on-device estimate) differ by 30 percentage points or more and at least one professional detector is usable, the main screen follows the average of those professional detectors and shows the difference. If any selected source fails or has no usable number, the main screen is marked failed and is not relabeled as a successful on-device estimate. It is not a school result.

The auxiliary check also writes homework tips after you supply assignment rules. Tips cover process, structure, and whether the draft meets one stated requirement. The tool does not ghostwrite, does not restyle a draft to imitate another person, and does not explain how to push a detector’s number down or get around a school integrity process. A model can be wrong. A tip is not a teacher’s comment and not a promise that the work can be handed in.

Text shorter than the minimum is not sent to professional detection. The default of 255 characters is the documented Copyleaks minimum, not an accuracy guarantee. Homework tips need at least 40 characters of assignment rules, or a successful text extract.

## 3. Data, keys, and third parties

The AI rate alone stays on this computer and does not call a paid API for that decimal. If you pick a cloud service, the draft, the assignment rules, and text extracted from uploaded files leave this computer. What happens next is governed by that service’s terms and privacy policy.

A local address must be 127.0.0.1, localhost, or ::1. A cloud address must be https and must include a key. This program does not download a model. You must confirm that you may use the weights and the account.

A key stays in the browser tab and clears on refresh. The server does not write keys into logs or into long-term browser storage. This is not encrypted storage under the Personal Data (Privacy) Ordinance (Cap. 486 of the Laws of Hong Kong), and it does not mean you have given any notice or consent that ordinance requires. Remove names, student numbers, grades, and other personal data before you send a draft.

## 4. Use limits

Use this program only as a private reference while you revise your own draft. Follow your school’s AI and integrity rules and the law where you are.

You must not:

- use the AI rate, a professional-detection result, or an auxiliary check as evidence of cheating, or as a basis for discipline, marking, admission, hiring, dismissal, or an accusation against any person or institution;
- give it to a school and describe it as a Moodle, Turnitin, or other official report, or as a certified appraisal;
- ask it to ghostwrite, rewrite a whole draft, restyle a draft to imitate another person, or explain how to push a detector’s number down or get around a school integrity process, or modify the program to do those things and then call the result an official feature;
- connect another person’s private data, a text you are not allowed to use, or a model, key, or account you are not allowed to use.

This program is not for collecting personal data from children under 13. A younger student should meet the school’s rules, and a parent or guardian should read these limits first.

## 5. Fees

The default AI rate costs nothing on this computer (ZERO_COST). A key you type is billed by that provider to you. The NVIDIA free allowance stops at 40 requests a minute. A real Copyleaks check uses your credits and is not a sandbox run. If a provider changes a price, goes offline, or returns an error, this program does not pretend that another number succeeded.

## 6. Disclaimer and limit of liability

The program and these notes are provided as is under the MIT License, without any warranty of any kind, express or implied, including accuracy, merchantability, fitness for a particular purpose, non-infringement, uninterrupted operation, or agreement with any school, employer, or detector. The AI rate, a probability, a label, and “uncertain” can all be wrong. You use the program voluntarily and you bear the risk of academic penalties, lost marks, late submission, harm to reputation, a closed account, third-party charges, and what happens to text after it leaves this computer.

To the maximum extent permitted by applicable law, the copyright holder, the author, and contributors are not liable for any direct, indirect, incidental, special, punitive, or consequential damages. That includes profits, data, goodwill, academic consequences, disciplinary consequences, and claims by a third party against you or against the author, whether in contract, tort, or any other theory, even if the possibility was known.

Liability that the law does not allow a contract to remove is not removed. That includes fraud and liability preserved by the Control of Exemption Clauses Ordinance (Cap. 71 of the Laws of Hong Kong) and by other mandatory rules. If a court with jurisdiction holds one sentence unenforceable, the other sentences remain.

If your use, display, forwarding, or reliance on a result leads a third party to claim against, sue, or seek payment from the copyright holder or a contributor, you will, to the extent the law allows, deal with that claim and cover their reasonable losses and costs. Your contract with a third-party service is between you and that company.

## 7. Governing law

These terms are read under the law of the Hong Kong Special Administrative Region. If the program or this file changes, continuing to use them means you accept the version then shown on the about page and in this file.
