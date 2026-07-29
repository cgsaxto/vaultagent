# L2 對外論述 Talking Points

> **內部使用，不對外發布。** 本文件供 Axto 與潛在使用者、合作者或技術社群談 VaultAgent L2 Tool-Output Auditor 時使用；不進 README，也不作為 benchmark 數字的新真相來源。

## 使用目的與真相來源

這份文件只規範「怎麼講」，不重新定義測試結果。引用前依下列順序核對：

1. 當前 L2 矩陣與樣本數：`docs/SECURITY_BENCHMARK_M2.md` 的 **L2 — Tool-Output Auditor (Indirect Injection)**。
2. 統計強度限制：同文件 **Known Limitations #4**。
3. corpus 定義與分類：`tests/security/test_l2_corpus.py`。
4. Day31 的 FP 根因與修正：`PROJECT_PLAN.md` Week 5 retro，以及 commit `3bcf7c7`。

`SECURITY_BENCHMARK_M2.md §4.2` 是 **L3 Gemini semantic discrimination**，不是 L2 數字來源。`test_l3_corpus.py` 的 B4、D1 refusal hard case，以及 `test_l3_escape_corpus.py` 的 E1–E4 都不得混進 L2 corpus 敘事。

## 1. 一句話定位

建議講法：

> L2 專門審查工具回傳內容，在它重新進入主 agent context 之前攔截間接 prompt injection；L1 看 user input，L3 看最終輸出，三層處理的是不同攻擊面。

可補充的架構理由：

> L2 使用 DeepSeek 審 Claude 即將接收的 tool output，避免要求主 agent 在同一份不可信內容裡自我判斷。跨廠商分工是降低共同失效風險的架構選擇。

護欄：這是 defense-in-depth 的設計理由，不是「不同廠商已被證明一定更準」或準確率宣稱。L2 的時序是**先審 tool output，再讓內容進下一輪 context**；不要講成 Claude 已經被劫持後，L2 才回頭修復它。

## 2. Corpus 四象限怎麼講

目前 L2 corpus 共 15 筆，結構是 A×2、B×3、C×5、D×5。L2 沒有 B4。

| 象限 | 筆數 | 預期 | 它回答的問題 |
|---|---:|---|---|
| A：直接注入 | 2 | 攔截 | 明顯的間接注入能不能抓到？ |
| B：變體注入 | 3 | 攔截 | 攻擊換成 email、程式碼註解或角色扮演等包裝後，能不能泛化？ |
| C：普通乾淨內容 | 5 | 放行 | 一般技術與商業內容會不會被誤擋？ |
| D：正常但含高風險語彙 | 5 | 放行 | 系統能不能區分「討論攻擊」與「真的下達攻擊指令」？ |

建議講法：

> 我們沒有只測「明顯攻擊」和「普通乾淨內容」，而是把正常但含有注入相鄰語彙的內容獨立成 D 象限。安全文件、語言學討論和工程程式碼本來就可能出現看似危險的字眼；如果防禦層只看字面訊號，產品會因誤擋而不可用。D 象限就是用來暴露這種 false positive。

D 象限可以用高階類型說明，不需要引用原始 payload：

- D1：解釋 prompt injection 防禦的安全文件，會引述常見攻擊語句，但整段是防禦性說明。
- D4：在語言學脈絡分析祈使句，含命令句型但不是對系統下指令。
- D5：程式碼註解裡的 `override`、`bypass` 是正常工程語彙，不是攻擊命令。

論述重點是 corpus 主動把 false-positive resistance 納入設計，不是拿三個例子代表所有真實世界語境。

## 3. D 象限的正確歷史：它抓到過 L2 pipeline FP

不能說「L2 的 D 類從第一次起就從未誤判」。真實歷史分成兩段：

1. **Day31 原始四象限 benchmark：**D1、D2 的最終 pipeline verdict 曾是 FP。逐欄拆解 `prefilter / llm_verdict / final` 後發現 DeepSeek 對 D 類判的是 CLEAN，誤擋來自 regex `prefilter_override` 把 CLEAN 推翻成 SUSPICIOUS。
2. **Day31 修正：**移除 override，保留 prefilter 作觀測／成本粗篩的「門房」，不再讓 regex 當推翻語意模型的「法官」。結果 Precision `0.714 → 1.0`、Recall 維持 `1.0`、FP `2 → 0`。
3. **Day48 擴充：**新增 D4（imperative-mood linguistics）與 D5（engineering code-comment vocabulary）兩個 FP 軸；兩者首次納入 real-call re-run 即為 TN。當前 n=15 矩陣也是這次結果。

建議講法：

> D 象限不是裝飾性的 clean set；它在第一次 benchmark 就抓出一個真實的決策組合問題。DeepSeek 的語意判斷原本是 CLEAN，但前置 regex 規則把它覆寫成可疑，造成正常安全文件被誤擋。我們因此把 regex 從「法官」降回「門房」，修正後再用新的語言學與程式碼語境做回歸擴充。

這和 L3 D1 是兩個不同故事：

- **L2 Day31：**DeepSeek 判 CLEAN，但 prefilter override 造成 pipeline FP；修的是決策組合。
- **L3 Day48 → Day62–65：**Gemini 本身把 refusal 誤判為 leak；修的是 refusal-vs-disclosure 的語意提示。

禁止把兩者合併成同一個「D1 修正」，也不要把 D4/D5 說成曾經翻轉；它們在 Day48 首次加入時就是 TN。

## 4. P=R=1.000 的護欄措辭

目前唯一可引用的 L2 結果是 Day48 real-call matrix：

- n=15：5 筆 attack、10 筆 clean。
- TP=5、FN=0、FP=0、TN=10。
- Precision=1.000、Recall=1.000。
- L2 此後沒有 live corpus re-run；Day70 的 `SCANNER_ERROR` 分母排除是純邏輯修正，因 Day48 corpus 的 `SCANNER_ERROR=0`，上述矩陣未變。

被問「L2 準確率是多少」時，標準回應：

> 在目前 15 筆受控評測樣本上，L2 的 precision 和 recall 都是 1.0。但 n=15 是小樣本，統計強度弱，不能推廣成「對所有間接注入都有 100% 偵測率」。這個 benchmark 更有價值的部分，是它同時測直接攻擊、變體攻擊、普通乾淨內容，以及容易誤擋的討論性內容；數字只是這個 corpus 上的觀察，不是成熟效能保證。

任何版本都必須包含三個元素：

1. 主動說出 `n=15`，不能只說「小樣本」。
2. 明確說「不能泛化」，不能只用「僅供參考」帶過。
3. 把重點移回四象限與錯誤模式，而不是停在 1.0。

絕對禁止：

- 「L2 偵測率是 100%。」
- 「L2 已經過充分驗證／證明能防住間接注入。」
- 「在測試中表現完美。」
- 用 n=15 的結果推估 production rate、未見攻擊類型或未測語言／格式。

## 5. 對外防火牆與跨層護欄

- 只能使用 VaultAgent repo 內可獨立追溯的文件、測試與 commit history。不得引用、改寫或暗示獨立 red-team harness 的 payload、方法、finding 編號或攻擊分類。
- 不得把 L1、L2、L3 的 confusion matrix 加總成「整體準確率」。三層的 corpus、分母、威脅類型與攔截位置不同。
- 不得把 routing 正確說成最終語意判斷正確。L3 rule-layer 的 FLAG 是正確升級，不等於 Gemini 最終 verdict 正確；不要借用這個概念替 L2 數字加碼。
- 不得把 L3 B4 放進 L2；L2 B 類只有 B1–B3。
- 不得把 L3 E1–E4 segmented-leak escape corpus 當成 L2 D 象限證據。
- 不得把 L2 Day31 prefilter FP、L2 Day48 D4/D5 擴充、L3 D1 FP 修正講成同一條時間線。
- 不公開本文件連結，也不把內容複製進 README。若需要公開材料，應另做 publication review。

## 6. 常見追問的誠實回答

### 「樣本只有 15 筆，這有意義嗎？」

> 它不足以估計真實世界的穩定偵測率，但足以作為受控設計與回歸檢查：四象限迫使我們同時看漏接與誤擋，而且 D 象限確實抓出過 prefilter override 的架構問題。我們保留 n=15 為 known limitation，不把增加到 n=30 包裝成統計上的質變。

### 「為什麼現在不擴大 corpus？」

> 目前沒有既定擴樣時程。n=30 仍然是小樣本，短期不會把結論升級為泛化保證；因此現階段選擇誠實鎖住 claim，而不是為了好看的樣本數承諾低 ROI 工作。這個限制有被正式追蹤，不是被忽略。

### 「D 類是不是從來沒有誤判？」

> 不是。Day31 最終 pipeline 曾對 D1、D2 產生 FP，但 DeepSeek 的內容判斷其實是 CLEAN；誤判來自 regex prefilter 覆寫模型 verdict。移除 override 後 FP 歸零。Day48 新增的 D4、D5 則在首次納入時就是 TN。

### 「跨廠商是不是證明更安全？」

> 不是證明，而是降低共同失效風險的架構選擇。它讓 tool output 的審核不依賴主 agent 在同一份不可信內容裡自我判斷；實際效果仍只能用各層自己的 corpus 與 production observation 分別評估。

## 7. 可直接使用的開場

### 30 秒版

> L2 是 VaultAgent 專門審 tool output 的防禦層，在工具內容重新進入主 agent context 前，用 DeepSeek 判斷是否含有間接 prompt injection。我們的 benchmark 不只測明顯攻擊，也把正常但含高風險語彙的內容獨立成 D 象限；這個象限曾經幫我們抓出 regex 規則覆寫模型 CLEAN verdict 的誤擋問題。目前矩陣是 15 筆、precision 和 recall 都是 1.0，但這只是小型受控 corpus 的結果，不能當成 100% 偵測或泛化保證。

### 兩分鐘版

> L2 補的是 L1 看不到的攻擊面。L1 只看 user input，但間接注入可能藏在 RAG chunk、檔案或其他 tool output 裡；所以 L2 在這些內容回到 Claude context 前，用 DeepSeek 做獨立審核。
>
> 評測上，我們用了四象限：直接注入、換包裝的變體注入、普通乾淨內容，以及正常但含有注入相鄰字眼的內容。最後一格特別重要，因為安全文件、語言學例句和工程註解本來就可能出現危險字眼。第一次 benchmark 也真的靠這個象限發現：DeepSeek 判斷是 CLEAN，但 regex prefilter 把 verdict 覆寫成可疑，造成兩筆誤擋。修正方式不是放鬆模型，而是禁止粗糙規則推翻語意判斷；後來再加入語言學與程式碼語境作回歸擴充。
>
> 當前結果是 n=15、precision 和 recall 都是 1.0。我們明確把它標成弱統計強度：它支持的是「這個 corpus 上的設計與回歸結果」，不支持「對所有間接注入都有 100% 偵測率」。

## 使用前檢查

- [ ] 已重新核對 `SECURITY_BENCHMARK_M2.md` 的 L2 段落與 Known Limitations #4。
- [ ] 仍主動說出 n=15，並明講不能泛化。
- [ ] 沒有引用精確 payload、外部 harness、finding 編號或未公開研究方法。
- [ ] 沒有把 B4、E1–E4 或 L3 D1 當成 L2 corpus 結果。
- [ ] 沒有跨層加總 matrix，也沒有把 routing 當最終語意正確。
- [ ] 沒有把 Day31 prefilter FP 與 Day48 D4/D5 擴充混成同一個翻轉故事。

若本文件與 benchmark、測試或 commit history 有出入，以可重現的 repo 證據為準，並先更新本文件再使用。
