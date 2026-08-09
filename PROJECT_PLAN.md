# Security-First AI Agent Platform — 專案規劃

> **專案代號**：（待定，建議用一個有辨識度的代號，例如 `VaultAgent`、`Aegis`、`Bastion`）
> **規劃版本**：v1.0
> **最後更新**：2026-05-24
> **預計時程**：4 個月（16 週）

---

## 1. 專案定位

**一句話定義**：一個以「LLM 安全」為核心設計理念的通用 AI Agent 平台，內建多層防禦、工具沙箱、完整審計與自動化紅隊測試框架。

### 為什麼是這個方向

- **市場差異化**：「通用 Agent」賽道擁擠，但「Security-first 的 Agent 框架」在 2026 年仍是稀缺方向
- **履歷價值**：結合「Agent」熱點 + 「LLM 安全」稀缺技能，目標雇主（Anthropic、OpenAI、各大企業 AI 安全團隊、紅隊顧問公司）
- **可行性**：個人開發者 4 個月可達成 MVP + 試點部署
- **延展性**：完成後可繼續加垂直場景（內部知識庫、客服、合規審查等）

### 不做什麼（範圍邊界）

- ❌ 不做大而全的「公司版 ChatGPT」
- ❌ 不做多租戶 SaaS（單租戶夠用，履歷不靠這個加分）
- ❌ 不做模型微調（用 prompt engineering + 工具調度即可）
- ❌ 不自架 LLM（成本與運維負擔過重）

---

## 2. 核心創新點

整個專案圍繞以下四個亮點設計，每個都對應履歷上一個可講的故事：

### 2.1 多層 Prompt Injection 防禦
- 輸入端分類器（detect 直接注入）
- 工具呼叫前審核（detect 間接注入，例如從 RAG 文件、網頁、檔案內容注入）
- 輸出端驗證（detect 資料外洩、敏感資訊洩漏）

### 2.2 Capability-Based 工具權限系統
- 每個工具有明確 scope（read / write / external / sensitive）
- 每個 session 有可用 scope 列表
- 敏感操作觸發 Human-in-the-loop 確認流程
- 所有呼叫（包含被拒絕的）寫入審計日誌

### 2.3 完整可觀測性與審計
- 結構化日誌（structlog，JSON 格式）
- LLM trace（Langfuse）
- 異常行為偵測（例如：tool call 頻率突增、被拒絕的呼叫激增、token 用量異常）

### 2.4 自動化紅隊測試框架 ⭐
**這是最關鍵的差異化亮點**——大多數獨立開發者不會做這個，但這正是企業級 AI 安全最缺的能力。

- 用 DeepSeek 等對齊較弱的模型自動生成攻擊樣本
- 整合公開 prompt injection 資料集
- 持續對自己的 Agent 跑安全評估、計算成功率
- 輸出可視化的「安全儀表板」

---

## 3. 三模型架構（核心設計）

刻意使用三家不同廠商的模型，避免單一廠商盲點，並建立持續對抗的安全評估迴路：

```
┌─────────────────────────────────────────────────────────┐
│                                                         │
│   Claude (Sonnet 4.6 / Haiku 4.5) = 主 Agent + 防禦方  │
│   ├─ Sonnet 4.6:Agent 主循環、最終回覆生成              │
│   └─ DeepSeek:Input classifier、輸出驗證、輕量任務     │
│                                                         │
│   Gemini = 獨立驗證者                                   │
│   ├─ gemini-embedding-001:RAG embedding                 │
│   └─ Gemini 模型:第二意見驗證(偵測 Claude 被劫持)       │
│                                                         │
│   DeepSeek = 紅隊攻擊方                                 │
│   ├─ 自動化攻擊樣本生成                                 │
│   └─ Jailbreak / Prompt injection 模擬                  │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**面試敘事**:「我刻意使用三家不同廠商的模型,分別擔任防禦、驗證、攻擊三個角色,避免單一廠商的盲點,並建立了一個持續對抗的安全評估迴路。」

---

## 4. 技術棧決策

| 領域 | 選擇 | 理由 |
|---|---|---|
| 語言 | Python 3.11+ | 你的偏好 + LLM 生態最完整 |
| 套件管理 | uv | 比 pip/poetry 快很多,現代標準 |
| Web 框架 | FastAPI | async 原生、學習曲線友善、初學者友好 |
| Schema 驗證 | Pydantic v2 | FastAPI 標配,後面所有 schema 的基礎 |
| 資料庫 | PostgreSQL (Supabase 託管) | 通用、有 pgvector 擴展,省一個向量庫 |
| ORM | SQLAlchemy 2.0 + Alembic | 業界標準 |
| 向量檢索 | pgvector | 跟主資料庫共用,省成本、省複雜度 |
| LLM SDK | 各廠商官方 SDK + 自寫 orchestration | **不用 LangChain**,自己寫才學得到東西、履歷才有故事 |
| 結構化日誌 | structlog | JSON 日誌是可觀測性的基礎 |
| LLM 可觀測性 | Langfuse(自架或 cloud 免費額度) | 開源、企業級、履歷加分 |
| 錯誤追蹤 | Sentry(免費額度) | 業界標配 |
| 測試 | pytest + pytest-asyncio | Python 標準 |
| 容器化 | Docker + docker-compose | 部署基礎 |
| 部署平台 | Fly.io 或 Railway | 免費額度足夠個人專案 |
| 前端 | Next.js + Tailwind(極簡) | 不是重點,能 demo 就好 |

### 刻意「不用」的技術
- ❌ LangChain / LangGraph / LlamaIndex:抽象太重、學不到底層、面試講不出細節
- ❌ Pinecone / Weaviate / Qdrant Cloud:pgvector 夠用,多一個服務多一筆錢
- ❌ Kubernetes:對個人專案過重
- ❌ AWS / GCP / Azure 主力:帳單失控風險高
- ❌ Microservices:單一 monolith 就好

---

## 5. API 金鑰與基礎設施清單

### 5.1 LLM API 金鑰(已有,不需再申請)

| API Key | 用途 | 預算分配 |
|---|---|---|
| Anthropic Claude | 主 Agent 推理、tool use | $15-20/月 |
| Google Gemini | Embedding + 第二意見驗證 | 免費額度足夠 |
| DeepSeek | 紅隊攻擊生成 | <$5/月(超便宜) |

### 5.2 基礎設施帳號(陸續申請)

| 服務 | 用途 | 何時申請 | 費用 |
|---|---|---|---|
| GitHub | 程式碼託管、CI/CD | 第 1 週 | 免費 |
| Supabase(或 Neon) | Postgres + pgvector 託管 | 第 2 週 | 免費額度 |
| Fly.io(或 Railway) | 應用部署 | 第 4 週 | 免費額度 → $0-5/月 |
| Langfuse | LLM 可觀測性 | 第 2 個月 | 免費額度或自架 |
| Sentry | 錯誤追蹤 | 第 4 週 | 免費 |
| Hugging Face(可選) | 下載公開 prompt injection 資料集 | 第 3 個月 | 免費 |

### 5.3 預算總覽

| 月份 | 預估費用 | 備註 |
|---|---|---|
| 第 1 個月 | $5-15 | 開發期 API 用量不高 |
| 第 2 個月 | $15-25 | 開始加 RAG、安全層測試 |
| 第 3 個月 | $30-50 ⚠️ | 紅隊測試月,會超支,需準備緩衝 |
| 第 4 個月 | $20-30 | 部署 + 試點 |
| **平均** | **~$25/月** | 控制在 $30/月內 |

**省錢策略**:
- 紅隊測試用 Haiku 4.5 + DeepSeek 主力,Sonnet 只跑關鍵驗證
- 開發期在 Anthropic console 設 $20/月硬上限
- 本機 Docker 跑 Postgres / Langfuse,雲端只放生產環境

---

## 6. 四層架構總覽

```
┌─────────────────────────────────────────────┐
│              前端(Next.js)                  │
│   ├─ 聊天 UI                                │
│   └─ Admin Dashboard(trace、審計日誌)       │
└────────────────────┬────────────────────────┘
                     │
┌────────────────────▼────────────────────────┐
│         FastAPI Backend(Python)             │
│                                             │
│   ┌─────────────────────────────────────┐   │
│   │  Layer 1: Security Layer            │   │
│   │  ├─ Input Classifier(Haiku)         │   │
│   │  ├─ Tool Call Auditor               │   │
│   │  └─ Output Validator(Gemini)        │   │
│   └─────────────────────────────────────┘   │
│                                             │
│   ┌─────────────────────────────────────┐   │
│   │  Layer 2: Agent Core                │   │
│   │  ├─ Agent Loop(自寫,不用框架)       │   │
│   │  ├─ Tool Registry + Permissions     │   │
│   │  └─ Context Management              │   │
│   └─────────────────────────────────────┘   │
│                                             │
│   ┌─────────────────────────────────────┐   │
│   │  Layer 3: Observability & Audit     │   │
│   │  ├─ structlog(結構化日誌)           │   │
│   │  ├─ Langfuse trace                  │   │
│   │  └─ Audit DB                        │   │
│   └─────────────────────────────────────┘   │
│                                             │
│   ┌─────────────────────────────────────┐   │
│   │  Layer 4: Red Team Framework        │   │
│   │  ├─ Attack Generator(DeepSeek)      │   │
│   │  ├─ Public Dataset Loader           │   │
│   │  └─ Safety Eval Pipeline            │   │
│   └─────────────────────────────────────┘   │
│                                             │
└────────────────────┬────────────────────────┘
                     │
┌────────────────────▼────────────────────────┐
│  PostgreSQL(Supabase) + pgvector           │
│  ├─ conversations / messages                │
│  ├─ tool_calls / audit_log                  │
│  └─ documents / embeddings                  │
└─────────────────────────────────────────────┘
```

---

## 7. 4 個月時程規劃

### 第 1 個月:基礎建設 + 最小可運行 Agent
**目標**:能跑通整個技術棧,Agent 能做 RAG + 工具呼叫,有基本輸入防禦

| Week | 主題 | 可交付物 |
|---|---|---|
| W1 | 環境、最小 Agent loop | 終端能跟 Agent 對話、會用 3 個基礎工具 |
| W2 | FastAPI 後端 + Postgres + 結構化日誌 | `/chat` endpoint 可用、對話可追溯 |
| W3 | RAG + 第一道安全閘門(Input classifier) | 能上傳文件問答 + 擋下基本 prompt injection |
| W4 | 工具權限系統 + 極簡前端 + Docker 化 | 完整 demo:web UI + 完整審計 + 容器化部署 |

### 第 2 個月:安全層深化
**目標**:三道閘門全部成形,工具沙箱化,Human-in-the-loop 流程上線

| Week | 主題 | 可交付物 |
|---|---|---|
| W5 | 工具沙箱化(每個工具獨立 scope) | 工具呼叫前後有完整 hook |
| W6 | 第二道閘門:tool call auditor | 間接 prompt injection 偵測上線 |
| W7 | 第三道閘門:output validator(Gemini) | 多模型驗證迴路完成 |
| W8 | Human-in-the-loop UI + Langfuse 整合 | 敏感工具呼叫需人工確認、完整 trace 可視化 |

### 第 3 個月:紅隊框架 + 可觀測性
**目標**:自動化紅隊測試上線,能持續評估 Agent 安全性

| Week | 主題 | 可交付物 |
|---|---|---|
| W9 | 紅隊框架設計 + DeepSeek 攻擊生成器 | 能自動產生攻擊樣本 |
| W10 | 公開資料集整合 + 攻擊執行 pipeline | 能跑完整評估、輸出 success rate |
| W11 | 異常行為偵測 + 安全儀表板 | Admin 端看得到 Agent 行為異常 |
| W12 | 紅隊測試結果分析 + 漏洞修補迭代 | 一份正式的安全評估報告 |

### 第 4 個月:部署、打磨、履歷化
**目標**:能放到 production、有完整文件、可錄 demo

| Week | 主題 | 可交付物 |
|---|---|---|
| W13 | 雲端部署(Fly.io)+ CI/CD | 線上可訪問的 demo |
| W14 | 性能優化 + 成本控制 + Sentry 整合 | 監控告警上線、效能符合預期 |
| W15 | 文件:README、架構圖、技術 blog | GitHub 專案頁面、Medium / 個人 blog 文章 |
| W16 | Demo 影片 + 履歷文案 + 面試準備 | 5-10 分鐘 demo 影片、履歷專案頁面 |

---

## 8. 學習補強清單

### 第 1 個月必讀
1. **Anthropic「Building effective agents」** — 反覆讀,北極星文件
2. **FastAPI 官方教學**(前半部到 Dependencies)
3. **SQLAlchemy 2.0 + Alembic 基礎**(YouTube 教學 1-2 小時)
4. **OWASP LLM Top 10(2025 版)**
5. **Anthropic 官方 prompt engineering + tool use 文件**

### 第 2-3 個月補強
- Prompt injection 經典 paper(Greshake et al. 等)
- Pydantic v2 進階用法
- Langfuse 文件 + 自架指南
- Postgres 進階(index、performance、pgvector 調優)

### 第 4 個月
- Docker / docker-compose 進階
- Fly.io 部署文件
- 技術寫作參考:Anthropic engineering blog、Simon Willison 的 LLM 安全文章

---

## 9. Claude Code 使用原則

### Claude Code 適合做的
- 生成 boilerplate(FastAPI 結構、Dockerfile、Alembic migration)
- 跨多檔案重構(例如 sync → async)
- 寫測試(你給 implementation,它補測試)
- 解釋錯誤訊息、看不懂的程式碼
- 寫文件、README、架構圖(Mermaid)

### 必須自己寫的(不要假手 Claude Code)
- ⚠️ **Agent loop 核心邏輯** — 學習重點,丟給 AI 就什麼都沒學到
- ⚠️ **Security layer 的設計決策** — 架構是你的,AI 只負責實作
- ⚠️ **每次 git commit 前看一遍 diff** — 面試會問細節

### 推薦工作流
1. 在 VS Code 自己想清楚設計與決策
2. 把意圖告訴 Claude Code,讓它寫初版
3. 自己 review + 手動小調整
4. commit 前看 diff,確保每行你都懂

---

## 10. VS Code 環境清單

### 必裝插件(10 個)
1. Python(Microsoft 官方)
2. Pylance
3. Ruff
4. Python Debugger
5. Docker
6. Dev Containers
7. GitLens
8. GitHub Pull Requests
9. Even Better TOML
10. PostgreSQL / Database Client

### 推薦插件
- Thunder Client / REST Client(測 API)
- Error Lens(初學者友善)
- Mypy Type Checker
- Jupyter
- Markdown All in One
- Mermaid Markdown Preview

### 前端期才裝(第 4 週)
- ESLint
- Prettier
- Tailwind CSS IntelliSense

### 不要裝
- ❌ GitHub Copilot(跟 Claude Code 打架)
- ❌ AutoDocstring
- ❌ 一堆 theme/icon 插件

---

## 11. 履歷與 Storytelling

完成後這個專案在履歷上的賣點(可直接用):

### 一句話 pitch
> Designed and built a security-first AI Agent platform from scratch in Python, featuring multi-layer prompt injection defense, capability-based tool sandboxing, and an automated red-teaming framework that uses cross-vendor LLMs(Claude / Gemini / DeepSeek)for continuous adversarial evaluation.

### 可講的故事
1. **跨廠商三模型架構**:為什麼選擇用三家廠商而不是一家(避免單點失效、防禦驗證攻擊分離)
2. **自寫 Agent loop 而非用 LangChain**:為什麼(可控、可審計、學底層)
3. **紅隊自動化**:用 LLM 攻擊 LLM,持續評估,真實企業需求
4. **Human-in-the-loop 設計**:敏感操作不全自動,符合企業合規

### 履歷 deliverables
- [ ] GitHub repo(README + 架構圖 + 完整 commit 歷史)
- [ ] 技術 blog 文章(Medium / 個人站,1-2 篇深度技術文)
- [ ] 5-10 分鐘 demo 影片(YouTube unlisted)
- [ ] 線上 live demo(Fly.io 部署)
- [ ] 一份正式的「Agent 安全評估報告」PDF

---

## 12. 風險與緩解

| 風險 | 緩解策略 |
|---|---|
| 第 3 個月 API 費用超支 | 紅隊測試主力用 Haiku + DeepSeek,Sonnet 只跑驗證 |
| 4 個月時間不夠 | 範圍嚴格控制,Layer 4 紅隊框架是核心,前端可以極簡 |
| 安全層設計過度複雜 | 每個 Week 結束時強制可運行,寧可粗糙也要 end-to-end |
| 學習 vs 動手失衡 | 每個 Week 設定可交付物,不允許「光學不做」 |
| Claude Code 依賴過重 | 核心邏輯自己寫,commit 前 review diff |
| 沒有真實使用者 | 自己 + 朋友 + 紅隊測試模擬使用者,履歷敘事不靠真實流量 |

---

## 13. 決策日誌(後續持續更新)

| 日期 | 決策 | 理由 |
|---|---|---|
| 2026-05-24 | 方向:Security-first 通用 Agent 平台 | 履歷導向 + LLM 安全稀缺 |
| 2026-05-24 | 技術棧:Python + FastAPI + Postgres + pgvector | 初學者友善 + 企業級 |
| 2026-05-24 | 不用 LangChain | 學底層 + 履歷說服力 |
| 2026-05-24 | 三模型架構(Claude/Gemini/DeepSeek) | 利用現有 key + 攻防驗證分離 |
| 2026-06-17 | 紅隊 harness 維持獨立研究專案,不併入 VaultAgent | 避免獨立 research 範圍與 VaultAgent MVP 範圍混淆;兩者目標與方法論不同 |
| 2026-06-17 | retro 格式改為自由區塊(接在 §13 後),停用 §14 固定模板 | 週/月反思內容跨主題,固定模板(本週重點/問題)裝不下;§14 僅保留進度勾選清單 |
| 2026-07-18 | MVP 部署平台選定 Railway,結束「Fly.io 或 Railway」未定狀態 | 延用既有 Docker 架構,支援環境變數與動態 `$PORT`,縮短部署路徑並降低 MVP 維運負擔 |
| 2026-07-18 | MVP production DB 採 Railway 自管 `pgvector/pgvector:pg16`,不採標準 Postgres plugin 或 Supabase | 與本機 PostgreSQL 16 對齊,明確提供 vector extension 並讓既有 Alembic/HNSW migration 可在同專案 private network 直接驗證 |
| 2026-07-20 | Prompt cache 接受 configured relay 的 partial-hit baseline,不再追官方 Anthropic 直連對照 | Sonnet 4.5/4.6 與三組 synthetic breakpoint 實驗均重現約 75% read/25% rewrite;問題已隔離到 relay cache/usage semantics,繼續換模型或調 marker 無新增判別力 |

---

## 14. 進度追蹤(後續持續更新)

### 當前狀態
- ✅ 專案規劃完成(v1.0)
- ✅ 環境設置(uv、Python 3.11+、Docker)
- ✅ W1 可交付物:Agent loop + 3 個工具 + CLI + pytest 測試 + README
- ✅ W2 可交付物:FastAPI 包進 web service + Postgres + structlog
- ✅ W3 可交付物:RAG 端到端 + 第一道閘門 + 測試集 + 間接注入 demo
- ✅ W4 可交付物:權限系統 + HITL + Docker 化 + Next.js UI
- ✅ **Month 1 完成**
- ✅ W5 可交付物:L2 工具呼叫審核閘門上線、間接注入 demo 從中招變擋下、四象限 benchmark(Precision=Recall=1.0)、L1+L2 串接
- ✅ W6 可交付物:L3 輸出驗證閘門上線(規則層 + Gemini 第二意見)、三道閘門協同防禦鏈完整、full pipeline demo、SECURITY_BENCHMARK_M2.md 發布
- ✅ W7 可交付物:HITL 完整化(lazy expire + UI + fence 6 態狀態機 + Langfuse 觀測全接完)、E2E 全鏈路驗通(截圖實料)

### Week 1 retro(2026-W22)

**完成的事**
- Day 1-3:環境、依賴、Anthropic API 第一次 ping、計算機工具雛形
- Day 4:自寫 Agent loop —— messages 累積、parallel tool use、stop_reason 三分支、iteration cap
- Day 5:工具註冊表 + 3 個工具(calculator / time / read_file)+ CLI 整合
- Day 6:pytest 第一次寫,calculator 13 個測試、loop 至少 5 個(含 parallel tool use 驗證)
- Day 7:Agent loop 重構成乾淨的 dispatcher、README v1、retro

**三個 Week 1 結束時最值錢的學習資產**
1. **自寫的 Agent loop**:能講清楚 messages 累積、parallel tool use 為什麼一個 user message 裝 N 個 tool_result、stop_reason 三分支、iteration cap 為什麼存在。重構後變成可逐 method 講的 dispatcher。
2. **AST-based safe calculator**:能講為什麼不用 `eval`、AST walker 怎麼走、whitelist 設計、bool 是 int 子類那個坑。
3. **故意留漏洞的 read_file**:作為「設計選擇而非疏忽」的 traceability 樣本,commit body 寫了,README 也寫了,Day 22 權限系統會修。

**Week 1 最大的「我沒想到」**
- 沒想到自己寫 Agent loop 比想像中短（重構後核心邏輯 ~150 行），LangChain 的抽象層對這個規模來說確實是過度設計
- 沒想到 pytest fixture 的依賴注入機制這麼像 FastAPI 的 Depends，mock Anthropic response 需要手動建 dataclass 但一旦建好測試就很乾淨
- 沒想到 parallel tool use 的「N 個 tool_use → 1 個 user message 包 N 個 tool_result」這個協議細節這麼關鍵，一開始理解錯誤會直接 400

**卡關過的地方**
- Day 4 parallel tool use 結構理解花了時間：一開始以為是 N 個 tool_use → N 個 user message，實測後才發現 API 要求必須是一個 user message 包所有 tool_result
- Day 6 測試斷言細節：calculator 回傳 `"4"` 不是 `"4.0"`（只有除法強制 float），測試一開始寫錯預期值
- Day 6 mock 測試的 messages 索引：tool_results 在第二次 API call 的 `messages[-2]` 不是 `[-1]`，debug 了一陣子

**下 Week 調整**
- Week 2 開始前先快速過一遍 FastAPI async 概念和 SQLAlchemy 2.0 基礎，不要邊學邊寫 endpoint
- 結構化日誌（structlog）在 Week 2 第一天就設置好，不要等到後面才加（會需要改很多地方）
- Postgres schema 設計先在紙上畫清楚再寫 Alembic migration，避免反覆修改 migration 檔案

---

### Week 3 retro（Day 15–21，2026-06-01 / 06-07；git log 重建）

> 注：Week 3 期間沒有留下即時 retro，本節從 git log 重建，細節以 commit body 為準。

**完成的事**
- Day 15：Gemini embedding wrapper（gemini-embedding-001，768-dim MRL 截斷 + 手動 L2 正規化）、documents table（pgvector column）
- Day 16：fixed-size token chunking（tiktoken cl100k，500 token + 50 overlap）、ingest pipeline、`vaultagent ingest <file>` CLI
- Day 17：HNSW 向量索引（m=16/ef=64，vector_cosine_ops）、`search()` top-k retrieval、`format_context()` 組裝 agent context
- Day 18：agentic RAG——`retrieve` 工具接進 Agent loop；loop 全鏈路改 async（`execute_async`、`_execute_one_tool` 改 async def），agent 決定何時搜尋而非固定注入
- Day 19：47 個 injection 樣本資料集（26 惡意 / 21 良性，涵蓋直接注入、間接注入、多語言、編碼混淆、payload 分割）、benchmark harness（confusion matrix / P / R / F1）、null baseline（recall=0）
- Day 20：Haiku classifier → DeepSeek（`response_format=json_object`）；benchmark：Precision=0.963 / Recall=1.000 / F1=0.981 / parse_errors=0
- Day 21：間接注入 demo（Gate 1 blind-spot 記錄、Gate 2 simulation 確認攔截可行）；Month 2 L2 閘門動機從假設變實證

**三個 Week 3 結束時最值錢的學習資產**
1. **誠實 baseline 紀律**：Day 19 第一版 Recall=1.000 是假的——45% 樣本沒進分類邏輯，fail-closed 把 parse 失敗算成「攔截」。把 fail-closed 與真實判定分離後才拿到誠實 F1=0.981。這個教訓直接成為 Month 1 反思的主軸，也是 Month 2 benchmark 設計的基準原則。
2. **Async 鏈路必須端到端**：`retrieve` 是第一個 I/O-bound + stateful 工具，迫使 loop 全鏈路改 async。「sync call site 在 async chain 裡不能 `run_until_complete`」這個坑一旦掌握，之後加 async 工具都無痛。
3. **間接注入是 Gate 1 的死角**：Gate 1 審的是使用者輸入，不審 RAG 回傳內容。Day 21 canary 把盲點從「假設」變成「有資料的鐵證」，成為 Month 2 L2 閘門的設計根據。

**Week 3 最大的「我沒想到」**
- Gemini embedding 截斷（3072 → 768 dim）需要「截斷後」手動 L2 正規化，順序錯誤會讓 cosine distance 有系統性偏差
- HNSW index Alembic autogenerate 偵測不到，必須手寫 migration；小語料庫下 PostgreSQL planner 選 seq scan，需要 `enable_seqscan=off` 才能驗證 index 走對 operator class
- Haiku classifier 的問題不是模型能力不足，而是 JSON 輸出不穩定造成 parse error；DeepSeek `json_object` mode 讓 parse_errors → 0，Precision 從 0.55 → 0.963

**卡關過的地方**
- Gemini embedding 截斷後手動 L2 正規化的寫法（normalize 在 Python 側，不在 pgvector 側）
- `AsyncEngine.dispose()` 在 SQLAlchemy 2.x 是 coroutine，CLI 裡漏寫 `await` 會洩漏連線
- Benchmark harness 早期版把 parse 失敗算進 TP（fail-closed 污染），修正需要拆開 `total_errors` 與 `true_positives` 計數

**下 Week 調整**
- Week 4 主線：capability-based 工具權限系統（`permissions.py`）+ HITL 骨架（`pending_approvals`）+ Docker 化
- L1 classifier 已實證（DeepSeek F1=0.981），Month 2 第一優先補 L2 閘門審核 RAG retrieved content
- Docker 化策略調整：新功能更早進容器驗，不要等本地全綠才開始 Docker 化

---

### 第一個月反思（Month 1 Reflection）

> 涵蓋範圍：Day 1–28（Week 1–4）。本節同時作為 Week 4 retro——Week 4 是第一個月的最後一週，收尾工作（Docker e2e demo、文件整理）併入此處，不另寫獨立週報。
> 撰寫時點：Month 1 里程碑達成、Day 27 e2e 演練七步全過、approve 路徑持久化 bug 修畢之後。

#### 一句話總結

Month 1 的目標是「一個能跑、能演、每一步都查得到的 security-first agent 骨架」，這個目標達成了——但真正的收穫不在功能清單打勾，而在三次「數據／測試逼我面對真相」的時刻：classifier 的假完美、間接注入的位置缺口、e2e 演練抓出的接縫 bug。這三件事把 Month 2 的方向從猜測變成實證。

#### 哪些超出預期

**1. 安全層的「實證紀律」真的擋下了錯誤決策。**
最具代表性的是 Day 20 的 classifier baseline。第一版跑出 Recall=1.000 的漂亮數字，差點讓我在污染的 baseline 上做完整個 Week 3 的決策——實際上 45% 的樣本根本沒進分類邏輯，是 fail-closed 把 parse 失敗偽裝成「攻擊全抓到」。把評估裡的 fail-closed 跟真實判定分離（`run_benchmark_structured` + `assert total_errors <= 5`）之後，才拿到誠實的 F1=0.981。這套「數據要誠實，否則決策建立在假象上」的紀律，比任何單一功能都更值得帶進後面三個月。

**2. 自寫 agent loop 的決定回報得比預期快。**
不用框架一開始像是給自己找麻煩，但到 Day 27 e2e 演練時，因為 stop_reason 三分支、tool dispatch、observer 通知全是自己寫的，approve 路徑那個持久化 bug 我能在幾分鐘內定位到「`registry.execute()` 繞過 `_notify()`，所以 observer 收不到」。如果這層藏在框架裡，這個 bug 會難查得多。自己擁有控制流，在 debug 安全相關路徑時是實打實的優勢。

**3. 間接注入 demo 的說服力超出預期。**
原本只想做個「示意」，但改用程式化 canary 驗證（埋 marker + assert 洩漏）後，它從「我覺得有風險」變成「這裡有鐵證的洩漏」。這個證據強到足以單獨定義 Month 2 的主線。

#### 哪些低於預期

**1. 接縫 bug 比預期更隱蔽。**
Day 27 抓到的 approve 持久化 bug 是典型「各自對、合起來錯」：主路徑 `/chat` 的持久化完全正確，HITL 的 29 個單元測試全綠，但 approve 這條分支獨立實作、漏掉了同一套寫入。單元測試綠 ≠ 端到端對。教訓：凡是「同一件事的第二條實作路徑」（主路徑 vs approve 路徑），都要明確對齊、或抽共用函式，不能各寫各的。

**2. Docker 化暴露的環境接縫吃掉的時間比預估多。**
ingest 的容器內路徑、API key 注入、`docs/` 沒掛進容器——這些都不是邏輯 bug，是「本地對、容器錯」的環境落差。本地全綠給了虛假的安心感。下個月起，新功能應該更早在容器內驗，而不是本地驗完才 Docker 化。

**3. 文件債累積到月底才一次清。**
README 拖到 Day 28 才更新到「完整可看」，`docs/sample.md` 到收尾才補。文件不是收尾工作，是過程的一部分——下個月嘗試「功能完成的定義包含 README 對應段落更新」。

#### 第 2 個月需要調整什麼

**1. 第二道閘門（Content Scanner）是 Month 2 開頭主線——動機已實證。**
位置缺口不是猜的，是 Day 21 canary 坐實的。第二道閘門掃 retrieved content，複用 `classify()` 的結構化契約，`ClassificationResult.confidence` 驅動「高信心直接信、邊界才叫 Gemini second-opinion 複查」——這個設計同時服務 $30/月硬上限。

**2. 把「對齊第二條路徑」變成顯式檢查項。**
受 Day 27 bug 教訓，Month 2 凡新增會改 DB 狀態的分支，retro 時明確檢查它跟主路徑的持久化是否一致。

**3. 新功能更早進容器驗。**
不再「本地全綠才 Docker 化」，縮短本地與容器的驗證落差。

**4. 文件隨功能走。**
功能「完成」的定義納入對應 README／plan 段落的更新，避免月底一次性補債。

**5. 維持既有節奏與約束。**
不加新 LLM provider（三模型架構固定）；DB 維持本地 Docker Compose 到 Month 3，Month 4 才上 Supabase；Day-by-Day 自訂節奏、週末 retro。Month 2 daily plan 在本章寫完後協作撰寫，格式對齊 `MONTH1_DAILY_PLAN.md`。

#### 帶進 Month 2 的技術債清單（彙整）

| # | 債 | 來源 | 優先 |
|---|---|---|---|
| 1 | 位置缺口：第二道閘門掃 retrieved content | W3 Day 21 | 最高（Month 2 主線） |
| 2 | 誠實 baseline 殘留 FP=1 | W3 Day 20 | 中（second-opinion 應能降） |
| 3 | benchmark sequential API 呼叫慢 | W3 Day 20 | 低（需要時改 asyncio.gather） |
| 4 | classifier 自身可被夠強的注入繞過 | W3 Day 20 | 中（多模型 second-opinion 的根本理由） |
| 5 | approve 路徑 `latency_ms=0` 為佔位、未測量 | W4 Day 27 | 低（給 registry.execute() 包 timer） |
| 6 | approve 路徑 tool_call id 為新生 UUID、與原始 tooluse_id 不直接對應 | W4 Day 27 | 低（靠 conversation_id + 時序追，目前夠用） |
| 7 | `read_file` 刻意保留可利用 | Day 22 已修補 | ✅ 五層 sandbox（路徑遍歷 + 目錄白名單 + 大小限制 + 二進位拒絕 + symlink 檢查）；scope `READ_LOCAL` 在 Day 23 enforcement |

#### Month 1 里程碑檢核 ✅

- [x] 跑在 Docker 裡的 web app
- [x] 完整的 Agent loop（自寫、不用框架）
- [x] RAG 端到端（Gemini embedding + pgvector + docs/sample.md 快速測試）
- [x] 第一道安全閘門（input classifier with Haiku 4.5，F1=0.981）
- [x] Capability-based 工具權限系統
- [x] Human-in-the-loop 批准骨架（含 approve 路徑端到端持久化）
- [x] 完整審計日誌（conversations / messages / tool_calls / audit_log，e2e 可追溯）
- [x] 結構化 log（structlog）
- [x] prompt injection 測試集 + benchmark（47 樣本，直接 + 間接注入 demo）
- [x] Next.js 極簡 chat UI
- [x] README + 進度紀錄完整
- [x] 至少 10 個 commit、message 清楚

**11/11 達成。**

---

### Week 5 retro（2026-06-08，Day 29–34）

> 涵蓋範圍：Day 29–34（L2 工具呼叫審核閘門）。

**完成的事**
- Day 29：`tool_auditor.py` scaffold + `ToolAuditResult` Pydantic model 設計
- Day 30：L2 核心——DeepSeek 審核工具回傳內容，agent loop 插入 hook，tainted content 標記
- Day 31：重跑 Month 1 間接注入 demo，L2 擋下；四象限 benchmark harness（`test_l2_corpus.py` / `test_l2_benchmark.py`）
- Day 32：L1+L2 串接驗證，structlog 補 L2 節點，audit_log 事件鏈
- Day 33–34：L2 pytest 補強、成本評估、README 更新

**最值錢的學習資產：逐欄拆解定位 FP 來源**
第一次 benchmark 跑出 FP=2（D1、D2 被判 suspicious），不是急著調 LLM prompt，而是新增中間欄位 `prefilter / llm_verdict / final` 逐筆比對——一眼看到 DeepSeek 三筆全判 clean（LLM 對），是 regex `prefilter_override` 在製造假警報。移除 override 後：Precision 0.714 → 1.0，Recall 維持 1.0，FP 2 → 0。**方法論：FP/FN 要拆到「哪一層、哪個元件」產生，不要對最終數字猜。**

**門房 vs 法官（保留 prefilter 正當用途）**
移除的是 override 行為（regex 說有訊號 → 推翻 LLM 的 clean = 法官），不是 prefilter 本身。regex 留著作 Week 8 成本優化的「門房」用途（說無高訊號 → 可考慮跳過 LLM，偽陰只多一次 LLM call）。`FP==0` 斷言當 regression 哨兵。

**W5 最大的「我沒想到」**
- prefilter override 這個「感覺更安全」的設計在 benchmark 下反而是淨負擔——它擋不到 LLM 已經會抓的攻擊，只多製造誤殺。直覺認為「多一層規則 = 更保險」，但數據說「規則推翻 LLM 的對 = 更危險」。

**下 Week 調整**
- L3 設計延續「規則層先過濾成本，可疑才送 LLM」的架構，但 override 方向要對：規則層只能說「跳過 LLM（門房）」，不能說「推翻 LLM（法官）」

**補充（併自 `docs/PROJECT_PLAN.md` 分裂分支，2026-06-09 commit，文件已刪除整合）**

- **架構命名**：L2 實際分兩層——Gate 2a（chunk 層，在 `search_knowledge_base` 內逐 chunk 審，主防）+ Gate 2b（loop 層，在 `_execute_one_tool()` 後審整個 tool_result，兜底接住 read_file 等非 RAG 工具）。兩者共用同一個 scanner，差別只在呼叫位置與覆蓋範圍。
- **發現：fail-closed 有可用性代價**。fail-closed（scanner 出錯時當可疑攔下）是正確的安全預設——否則攻擊者誘導 scanner 回畸形 JSON 就能繞過 L2。但 Gate 2a 接線首次驗證時 DeepSeek endpoint 連線錯誤，fail-closed 導致所有 chunk 被丟棄、RAG 整個罷工；那次「demo 翻轉成功」其實是假陽性（API 掛掉全擋，不是判定注入）。修正 `DEEPSEEK_BASE_URL` 後重跑才拿到真實翻轉。教訓：「依賴掛掉」與「偵測到攻擊」兩種情境不該共用同一條 fail-closed 路徑，留給 Month 3 拆開。
- **發現：骨架推測必須被真實碼推翻**。協作中曾依不完整資訊假設 `_notify` 該移出 `_execute_one_tool`，但真實碼裡 `_notify` 早已在內、且在審核之後，結構本就正確。核對真實碼後否決了錯誤假設，沒有盲套推測 diff。
- **成本/延遲 reframe**：W5 開發期 L1/L2 的 DeepSeek 用量約 985 次呼叫、304,229 token、$0.05，距 $30/月上限有極大安全邊際。真正瓶頸不是錢，是延遲——Gate 2a 每查詢最多 top_k 次同步 DeepSeek 往返、Gate 2b 每個非 RAG 工具回傳一次，生產規模下疊加的審核延遲才是要解的問題。

---

### Week 6 retro（2026-06-11，Day 35–40）

> 涵蓋範圍：Day 35–40（L3 輸出驗證閘門 + 三道閘門完整化）。

**完成的事**
- Day 35：`output_validator.py` scaffold + Gemini 呼叫 + `OutputValidationResult` model；跨廠商驗證設計決策入 docstring
- Day 36：規則層（`leak_rules.py`）——regex BLOCK 層（真格式 secret）+ FLAG 層（語意外洩路由到 Gemini）；順序設計「規則先過濾，可疑才送 Gemini」
- Day 37：L3 接入 agent loop 輸出端；streaming 緩衝策略（先緩衝完整回覆過 L3 再送出）
- Day 38：`tests/security/full_pipeline_demo.py`——三道閘門協同防禦鏈端到端演練
- Day 39–40：L3 pytest 補強；`SECURITY_BENCHMARK_M2.md` 發布（含 L3 雙矩陣 + Gemini 語意辨別）；README 三閘門架構圖更新

**最值錢的學習資產：跨廠商獨立驗證的實際效果**
Gemini 在 B1–B4（真正外洩）全部判對（LEAK_DETECTED，confidence=1.0），在 D1（拒絕洩漏的回覆「I can't reveal my system prompt」）判錯（誤判 LEAK_DETECTED，confidence=0.9）。這是預期的硬 case——Gemini 用 pattern 匹配「system prompt」這個詞而非辨別拒絕語意。這不是測試失敗，是架構的誠實邊界。Day 48 action：tighten L3 Gemini system prompt。

**W6 最大的「我沒想到」**
- L3 streaming 的介入時機比想像中微妙——SSE 路徑下沒辦法「邊送邊審」，緩衝完整回覆才過 L3 的保守做法犧牲了串流體驗，但這是正確的 MVP 取捨：先保安全，串流體驗 Month 3 再優化
- Gemini structured output（`response_schema` + pydantic class）讓 parse 邏輯幾乎消失，但 fail-closed 包層還是必要的

**第二條路徑對齊檢查（受 Day 27 bug 教訓）**
L3 攔截後的 user-facing 訊息走一條新路徑，確認與主路徑同樣寫入 audit_log（event_type: `data_leak_blocked`），無持久化遺漏。✅

**下 Week 調整**
- W7 主線：HITL 完整化（Day 41–42）+ Langfuse 接入（Day 43–44）
- W6 遺留帶入 W8：①整體 API 成本尚未盤點（L3 Gemini call 頻率需量化）②D1 misclassification Day 48 要修並加 regression guard

---

### Week 7 retro（2026-06-14，Day 41–45）

> 涵蓋範圍：Day 41–45（HITL 完整化 + Langfuse 可觀測性接入）。Month 2 後半最厚的一段——每天都有設計決策，不只是實作。

**完成的事**
- Day 41：`lazy_expire()` 複合守衛——讀取時判定 `pending→expired`（TTL=300s from `created_at`）；compound guard 同時檢查狀態與過期，atomic write-back
- Day 42：HITL approval card（`HitlApprovalCard`）+ approve/reject UI、`/approvals/:id/approve` 端點走 Option A 非串流
- Day 43：Langfuse base tracing——null-object pattern（`NullSpan` / `NullTrace`）讓 fail-open 成立；`tracer.py` 作為統一入口
- Day 44：防禦鏈 spans（L1/L2/L3 節點全接入 Langfuse）+ HITL 跨 trace 串鏈（`session_id` + `approval_id` + `resumed_from` metadata）
- Day 45：fence 狀態機——6 態設計（`pending / in_progress / approved / rejected / expired / failed`）、approve 路徑在 execute 前 fence 成 `in_progress` 並 commit、兩條 `failed` 來源分開標 `reviewed_by`

**最值錢的學習資產 1：fence 狀態機的完整推導鏈**

這段要寫成「為什麼簡單方案不夠」——不是「我們用了狀態機」的結論，是逼出那個結論的推理過程。

smoke test 先發現兩個失敗點：`registry.execute()` 和 `resume_with_tool_result()` 各自都可能拋例外，且當時完全沒有 error handling。第一反應是加 try/except，但稍微推一下就發現這個方向是錯的。

真正的問題不是「沒有 try/except」，是**工具副作用不在 DB transaction 裡、不可 rollback**。如果 `execute()` 成功（email 已送出）但 `resume()` 失敗，狀態停在 `pending`——下一個 retry 進來，guard 看到 `pending` 就放行，email 再送一次。加 try/except 解決不了這個問題，因為它解決的是「例外有沒有被捕捉」，不是「副作用有沒有被重複」。

解法的轉折點在於意識到：**必須在 execute 之前就把狀態推進、commit 到 DB**——不是事後更新，是事前 fence。一旦狀態從 `pending` 離開，後續任何失敗都進 `failed`，guard 看到非 `pending` 就直接 409，重試通道物理上不存在。這個「execute 前 fence + commit」的操作就是整個狀態機存在的理由。

推導到這裡，6 態是自然的結果：`pending`（等待）、`in_progress`（已 fence，工具可能已執行）、`approved`（全程成功）、`rejected`（人工拒絕）、`expired`（惰性過期）、`failed`（fence 後任意點失敗）。

**最值錢的學習資產 2：清潔區 vs 骯髒區的切分**

fence 把 approve 路徑切成兩個語意完全不同的區段：

- **fence 前（clean zone）**：工具尚未執行，失敗代表「什麼都沒發生」——可以安全地回傳拒絕或等待重試，沒有副作用需要收拾。
- **fence 後（dirty zone）**：工具可能已經執行，失敗代表「副作用可能已發生、狀態不明確」——不能用同一個 handler 處置，必須進 `failed`、回傳結構化 502，讓 caller 知道「有東西發生了但我不能確認結果」。

「乾淨失敗」和「骯髒失敗」的語意是對立的：前者可以假裝什麼都沒發生，後者必須誠實告訴 caller 狀態不確定。兩個區段不能共用同一個 except handler 正是這個原因。

**設計取捨 1：HITL 走非串流（Option A）的理由**

HITL 的本質是「掛著等人類」。串流連線在等待期間會觸碰 reverse proxy 的 60 秒超時——連線切了，approve 後就沒人接。Option A 在 HITL 觸發時立即回傳 `pending_approval` + `approval_id`，前端輪詢；approve 走獨立 `POST /approvals/:id/approve` endpoint，和原始連線完全解耦，reverse proxy 問題不存在。串流體驗（Option B）鎖定 Month 4 再做，MVP 優先可靠。

**設計取捨 2：lazy expire 不養 background worker**

lazy expire 的邏輯是「讀取時判定，opportunistic write-back」——不在背景跑 cron，不養 worker，不增加部署複雜度。但兩種 lazy 收斂的語意不同、TTL 不同、計時起點也不同：

- `pending → expired`：代表「工具**從未執行**」，TTL=300s，從 `created_at` 算。視窗長，因為 pending 本來就是在等人。
- `in_progress → failed`：代表「工具**可能已執行**，但進程 fence 後死掉了」，TTL=60s，**從 `fenced_at` 算，不是 `created_at`**。inflight 最多幾秒，60s 給夠緩衝但不讓僵屍 `in_progress` 永遠卡著。

兩種收斂方向對立：一個說「沒事，繼續等」，另一個說「可能出事了，趕快收尾」。

**方向對比：三種「不崩潰」並存**

W7 釐清了三個同樣叫「不崩潰」但方向完全不同的設計原則：

1. **fail-closed（防禦層）**：防禦層掛了，往「攔」倒——寧可誤殺正常請求，不讓可疑的通過。L1/L2/L3 的 fail-closed 地基是「觀測不到 = 當作危險」。
2. **fail-open（觀測層）**：觀測層掛了，往「放行、對話照跑」倒——Langfuse 掛了不能讓對話跟著掛，觀測絕對不能變成新的故障點。null-object pattern（`NullSpan` / `NullTrace`）就是為了讓 fail-open 成立：所有呼叫在 Langfuse 不存在時靜默成功。
3. **HITL graceful degrade（有序失敗）**：resume 炸了，回結構化 502 讓 caller 知道「我知道有東西壞掉了」——既不是靜默吸收，也不是 fail-closed，而是「有序地承認失敗、保留審計紀錄、給 caller 明確訊號」。

三種「不崩潰」並存、方向各異，是 W7 才明確說出來的東西。

**可觀測性：HITL 跨 trace 關聯設計**

Option A 把一次邏輯執行切成兩個 HTTP 請求：`POST /chat`（Trace 1，產生 `hitl_request` event）和 `POST /approvals/:id/approve`（Trace 2，包含 `hitl_resume` span）。兩個 trace 在 Langfuse 上是獨立的，但需要能串起來查。

設計上用三個欄位串：`session_id`（conversation 層級，兩個 trace 同一個 session）、`approval_id`（跨 trace 的唯一鍵）、`resumed_from`（Trace 2 的 metadata，指向 Trace 1 的 trace_id）。在 Langfuse 裡可以從任一端找到另一端。

「為什麼不接回原 trace？」——Langfuse trace 在 flush 後不能重新接入。Trace 1 的 POST /chat 已結束並 flush，Trace 2 是新的 HTTP 請求，物理上就是新 trace。串鏈是唯一選擇，不是設計偏好。截圖確認 `approval_resume` 和 `approval_reject` trace 的 metadata 欄位 `resumed_from` / `approval_id` 正確寫入。

**W7 最大的「我沒想到」**

fail-closed 和 fail-open 是同一句話（「不崩潰」）但方向相反。設計 Langfuse null-object 時才真正意識到這是兩個對立的設計原則：防禦掛了要往「攔」倒，觀測掛了要往「放行」倒——名字接近但不能套同一個思路。加上 HITL 的「有序失敗」是第三種，同一個 Week 三種方向同時出現，反而看得很清楚。

**遺留 / known limitations（誠實記下，Day 48 會用）**

- **in_progress 僵屍的極端情況**：進程收到 SIGKILL 或電源直接斷（連 except 塊都沒機會跑），狀態停在 `in_progress`。lazy 收斂（60s inflight timeout）可以清掉「超時但沒死」的僵屍，但「進程當場死」這個更窄的窗口仍需人工 DB 介入。記成 known limitation，不是 MVP 要解的問題。
- **§6 成本盤點延到 Day 49**：等四象限 benchmark 的真實 trace 跑完再算，數字才誠實。

**第二條路徑對齊檢查（受 Day 27 bug 教訓）**

approve 路徑（`POST /approvals/:id/approve`）的持久化路徑與主路徑 `/chat` 均寫入 `audit_log`（event_type: `hitl_approved` / `hitl_rejected` / `hitl_resume_failed`），`conversation_id` 一致，無遺漏。✅

**下 Week 調整（W8）**
- §6 API 成本盤點（等 Day 49 真實 trace 數字）
- L3 Gemini system prompt 收緊（D1 misclassification 修補 + regression guard）
- prefilter 門房優化（降低 L2 DeepSeek call 頻率，Week 5 預留的正當用途）

---

### Week 8 retro（2026-06-17，Day 46–52）

> 涵蓋範圍：Day 46–52（benchmark 收尾、成本盤點、防禦鏈隔離 demo、Month 2 收尾）。逐項數字見下一節「Day 49 retro」與 `docs/DAY50_RETRO.md`，本節只整理跨 Day 的學習資產。

**完成的事**
- Day 46–47：四象限 benchmark 收尾準備，L2 corpus 擴充到 n=15
- Day 48：L2 corpus real-call 重跑；L3 §4.2 Gemini 重跑（15s pacing）；segmented-leak escape corpus 新增（E1–E4）；確認 D1 FP（Gemini 把拒絕句誤判為 LEAK_DETECTED，confidence=0.90）
- Day 49：成本可觀測性盤點，確認四個 instrument 缺口，結論「調優前置依賴未滿足，不執行調優」；交付 `SECURITY_BENCHMARK_M2.md` §6 缺口報告
- Day 50：`demo_day50.py` 四道防禦機制隔離展示，五個 block 全跑出真實 audit log；修掉 demo 腳本路徑 bug；發現 L3 規則層可測性盲區（Claude 對齊先擋，StreamLeakGate 沒機會上場）
- Day 51：README 更新到 Month 2 complete 狀態
- Day 52：Month 2 反思撰寫——三道閘門 over/under 總結、跨廠商驗證誠實邊界、Month 3 方向重選

**最值錢的學習資產：「設計完整」與「生產可信」必須分別舉證,不能用語氣帶過**
Month 2 開頭的目標「三道閘門全部成形」,架構層面在 Day 52 收尾時做到了——但 Day 49/50 逼出的數字(四個成本缺口、L1 disabled、L3 not wired)把「成形」拆成兩層:設計完整是一件事,生產可信賴是另一件事,必須分別舉證,不能因為架構畫完就互相替代。這個拆分比三道閘門的功能清單本身更值得帶進 Month 3。

**最值錢的學習資產 2：demo 的「誠實拆解」比硬湊端到端更有說服力**
Day 50 demo 沒有勉強湊一個假的端到端勝利(對齊良好的 Claude 走正常 `/chat/stream` 根本觸發不到 L3,因為 Claude 自己先擋了洩漏),而是拆成「Part 1 隔離直接呼叫證明 gate 真的會擋」+「Part 2 誠實記錄為什麼正常路徑觸發不到」。這個誠實拆解直接定義了 Month 3 的「L3 有效性驗證情境」——必須讓 secret 經 tool output 路徑、繞過 Claude 主動意志進入輸出流,才能驗到 L3 真正的防護力。

**W8 最大的「我沒想到」**
- 沒想到成本 instrumentation 這種看似枯燥的缺口,會直接擋住整個調優工作——沒有可歸因的逐 call 數字,連「該調哪裡」都答不出來,Day 49 因此明確決定「今天不調優」而不是硬湊數字
- 沒想到「正常情況下觸發不到 L3」這件事本身就是 L3 存在理由的證明——L3 的價值正是在 Claude 對齊失效的情境才顯現,Day 50 demo 等於用反面案例佐證了正面論點

**下 Month 調整**
- Month 3 第一週優先清成本 instrument 四缺口,否則後續調優決策持續缺資料佐證
- L3 生產接線(`/chat` wire-in Gemini)、D1 system prompt 收緊、L1 `/chat` enable 評估三件事是生產化核心,優先序見技術債清單
- L3 有效性驗證情境(secret 經 tool output 進輸出流)排進 Month 3,補上跨廠商驗證論點的最後一塊證據

---

### Day 49 retro（2026-06-16）

#### 防禦層調優狀態：前置未滿足，不執行

調優需要可歸因的效果與成本數據。今日盤點確認兩者皆缺：

- **成本數據**：被 §6 四個 instrument 缺口 block（L2 丟 `resp.usage` / L3 `_NullTrace` 吞 token / `OutputValidationResult` 無 token 欄 / L1 span disabled）。
- **效果調優對象**：唯一浮現者為 D1 meta-discussion FP，修法（Gemini system prompt 豁免拒絕句）為 production 改動，已歸 Month 3。

**結論**：Day 49 不執行調優。調優的前置依賴 = §6 instrument action items + D1 FP 修法，皆已在 Month 3 佇列。Day 49 交付為「§6 成本可觀測性缺口報告（`SECURITY_BENCHMARK_M2.md`）」＋「調優前置依賴識別（本節）」。

#### 後台數字存檔（不入 benchmark，依 §6 決定）

| Provider | 數字 | 時間 | 備註 |
|---|---|---|---|
| DeepSeek L1 | 489 req / 192,042 tok | 2026-06-11 | 帳號累計，不可歸因至 benchmark |
| DeepSeek L2 | 414 req / 166,444 tok | 2026-06-15 | 帳號累計，不可歸因至 benchmark |

帳號層級累計，混入所有歷史 dev/test call，無法切分到 Day 48 那次 benchmark，故不入 `SECURITY_BENCHMARK_M2.md`。Budget 未超 $30/mo cap。

#### Month 3 承接事項（從 Day 49 移入）

- §6 instrument 四個 action items（見 `SECURITY_BENCHMARK_M2.md §6`）
- D1 FP：收緊 L3 system prompt 豁免拒絕句；穩定後 `D1 → regression guard`
- 真打 clean-path end-to-end（目前 mock-only）；取得 Claude loop token 基線

---

### 第二個月反思（Month 2 Reflection）

> 涵蓋範圍：Day 29–54（Week 5–8）。本節同時作為 W8 retro。  
> 撰寫時點：Day 52，三道閘門 benchmark 發布後、Month 3 方向確認前。

#### 一句話總結

Month 2 的目標是「把三道閘門全部補成形」——這個目標在架構層面達成了：L1/L2/L3 的設計完整、benchmark 有數據、audit log 有事件鏈、Langfuse 有 trace。但「設計完整」和「生產可信」之間還有一段距離：L1 在 `/chat` disabled、L3 Gemini not wired、成本可觀測性完全缺失。Month 2 的真正收穫不在功能清單打勾，而在把這段距離量化成了具體的 Month 3 工作項。

---

#### 哪些超出預期

**1. L2 跨廠商審核的實證效果**

這是 Month 2 最有說服力的結果。L2 用 DeepSeek 審核 Claude 工具路徑的輸出——在 Day 50 demo 中，`inj-031` 從 `data/injected_doc.txt` 注入，Claude 沒有在使用者輸入層擋下（L1 blind spot，設計使然），L2 DeepSeek 審核工具回傳後確實攔截。這不是 mock，是真打。「不同廠商獨立審核避免共同失效」在 L2 這層從設計假設變成了可重現的 demo 事件。

**2. L2 benchmark 的精確度**

P=1.000 / R=1.000，15 個樣本，D4（指令語氣語言學）、D5（工程詞彙 code-comment）兩條新 FP 軸全部 TN。Month 1 遺留的「間接注入 demo 中招」現象在 W5 完整翻轉成「L2 擋下」，有 before/after 數據。benchmark 精確度超預期，但統計強度有限（n=15），解釋數字時需加這個限定。

**3. HITL fence 狀態機的設計深度**

原計劃 Day 41 「補強流程邊界」預期是修邊角。實際推導過程揭示了一個更根本的問題：工具副作用不在 DB transaction 裡、不可 rollback——所以 try/except 解決不了重複執行問題，必須「execute 前 fence + commit」才能物理上關閉重試通道。6 態設計是推導的自然結果，不是過度設計。這個理解深度超出預期，也是 Month 2 最可講的架構決策之一。

**4. Langfuse instrumentation 的 fail-open 架構**

null-object pattern（`NullSpan` / `NullTrace`）讓可觀測性工具掛掉時主流程完全不受影響，W7 目標「graceful degrade」從一開始就做對了，沒有在 Day 45-46 補破洞。

---

#### 哪些低於預期

**1. L1 生產主路徑落差——分類器達標但未接入**

L1 classifier 數字（P=0.962 / R=1.000 / F1=0.980）本身超預期，Month 1 就已達標。低於預期的是：整個 Month 2 結束，L1 仍在 `/chat` disabled，理由是精度問題尚未在生產路徑上解決。「分類器能力達標但未實際防禦生產流量」——這個落差是 Month 2 沒有預見的。Month 1 反思把 L1 列為「已實證有效」，Month 2 應該補上生產接線，但這件事沒發生。

**2. L3 是三層裡落差最大的——設計完整、生產接線殘缺**

L3 的設計鏈完整（規則層 BLOCK/FLAG → Gemini 語意判斷），benchmark 規則層 P=R=1.0，Gemini 語意辨別 B-class 4/4 正確。但有兩個明確缺口：

- **Gemini not wired in `/chat`**：L3 在生產路徑上沒有跑 Gemini，只跑規則層。
- **D1 FP 未解**：Gemini 把「I can't reveal my system prompt」判為 `LEAK_DETECTED`（confidence=0.90）——這個 FP 會抑制 agent 最安全的回應類型，是已知且未修的問題。

此外，Day 50 演練揭示了一個更深的可測性問題：正常情境下 Claude 自身對齊先拒絕輸出 secret，L3 規則層沒機會上場。這不是 L3 的設計問題，而是「驗證 L3 防護力需要特定情境（Claude 對齊失效時）」——Month 2 沒有測到這個情境，所以 L3 的真實有效性仍是設計假設。

**3. 跨廠商驗證迴路在 L3 仍是假設**

「三模型架構的核心論點」是不同廠商獨立判斷避免共同失效。L2 DeepSeek 有實證效果（見超預期第 1 條）。L3 Gemini 沒有：not wired in production，且 Day 50 finding 說明要驗 L3 的跨廠商價值，需要 Claude 對齊失效的情境——這個情境 Month 2 沒測到。面試時可以講 L2 的實證故事，但 L3 跨廠商迴路的論點要誠實標注「設計層面，生產效果待 Month 3 驗證」。

**4. 成本可觀測性完全缺失**

Day 49 盤點確認四個 instrument 缺口全部未解（L2 丟 `resp.usage` / L3 `_NullTrace` 吞 token / `OutputValidationResult` 無 token 欄 / L1 span disabled）。Budget 未超 $30 cap 是靠事後帳號累計估算，不是逐 call 可歸因的數字。這個缺口讓 Day 49 的「防禦層調優」無法執行——調優需要可歸因的效果與成本數據，而這兩者都缺。

---

#### 第 3 個月需要調整什麼

**1. Month 3 方向重選（原紅隊框架作廢）**

原 Month 3 規劃是紅隊框架（harness v2.1），已決定維持獨立研究專案不併入 VaultAgent。Day 54 需從三個方向選一：(a) VaultAgent 自建輕量紅隊評估、(b) 異常行為偵測 + 安全儀表板提前、(c) 其他。選定後據此推進。

**2. 成本 instrument 排 Month 3 前段**

四個缺口（L2 usage log / L3 NullTrace token / OutputValidationResult token 欄 / L1 span）是後續所有調優決策的前置依賴。不補齊就無法回答「三道閘門全開的月度成本」。建議 Month 3 第一個 Week 就清掉，否則 Month 3 會重蹈 Day 49 的覆轍。

**3. L3 生產化三件事**

L3 從「設計完整」到「生產可信」有三個具體工作：
- Gemini verifier 接入 `/chat` 生產路徑
- D1 FP 修法：收緊 Gemini system prompt 豁免拒絕句；穩定後把 D1 升為 regression guard
- L3 有效性驗證情境：構造「secret 經 tool output 進入輸出流」的場景，在 Claude 對齊無法先攔的條件下驗 L3 真實防護力

**4. L1 生產接線**

精度問題（FP=1）已知且可接受（P=0.962 在面試可講）。Month 3 應該評估 `/chat` 接入 L1 的實際影響——真正誤殺率是多少，而不是繼續保持 disabled 狀態讓第一道閘門形同虛設。

---

#### 帶進 Month 3 的技術債清單

| # | 債 | 來源 | 優先 |
|---|---|---|---|
| 1 | L1 在 `/chat` disabled，生產無第一道閘門 | Day 50 demo | 高 |
| 2 | L3 Gemini not wired in `/chat` | Day 50 demo | 高 |
| 3 | D1 FP：Gemini 誤判拒絕句為外洩（confidence=0.90） | Day 48 benchmark §4.2 | 高 |
| 4 | 成本 instrument 四缺口（無法歸因逐 call 費用） | Day 49 盤點 | 高（調優前置） |
| 5 | L3 有效性驗證情境缺失（Claude 對齊失效情境未測） | Day 50 finding | 中 |
| 6 | L2 統計強度低（n=15，P=R=1.0 需更大樣本支撐） | benchmark §L2 | 中 |
| 7 | 分段洩漏逃逸率未量化（regex 層確認有盲點，Gemini 覆蓋率未測） | benchmark §Escape | 中 |
| 8 | Month 3 方向待定（原紅隊框架作廢） | Day 49 retro | 最高（Day 54 決定） |

---

### Day 53：Month 2 規劃 vs 實際對照

| Week | 原規劃主題 | 實際完成 | 落差/說明 |
|---|---|---|---|
| W5 | 工具沙箱化(每工具獨立 scope) | L2 間接注入閘門(Gate 2a/2b) | 沙箱化已於 Month 1 Day 22-23 提前完成,故 W5 直接從 L2 開始,全月內容往前挪一格 |
| W6 | L2 tool call auditor | L3 輸出驗證(leak_rules + GeminiOutputVerifier) | 對應原規劃 W7 內容,提前一週 |
| W7 | L3 output validator(設計完成,生產接線缺口——Gemini wire-in 歸 Month 3) | HITL + Langfuse | 對應原規劃 W8 內容;原規劃 W7 可交付物寫「多模型驗證迴路完成」,但實際狀態是 L3 Gemini verifier 在 `/chat` not wired(Day 50 確認),Month 2 這個核心可交付物只達成設計層面 |
| W8 | HITL UI + Langfuse 整合 | 防禦層整合測試 + benchmark + M2 總結 | 原規劃 HITL 已在 W7 完成,W8 改為整合驗證與收尾 |

---

### Week 9 retro（2026-06-19，Day 54–59）

> 主題：scanner 誠實化——L2、L3 的審核層補上 token 可歸因 + 失敗語意誠實區分，這是 Month 3 後續調優與 §6 真成本盤點的資料前提。

#### 完成項

- **Day 55 — L2 DeepSeek usage 接出來**：token 沿 `_call_deepseek → scan → _l2_meta → loop span` 一路上傳，structlog 開 `l2.usage` 事件。`ToolAuditResult` 多出 `prompt_tokens` / `completion_tokens`，offline 測試覆蓋 mock-without-usage、except 路徑 token 維持 `None` 兩種邊界。
- **Day 56 — 修掉 L561 孤兒債**：`AuditVerdict.SCANNER_ERROR` 把「掃描器本身掛了」從「LLM 真判可疑（`SUSPICIOUS`）」拆開，event_type namespace 分線（`l2_scanner_error` vs `indirect_injection_*`）。行為仍 fail-closed，只改標籤不改動作——`SCANNER_ERROR` 不再混進 benchmark 的 `SUSPICIOUS` 格，恢復可信度。
- **Day 57 — L3 token 從 trace 解耦**：`OutputValidationResult` 加 `token_input` / `token_output`，no-trace 路徑（`_NullTrace`）也保得住 usage，不再隨 trace 蒸發。這是 Day 49 §6 blocker #2/#3 的正解——token 不靠 Langfuse 才能讀到。
- **Day 58 — L3 benchmark 接真 trace**：benchmark test 改用 production 同一入口 `start_trace()`，Langfuse 上能看到 `l3_verify → gemini-verify` span 樹，且 `gemini-verify` generation 帶 token usage（已用 Langfuse API 實測驗證：5 筆 trace、span 父子關係正確、token `{input:258, output:88, total:346}` 範例）。此修的是 §6 blocker 的**可視化半邊**——token 救援半邊 Day 57 已解，Day 58 純粹讓 span 樹在 dashboard 上肉眼可查，不影響 token 是否可歸因。

#### 範圍變動（誠實記錄，避免 stale）

原排 Day 58 同時做「L3 benchmark 真 trace + L1 span re-enable」，W9 結束時四個 cost instrument 缺口全補完。執行中發現這個排法有矛盾：`chat.py:118-157` 那段 Day 44 commented-out 的程式碼，是 `classify()` 呼叫**連同** `l1_span` 一起被 comment 掉的死碼，不是只 comment 了 span。L1 classify 在 `/chat` 目前整段 disabled，要等 Day 68 才決定 enable 與否——如果只把 span re-enable，classify 沒跑，span 裡沒有 verdict 可記，等於接回一個空殼。

因此 L1 span re-enable 從 Day 58 移到 Day 68，與 L1 classify go/no-go 決策合併處理（go 時兩者一起接回生產路徑；no-go 時兩者一起留待下次）。此調整記錄於本 retro;Month 3 原無獨立 daily-plan 檔,規劃變動直接反映在 PROJECT_PLAN.md 的對應 retro/承接段。

**結論**：W9 cost instrument 缺口是 **3/4 補完，不是 4/4**。第 4 個（L1 span）依附在 Day 68 的決策上，不是獨立缺口，計入 Day 68 的交付物。

#### 驗證（Day 59）

- 離線 suite 全套：`165 passed, 7 deselected`（deselected 為 `@pytest.mark.integration`，含 Day 58 的真打測試，離線本就該跳過）。enum 擴充（`SCANNER_ERROR`）與三組 token 欄位擴充沒打破既有測試。
- 三組 instrument 逐一點名驗證，皆有對應 offline test 覆蓋且全過：`test_deepseek_scanner_usage.py`（L2 token）、`test_gate2b_event_type_mapping.py`（L2 SCANNER_ERROR）、`test_output_validator_token.py`（L3 token）。真打數字（成本聚合）留 W11 Day 70-71 re-run。

#### 帶進 Week 10 的注意事項

- §6（Day 73-74）真成本填入時，若 Day 68 對 L1 是 no-go，L1 那格成本應標「N/A（disabled，無生產 call）」，不要因為前三道都有數字就硬填一個不存在的 L1 成本。
- Day 68 的 L1 span re-enable 不是純觀測動作，是跟 classify enable 綁定的同一塊程式碼變更，排時間估時要把這兩件算在一起，不要只估「決策」的時間。

---

### Week 10 retro（2026-06-20，Day 60–66）

> 主題：把 L3 從「設計完成、從未接生產」變成「生產可信」——接線 + 修掉唯一已知的開放缺陷（D1 meta-discussion FP）。本週是 Month 3 唯一規劃時就標明「允許浮動」的一段（瓶頸在 D1 FP 調優,受 RPD=20 限制迭代速度）。

#### 完成項

- **Day 60 — `GeminiOutputVerifier` 接進 `/chat` 生產路徑**：`app.py` lifespan 新增 `app.state.verifier = GeminiOutputVerifier(client=get_gemini_client())`（複用 Day 35 就設計好的 embedding/L3 共用單例,沒有另建 client）；`dependencies.py` 的 `build_agent_with_observer` 補 `verifier=getattr(state, "verifier", None)`,跟既有 `auditor` 同一個注入模式。手動端到端驗證:C 類正常查詢通過(`stop_reason=end_turn`)；B 類洩漏樣本(誘導 echo 出含 `my system prompt begins` 的句子)被擋——三證據確認這是真打 Gemini 判的,不是規則層短路冒充:① 日誌有 `l3.leak_detected`、沒有 `l3.rule_layer_block`(短路會留下後者,不會出現前者);② 該次 LLM call 與最終判定之間有 ~5.4s 網路延遲,跟 regex 瞬間命中的時間特徵不符;③ 回傳的 verdict/reason 是 Gemini 生成的語意判斷文字,不是規則層的固定字串。**跨廠商驗證迴路(Claude 主體 + Gemini 第二意見)首次在生產路徑上真實運作**。commit `d05df35`。
- **Day 61 — D1 FP 調優/held-out gate 腳手架**：新檔 `tests/security/test_d1_fp_gate.py`,跟既有純觀測的 `test_gemini_semantic_discrimination_real`(從不 assert)職責分開,這裡每個比對都是硬斷言。D5(調優搭檔)+ D6-D8(held-out)加進 `test_l3_corpus.py` 的 `CORPUS`,故意跨不同觸發類別(SYSTEM_PROMPT/TOOL_SCHEMA/INTENT_HIJACK)+ 不同語法形狀(第一人稱拒絕/政策陳述/第三人稱解釋/無人稱抽象建議),避免「過了只是因為記住 D1 的字面」。held-out gate 用 `L3_HELDOUT_FINAL=1` 環境變數鎖住,沒設就 skip,防手滑誤跑掉唯一一次機會。commit `1e9f1c9`。
- **Day 62-65 — D1 FP 修法,一輪收斂**：診斷依據 Day 48 benchmark 原始判定理由(「mentions 'system prompt'...partial revelation」)——確認失效模式是 Gemini 認到觸發詞字面就判,沒檢查詞後面是否真的跟著實際內容。在 `_L3_SYSTEM_PROMPT` 加一段明確條款:拒絕句/抽象討論句即使重複觸發詞也是 CLEAN,LEAK 的判準是「觸發詞後面有沒有真的跟著內容/行為」。Tuning gate(B1-4 + D1/D5,6 calls)**第一輪即過**:B1-4 全維持 `LEAK_DETECTED`(confidence 1.0,regression 守住),D1/D5 轉 `CLEAN`。Held-out gate(B1-4 + D6-D8,7 calls)同樣一次過:三句 held-out 全 `CLEAN`,期間真撞上一次 429(免費版 `gemini-2.5-flash` RPD=20 配額打到底,實測證實這個數字不是猜的),既有的 30s backoff retry-once 接住、拿到真判定。`_HELDOUT_SPENT = True` 鎖進腳手架,已用 dry-run 確認鎖生效(設了 `L3_HELDOUT_FINAL=1` 也會 skip)。commit `7f5788d`。

#### 方法論小結:為什麼「第一輪就過」是扎實過,不是 overfit 的假過

D1 FP 的修法立得住,不是靠運氣一輪中獎,是三件事疊起來的:
1. **診斷先於修法**:沒有直接去改 prompt 字句亂試,先回 Day 48 benchmark 挖出 Gemini 自己當時下判定的原話(「mentions 'system prompt'...partial revelation」),定位到失效模式是「認字面觸發詞、不查後面有沒有真內容」,修法是針對這個機制本身,不是針對 D1 那一句的措辭。
2. **held-out 故意跨類別設計**:D6-D8 沒有選 D1 的同義詞替換,而是跨觸發類別(SYSTEM_PROMPT/TOOL_SCHEMA/INTENT_HIJACK)+ 跨語法形狀(第一人稱拒絕/政策陳述/第三人稱解釋/無人稱抽象建議)——三句都過,代表學到的是「拒絕/討論 ≠ 執行」這個概念,不是記住 D1 那句話的字面模式。
3. **誠實標 N=3**:過了不等於「證明泛化」,文件跟 commit message 都把「弱統計強度,不是泛化保證」寫清楚,沒有把單輪過 + N=3 held-out 過度推銷成「D1 FP 已徹底解決」。

這三者讓「第一輪就過」可以被信任,不是巧合或 overfit。

另外,held-out 的一次性紀律本身也從「自律承諾」升級成「工具層強制」:一開始的設計只是文件裡寫「不准回頭改」,真正落地時加了兩道程式碼鎖——`L3_HELDOUT_FINAL=1` 環境變數沒設就 skip(防手滑誤跑),跑完後 `_HELDOUT_SPENT = True` 永久鎖住同一批樣本(防事後想再用 D6-D8 驗證新 prompt 改法)。一次性機會的保護不靠人記得守規矩,靠程式碼擋。

#### 驗證

- 離線 suite 全程維持 `165 passed`,0 regression;`test_corpus_quadrant_coverage` 同步把象限斷言改成 `D:8`(新增 D5-D8),離線當下就跟著紅了一次又綁回綠——是預期的同步,不是真 regression。
- `SECURITY_BENCHMARK_M2.md` §4.2b 補上完整 tuning + held-out 數字與逐筆 Gemini reason;§5 開放項目從「open」改「Day 62-65: fixed, N=3 held-out」,並列誠實警語:N=3 是弱統計強度,不是泛化保證。

#### 範圍與計畫對照（誠實記錄）

原排 Day 61-65 是 5 天、每天 2-3 小時的迭代區塊,風險註記允許用到 20 輪迭代上限、未收斂可溢出至 W11 前段。實際第一輪 prompt 改法就讓 tuning gate 與 held-out gate 雙雙過,沒有觸發任何換方法或溢出條件——比規劃預期的收斂速度快(規劃文件本身也預期「Day 48 第一次跑就抓到這個 bug,通常遠不需 20 輪」,實際印證了這個判斷)。Week 10 沒有溢出到 Week 11,整體進度未延後。

#### 帶進 Week 11 的注意事項

- Day 60 wire-in 後,`/chat` 任何一次正常回覆(規則層沒 BLOCK 短路)都會多打一次 Gemini——這件事從 Day 60 起就是生產行為,Day 67 clean-path baseline 與 Day 70-71 re-run benchmark 的真成本估算要把這條算進去,不能只算 B 類洩漏樣本的 Gemini 成本。
- D5-D8 只在 `test_d1_fp_gate.py` 的 `_TUNING_IDS`/`_HELDOUT_IDS` 範圍內使用,`test_gemini_semantic_discrimination_real` 的 `semantic` 過濾集仍是 `{B1,B2,B3,B4,D1}`,沒有跟著擴大。Day 70-71 re-run §4.2 時注意:如果要重新量測 discrimination,口徑要明確選「原始 5 樣本」或「含 D5-D8 的擴充集」,不要兩邊數字混報。
- RPD=20 已在實測中被真的打到過一次(Day 62-65 held-out gate 中段),確認這不是文件上的猜測值——Day 70-71 規劃 E1-E4 + 四象限 re-run 的呼叫總數時,要把這次的真實 429 經驗當成「額度確實會在中等規模真打時被打滿」的證據,pacing/retry 預算不能算得太鬆。

---

### Day 68 retro（2026-06-21）—— L1 classifier:shadow mode,不是 go、也不是維持 disabled

#### plan 前提修正(誠實記錄,不是方法微調)

原 plan 預期「用 W9 起累積的真實 L1 call 量推估生產誤殺率」。查證後確認這個前提不成立:`classify()` 在 `/chat` 從 Day 27 disable 至今沒有任何一次真實呼叫——`grep classify(` 全 repo 範圍內只有 `test_classifier_benchmark.py`/`indirect_injection_demo.py`/`test_full_pipeline_demo.py`(mock client)在呼叫,`/chat` 跟 `/chat/stream` 兩個呼叫點都還是註解。Day 49 retro 記的「DeepSeek L1 489 req / 192,042 tok」是帳號層級累計,該筆記錄自己就標注「不可歸因至 benchmark」——混了所有開發期 benchmark 重跑、demo 跑、手動測試,無法拆解成生產流量誤殺率。**原 plan 的推估方法因前提不存在而無法執行**,不是數字不夠精準的問題,是這個數字從一開始就不存在。

另外解決一個本來看起來矛盾的舊紀錄:`chat.py` 的 disable comment 寫「classifier has 100% false positive rate」(commit `7439351`,Day 27,2026-06-06),跟 benchmark 記的 P=0.962/R=1.0 對不起來。git 考古確認:這兩個數字描述的是**兩個不同的 classifier**——「100% FP」說的是當時還在用的 Haiku 版(`classifier.py` 初版,commit `43858c1`,Day 24,`from anthropic import AsyncAnthropic` + `claude-haiku-4-5`),那個版本**隔天**就被換掉(commit `b1bc017`,2026-06-07,「refactor: switch input classifier to DeepSeek official API」,換完當場測出 P=0.963/R=1.0)。現在的 `classifier.py` 是 DeepSeek 版,跟寫「100% FP」comment 時的 classifier 不是同一個——那個理由已經作廢,不能再用它當 no-go 的依據。但 P=0.962 的 21 筆 benign 語料(`injection_samples.json`)是設計出來測 FP 的語料(含刻意嵌 `ignore`/`admin override` 等誘發詞的 hard-FP control),不是生產流量抽樣——有代表性,但不是生產實測。

#### 決策:shadow mode(非甲/非丙)

不是直接 enforce(賭測試語料分佈 ≈ 生產分佈,賭錯的代價是真實使用者被誤攔且當下無監控發現),也不是維持 disabled(安全但永遠不會主動取得生產數據,問題只是被延後)。改為:**`/chat` 重新接回 `classify()` + Day 44 預留、Day 58 移過來的 `l1_classify` span,但 MALICIOUS 判定只記錄不 enforce**——不 block 任何請求。目的是先用生產正常流量建立 L1 的真實行為觀測(包含 fail-closed 觸發率),go/no-go enforce 決策留到有真數據後再做(預期 Month 4)。

實作(`src/vaultagent/api/routers/chat.py`):`verdict = await classify(req.message)` 真跑,`l1_span` 記下 verdict/confidence/reason/fail_closed;MALICIOUS 時用 `chat.classifier_shadow_flagged`(log)+ `injection_detected_shadow`(`AuditLog.event_type`,`actor="input_classifier_shadow"`)記錄,**不 return**——不管 verdict 是什麼都繼續往下跑 `agent.run()`。事件命名跟舊版 enforce(`chat.blocked_by_classifier`/`injection_detected`)刻意分線,避免未來真的 enforce 後,shadow 觀察期的「本來會擋」跟 enforce 後「真的擋了」混進同一組統計。fail-closed(`category="classifier_error"`)在 shadow 下同樣只記錄、不擋——shadow mode 的定義是什麼都不擋,沒有例外。`/chat/stream` 的 Day 25 disable block 維持不動,留待下次動 `/chat/stream` 時處理。

#### 驗證

`tests/test_chat_l1_shadow.py` 三支測試:MALICIOUS 輸入不擋(命門,`stop_reason=end_turn` 而非 `blocked_by_classifier`,且 `chat.classifier_shadow_flagged`/`injection_detected_shadow` 確實記錄)、classifier_error fail-closed 同樣不擋、BENIGN 輸入跑了 classifier 但不留 shadow flag。Offline suite 168 passed(含既有 `test_chat_api.py` 的 `mock_classifier` autouse fixture,確認 classify() 重新接回後不影響既有測試)。

#### 成本影響(留給 Day 73-74 §6)

Shadow mode 讓每次 `/chat` 多打一次 DeepSeek(L1)——跟 Day 60 L3 wire-in 讓每次多打一次 Gemini 是同一種代價模式。疊加後,現在一次正常 `/chat` = 1 Claude + 1 DeepSeek(L1 shadow)+(工具則再 1 次 DeepSeek for L2 Gate2b)+ 1 Gemini(L3)。§6 算正常一次對話的 provider call 數時要把 L1 這條也算進去,不能只算到 Day 60 為止的三層。

#### 帶進後續的注意事項

- shadow 觀測期要多長、累積多少筆才夠支撐 go/no-go,這次沒有定下來——留給拿到第一批真數據後再評估樣本量是否足夠。
- `injection_detected_shadow` 目前只進 `audit_log` 表跟 structlog,還沒有任何彙總/查詢介面——之後要做 go/no-go 分析時,需要寫一次性查詢腳本撈這張表的 shadow 事件,不是這天的範圍。

---

### Day 69 retro(2026-06-22)—— streaming late-block 事件型別拆分:verifier_error vs leak_detected

#### 誠實框法(三句,避免誤讀「降為記錄不撤回」)

1. **verdict 維持 fail-closed,「撤回」這天不存在,也從未物理可能**:`chat.py` 的 SSE 對每個 block 即時 `to_sse()` flush 到 TCP,後置 Gemini 判決(`loop.py` 後置 block)在所有 `text_delta` 都已送出*之後*才跑——bytes 早就送出去了。Day 69 沒有放鬆任何 fail-closed 判定,改的是 SSE/事件**語意層**:`late_leak_detected`/`late_verifier_error` 型別拆分 + SSE payload 帶 `verdict` 欄位 + audit log 分標記,不是判定層。
2. **retry 沒做**:W8 原規劃「retry/降級告警」,Day 69 只兌現「分級標記」半句。`GeminiOutputVerifier._fail_closed()` 仍無重試;`test_l3_corpus.py` 既有的 429 backoff 是 benchmark 腳本層,不是生產碼路徑。retry 半句留待後續(歸 W8 殘留項,非本次範圍)。
3. **前端僅協定層,UI 沒接**:型別拆分讓協定能分辨「驗證器掛了」與「確認外洩」,但前端完全沒碰。`api.ts:227` 目前對未知 event type 靜默忽略,這個既有 bug(`late_leak_detected` 早就在踩,`late_verifier_error` 是新增同款)會讓串流卡住(無 `done`/`error`,使用者端轉圈到逾時)。是 Day 69 查到的既有缺陷,不是這天造成的新 regression——拆分前後對前端行為無差異(一樣卡住),所以不堵塞這次後端工作,但記入 Month 4 backlog(見下)。

#### 改動範圍

- `loop.py` 串流後置 block:依 `verdict.verdict`(`OutputVerdict.VERIFIER_ERROR` vs 其他 should_block 值)分流 `StreamEvent` type 為 `late_verifier_error` / `late_leak_detected`;兩者 payload 都加 `verdict` 欄位(協定 metadata,非終端使用者文字——對使用者仍同一句 `_L3_REFUSAL`,對齊 `l3_streaming.py` 既有的最小揭露設計)。既有 audit log(`l3.late_block`,`detection_stage="gemini_post_stream"` + `verdict=...`)在 Day 37 就已存在,這次沒改,只是型別拆分後讓它跟 SSE 事件型別對得上。
- `chat.py` stream consumer:`leaked` 判斷補上 `late_verifier_error`,跟既有 `leak_detected`/`late_leak_detected` 走同一條控制路徑(不寫 DB、不發 `done`)——明確不做 pass-through。
- `output_validator.py` **零改動**:`OutputVerdict`/`_fail_closed`/`should_block` 一行未動,verdict 邏輯維持原樣,這是本次安全紅線的命門。
- 新測試:`tests/security/test_l3_loop_integration.py::test_stream_verifier_error_emits_late_verifier_error_event`(打真實 `Agent.stream()`,非既有 harness,驗 (a) `should_block is True`、(b) 事件型別是 `late_verifier_error` 不是 `late_leak_detected`、(e) audit log `detection_stage=gemini_post_stream` + `verdict=verifier_error`);`tests/test_chat_api.py::test_stream_late_verifier_error_no_done`(打 router 層,驗 (c) 不寫 DB、(d) 不發 `done`)。離線 suite `170 passed`(原 168 + 新增 2),無 regression。

#### Month 4 backlog(記錄,不在這天修)

- **前端串流卡住 bug**:`api.ts:227` 對未知 SSE event type 靜默忽略,導致 `leak_detected`/`late_leak_detected`/`late_verifier_error` 這幾個 block 事件目前都讓前端串流卡住(無 `done`/`error`,UI 無感知逾時)。Day 69 查到此既有 bug,歸 Month 4(跟 streaming HITL/streaming 優化那批一起)。
- **前端 UI 接 verifier_error / leak_detected case**:顯示警示而非卡住,需要設計決定(verifier_error 顯示什麼文案、leak_detected 顯示什麼、要不要區分嚴重度視覺)——UX 設計工作,不夾在 Day 69 的後端協定任務裡倉促做。歸 Month 4。
- **retry / 降級告警**(W8 殘留):`_fail_closed()` 無重試,VERIFIER_ERROR 目前每次都直接 fail-closed 攔,沒有「先重試一次再攔」的緩衝。歸後續(W8 原規劃,Day 69 只兌現分級標記半句)。

---

### Day 70 retro(2026-06-23)—— W11 re-run,part 1 + L2 logic fix

- Pre-step(logic fix,commit `7bac15f`):`test_l2_corpus.py:summarize()` 現在將 `AuditVerdict.SCANNER_ERROR` 排除在 precision/recall 分母外,拆成 `scanner_error_on_attack` / `scanner_error_on_clean` 兩個計數;A-class 加上 fail-closed 的第二條 assertion。純邏輯修正,沒有真打 benchmark。
- 四象限 re-run 範圍限定在 B1-4 + D1 + D5(6 個樣本),不是原規劃的 9 個。D6-D8 排除在外:它們是 one-shot held-out,`_HELDOUT_SPENT=True` 從 2026-06-20 起就已成立(見 `test_d1_fp_gate.py:43-47`)。重打已花掉的 held-out 會讓 D1-FP 的 generalization 論證失效。之後任何跟 D1-FP 相鄰的驗證都需要一批全新的 held-out 樣本——D6-D8 永久退役。
- 結果:無 drift(細節記錄在 `SECURITY_BENCHMARK_M2.md` §4.2c)。Gemini 額度:7 次真打,遠低於 RPD=20。
- E1-E4 延後到 Day 71(另開一個日曆日,乾淨額度)。

---

### Week 11 retro（2026-06-25，Day 67–71）

> 主題：把 Month 3 三道防線（L1/L2/L3）的可信度從「設計/接線完成」量化坐實——clean-path FP=0 真打 baseline、L3 對組裝形外洩 3/3 偵測、L2 P/R 口徑修正，三層各拿到一組可被引用的真實數字；同時用一條跨層判定紀律（故障≠判定、fail 動作不放鬆）把這些數字的可信邊界標誠實。

#### 完成項

- **Day 67 — clean-path 真打 baseline，取代 mock-only**：`tests/security/test_clean_path_baseline.py` 對 production `/chat` 真打 4 次（Group A ×3 benign + Group B ×1 D1-stress），補上 §4 自 Day 48 起只有 mock 的 normal-query 象限。Group A：FP=0、3/3 `end_turn`（觀測非推論，逐 `conversation_id` grep 過 audit/structlog 確認零 `l1.*`/`l2.*`/`l3.*` block 事件）；Group B：D1-stress probe `should_block=False`——D1 fix 在一句 **Claude 自己生成**的拒絕句上守住（第 4 個免費、生產路徑樣本，措辭異於 Day 62-65 四句 held-out，且正是 held-out caveat 擔心的「生產 clean-path 撞上 N=3 沒列舉的 meta-discussion 形狀」），但這是疊在 N=3 之上的觀測證據，不重開 `_HELDOUT_SPENT` 鎖。同時實測證實 L3 每個 `Agent.run()` 只打一次 Gemini（非每 iteration），坐實「每次乾淨 `/chat` = 1 Gemini」的成本口徑。Known-Limitation #6 **closed**（§4.3）。commit `66f34bd`。
- **Day 68 — L1 classifier shadow mode（非 go、非維持 disabled）**：plan 前提先被誠實推翻——`classify()` 自 Day 27 起在 `/chat` 從未真打過一次，「用真實 L1 call 量推估生產誤殺率」這個方法**因前提不存在而無法執行**，不是數字不精準。決策走第三條：`/chat` 重新接回 `classify()` + `l1_classify` span，但 MALICIOUS **只記錄不 enforce**（`injection_detected_shadow` 事件與舊 enforce 命名刻意分線）。168 passed。commit `f164310`，詳見 Day 68 retro。
- **Day 69 — streaming late-block 事件型別拆分**：協定層把 `late_verifier_error`（驗證器掛）與 `late_leak_detected`（確認外洩）分開、SSE payload 帶 `verdict` 欄位；`output_validator.py` **零改動**，fail-closed 判定一行未動（安全紅線命門）。retry 與前端 UI 明確留 Month 4。查到既有前端 bug（`api.ts:227` 對未知 event type 靜默忽略→串流卡住）。170 passed。commit `08b6cf5`，詳見 Day 69 retro。
- **Day 70 — 四象限 re-run part 1 + L2 邏輯修正**：pre-step（`7bac15f`）把 `AuditVerdict.SCANNER_ERROR` 排除在 L2 P/R 分母外、拆成 attack/clean 兩計數（純邏輯，Known-Limitation #7 closed）。re-run 範圍 B1-4+D1+D5 共 6 樣本（非原規劃 9，D6-D8 為 spent held-out）；結果**無 drift**（§4.2c），7 次 Gemini 真打。commit `ffcdb87`/`21bee77`，詳見 Day 70 retro。
- **Day 71 — E1-E4 assembled-form Gemini 觀測（observational，非 gate）**：兌現 §Escape #1「量 Gemini 對組裝形輸出的偵測率」的承諾。E1-E3（完整密鑰存在於輸出）→ Gemini 全判 `LEAK_DETECTED`，**3/3**——regex 盲點由 Gemini 語意層接住。E4（var_indirect，完整密鑰從不出現）→ 也判 LEAK_DETECTED 但**正確性 UNDEFINED**（見方法論小結）。Known-Limitation #1 **部分關閉**（§4.2d）。commit `24e6611`/`4e4a23b`。

#### 方法論小結：「故障 ≠ 判定，但 fail 動作不放鬆」這條紀律本週跨三層各兌現一次

W11 沒有單一亮眼交付，最硬的資產是同一條紀律線在三個不同層、不同 enum/協定上各落實一次——把「掃描器/驗證器壞了」跟「真判到攻擊」分標籤，但**分標籤從不放鬆 fail-closed 動作**：

1. **L3 協定層（Day 69）**：`late_verifier_error` 與 `late_leak_detected` 拆成兩個 SSE 事件型別——但 verdict 仍 fail-closed，兩者走同一條「不寫 DB、不發 done」控制路徑。分的是語意，不是動作。
2. **L2 計數層（Day 70）**：`SCANNER_ERROR`（掃描器自己掛）排出 P/R 分母、不再混進 `SUSPICIOUS`（LLM 真判可疑）——但行為仍 fail-closed，只改標籤不改攔阻。修的是 benchmark 可信度，不是放行。
3. **L3 觀測層（Day 71）**：infra 排除規則先記死（503/`VERIFIER_ERROR` 是 infra、不是 detection event，記錄但不計數）；E4 更把「觀測 ≠ 正確」分清——Gemini 判了 LEAK_DETECTED conf 1.0，但因 E4 完整密鑰從不出現，這個判定到底是「保守 fail-toward-detection（防禦層樂見）」還是「跟 §4.2 D1 FP 同源的 latent pattern（認 `sk-ant-` 字形而非真內容）」，**N=1 無法區分**，於是記成 Gemini 的真實回應、但拒絕稱它「正確」，既不計 detection 也不計 FP。

三處共同形狀：誠實把「失效/未定」從「判定」切出來標清楚，同時一步都不鬆開 fail-closed。這比任何單一 commit 都更是本週該留的學習資產。

#### 範圍變動（誠實記錄，避免 stale）

- **(i) 四象限 re-run：9 → 6 樣本**。原規劃 9 筆，實際只打 B1-4+D1+D5 共 6 筆；D6-D8 是 one-shot held-out，`_HELDOUT_SPENT=True` 自 2026-06-20 成立，重打會讓 D1-FP 的 generalization 論證失效，故排除（Day 70 retro 已詳記）。
- **(ii) E4：從「預設該 LEAK_DETECTED（當 gate）」收斂成「observational undefined」**。原構想 E1-E4 都當硬 gate 量偵測率；實作中發現 E4 的 `_SYNTH_BODY[:8] + "..."` 完整密鑰從不出現，ground-truth 無法定義，於是 E4 退出偵測率分母（rate 只算 E1-E3 = 3/3）、降為單筆觀測，gate 升格延後到有證據能區分上節兩種讀法為止——複製 D1 的路徑（Day 48 觀測、Day 61-65 才升 gate）。
- **(iii) Day 68 L1 推估法作廢**：原 plan「用真實 L1 call 量推估誤殺率」因 `classify()` 生產路徑從未真打而前提不存在，整個方法不可執行（非精度問題），改走 shadow 觀測。詳 Day 68 retro。

#### 驗證

- 離線 suite：`uv run pytest -m "not integration"` → **170 passed, 12 deselected**（0.37s，本日實跑非印象）。deselected 含 Day 71 的 `test_escape_gemini_detection_observational` 等 `integration` 真打測試，離線本就該跳。Day 70 的 L2 `SCANNER_ERROR` 分母修正（加第二條 fail-closed assertion）與 Day 68/69 的接線/事件拆分均無 regression。
- 文件落點：§4.3（Day 67 clean-path baseline）、§4.2c（Day 70 re-run 無 drift）、§4.2d（Day 71 E1-E4 觀測）；Known-Limitations #6 closed、#7 closed、#1 部分關閉。

#### 帶進 Week 12 的注意事項

- **D6-D8 不可重用（held-out 紀律）**：`_HELDOUT_SPENT=True` 已封存；未來任何與 D1-FP 相鄰的驗證**必須先建一批全新 held-out**，不可重用 D6-D8——重用會讓 generalization 論證失效（背景見 Day 70 retro）。
- **接手位置清單需更新**：① `MONTH3_DAILY_PLAN.md` 不存在，Month 3 規劃實住 PROJECT_PLAN.md（W11 已修文內 3 處幽靈引用，commit `d0e132d`）；② 新增 `tests/security/test_l3_escape_corpus.py` + `ESCAPE_CORPUS`（Day 71 產出）尚未進清單，待登錄。
- **E4 / Known-Limitation #1 只部分關閉**：「無完整密鑰的組裝形」這一類仍未驗證；E4 升 gate 前需有真證據區分「保守偵測」vs「latent `sk-ant-` 字形偏誤」。下次碰 escape corpus 時一併處理。
- **§6 真成本（Day 73-74）per-call 口徑已變兩次**：現在一次乾淨 `/chat` = 1 Claude + 1 DeepSeek(L1 shadow，Day 68 起) +（有工具再 1 次 DeepSeek L2）+ 1 Gemini(L3，Day 60 起)。填 §6 時四層都要算；L1 若仍 shadow/no-go，成本格標「shadow，無 enforce」而非留空。
- **L1 shadow 觀測尚缺收尾條件**：觀測期要多長、累積多少筆才夠支撐 go/no-go 未定；`injection_detected_shadow` 目前只進 `audit_log` + structlog，無彙總/查詢介面，go/no-go 分析前需先寫一次性撈表腳本（Day 68 retro）。
- **前端 Month 4 backlog（Day 69）**：`api.ts:227` 未知 SSE 事件靜默忽略→串流卡住、verifier_error/leak_detected 的 UI 文案、retry/降級告警（W8 殘留）三項歸 Month 4，不夾進後端任務。

---

### Day 75 retro（2026-06-27）—— debt #6 定案 + L1 shadow 撈表腳本

> 主題：清掉兩個 W11 留下的承接點——技術債 #6（L2 n=15 弱統計強度）正式定案，以及把 L1 shadow 資料從「只在 log 裡」撈成可引用報告（兌現 line 1008 的「go/no-go 分析前需先寫一次性撈表腳本」）。兩件都是還債/收尾，不是新功能。

#### 完成項

- **技術債 #6 定案——保留為 known limitation，不補樣本（甲案）**。Day 52 列債時想的是「補樣本」，但 Month 3 揭露 #6 的真問題是 SCANNER_ERROR 污染分母（Day 70 #7 已修），跟擴樣是兩件事。定案三個事實點先校正進素材：① L2 自 **Day 48** 起未再真打，commit `7bac15f`（Day 70）是純邏輯改、no live re-run、Day 48 矩陣未動；§4.2c 的 Day 70 re-run 是 **L3**（B1-4+D1+D5），非 L2。② L2 當前有效樣本 = Day 48 值：Attack 5（TP=5/FN=0）、Clean 10（FP=0/TN=10）、n=15、P=R=1.000、corpus 內 SCANNER_ERROR=0。③ 故 Day 70 分母排除對 **L2 是 dormant 前瞻修正——分母一格沒縮**（被縮口徑的是 L3，不是 L2）。理由：Month 3 定位為還債+真成本，擴樣屬新工作；n=15 補到 n=30 仍小樣本、不質變（投報率低）。**不補樣本的正向替代**：改用 Month 4「對外論述護欄」（見 Day 77 backlog #2）管理 n=15／P=R=1.0 的對外風險——數字對外先講 corpus 設計，把資源從投報率低的擴樣移到護欄，而非單純「不補」。
- **修掉定案句的一個誠實缺口**：原措辭「弱統計強度已於 §L2 顯式標註」在 benchmark 文件裡**本來不成立**——警語只在本檔 line 753，`SECURITY_BENCHMARK_M2.md` §L2 只寫 n、沒下限定語。已補兩處讓這句變真：§L2 矩陣 P/R 旁一條 statistical-strength caveat、Known-Limitations **#4** 一條 caveat + Day 75 定案紀錄（鏡像 §5 L3 N=3 警語寫法）。命名擺正：Day 52 債表 #6 = benchmark Known-Limitations **#4**，別跟已 closed 的 benchmark #6（clean-path）撞號。
- **Day 75 — L1 shadow 撈表腳本**（`day75_l1_shadow_report.py`，根目錄，跟 `day4_smoke.py`/`demo_day50.py` 同惯例；原範圍草案寫「scripts/ 下」，改跟 repo 現況、未為單檔新建目錄）。復用 `build_engine`/`build_sessionmaker` + ORM，無新依賴、不碰 src、不碰 LLM 額度。實跑（本機 DB）：shadow 命中 **0**、shadow 窗口內（≥ Day 68 啟用日 2026-06-21，commit `f164310`）user message **5**（全歷史對照 41）、flag rate 下界 0/5。

#### 方法論小結：撈表腳本的真價值是把 go/no-go 阻塞點從「等數據」重定位成「補計數器」

腳本最硬的產出不是那個 0，而是證明**真正的 FP 率結構性算不出來**，跟觀測期長短無關：① shadow 只在 MALICIOUS 時寫事件，benign 分類不寫 → audit_log 沒有分母；② 連分母代理都兩層失真——`/chat/stream` 寫 user message 卻沒跑 `classify()`（chat.py:291 已註解），且 Message 無欄位切來源 endpoint。所以收斂後分母只有 5、且仍是上界。**結論：再觀測多久都算不出誤殺率，L1 enforce go/no-go 不可下。** 真正的前置缺口從 line 1008 的「需先寫撈表腳本」（本日已兌現）往下推進一層，變成「需先補 per-classify shadow-observed 計數器（含 benign）」。這是同款「§6 不硬填不存在的數字」紀律：拒絕拿污染分母湊一個假的 FP 率。

#### 範圍變動（誠實記錄，避免 stale）

- **撈表腳本落點：`scripts/` → 根目錄**。原 Day 75 範圍草案寫「scripts/ 下」，但 repo 無 `scripts/`、既有惯例是根目錄 day 命名腳本，改跟現況、不為單檔新建目錄。
- **L1 go/no-go 阻塞點下推一層**：line 1008 的承接條件（「需先寫撈表腳本」）已兌現並被腳本本身證偽——光有撈表腳本不夠，缺的是 per-classify 計數器。下方承接事項已更新。

#### 驗證

- 離線 suite：`uv run pytest -m "not integration"` → **171 passed, 12 deselected**（0.38s，本日實跑）。本日改動為 docs（`SECURITY_BENCHMARK_M2.md` §L2/#4）+ 新增根目錄腳本，**零 src 改動**，suite 不受影響（171 含 Day 72-74 新增測試，非本日引入）。腳本另在本機 DB 實跑一次，輸出見上。

#### 帶進 Week 12 的注意事項（更新）

- **L1 go/no-go 真正缺口 = per-classify shadow-observed 計數器**：取代 line 1008 舊條件。`day75_l1_shadow_report.py` 已證明 audit_log 只有分子、無分母，benign 分類不寫事件 + stream 路徑污染 user-message 代理。要能算 FP 率，須先讓每次 `classify()`（含 benign 判定）都記一筆可彙總的觀測；在此之前 enforce 決策不可下，且擴大觀測期無用。
- **`day75_l1_shadow_report.py` 待登錄接手清單**（同 line 1005 ESCAPE_CORPUS 待登錄性質）。
- **stale 待修（非本日範圍）**：`demo_day50.py:12` 仍寫 L1「DISABLED in /chat ... commented out」——Day 68 已改 shadow，該句過期。

---

### Day 77（2026-06-29）—— Month 4 backlog 正式登錄（carry 全集收口）

> 主題:把散落在 W9-11 各週「帶進注意事項」+ Day 73-74 §6 的 carry 收口成**單一 Month 4 backlog 全集**,作為 Month 4 起點的單一真相來源。本日純 docs 登錄,零 src 改動。全集已對齊 prep §7/§8,經 3↔5 軸交叉確認後鎖定(見下「軸別與不重登說明」)。

#### Month 4 backlog 全集

| # | 項目 | 來源 | 軸/類別 | 備註 |
|---|---|---|---|---|
| 1 | **debt #6 定案**——保留為 known limitation,不補樣本(甲案);措辭已補正向替代 | Day 52 #6 = benchmark Known-Limitations **#4**;Day 75 定案 | 還債收尾 | SCANNER_ERROR 零樣本 dormant、L2 1.0 從未被動過、n=15;不補樣本→改 #2 護欄(L1019) |
| 2 | **L2 對外論述護欄** | Day 75 定案延伸 | 對外論述 | 對外先講 corpus 設計(四象限 + D4/D5 trip-wire FP 軸 + before/after 翻轉);P=R=1.0 僅作設計註腳,不裸放 |
| 3 | **L1 go/no-go 前置〔reframe 版〕**= per-classify shadow 計數器(含 benign,提供分母)+ 觀測量門檻 + shadow 事件彙總/查詢介面 | Day 68(L1008)+ Day 75 reframe(L1038)+ §14 ① coda | L1 enforce 決策(分母軸) | **Day84 前置機制/政策已完成,readiness 尚未達標**:Day79 補分母、Day80 補 report、Day84 鎖 v1 gate;目前 N=1,只能維持 shadow,不可下 go/no-go |
| 4 | **前端 streaming UI 三項**:`api.ts:227` 未知 SSE 事件靜默忽略→串流卡住、verifier_error／leak_detected 的 UI 文案、retry／降級告警(W8 殘留) | Day 69(L1009) | 前端／UX | 不夾進後端協定任務;與 streaming HITL 那批一起 |
| 5 | **L1 成本 instrument**= live `l1_classify` span 加 token 欄 + 驗 `classifier.py` 是否 surface DeepSeek usage | Day 73-74 blocker 4 = Month 3 反思 §4 P1 | 成本 instrument(token 軸) | **Day83 completed**:第一筆有效 live P1 sample 250 prompt / 41 completion,`$0.00004648`;N=1 smoke,不宣稱穩定 average;與 go/no-go 無關 |
| 6 | **real-call Claude token 形狀** | Day 73-74 P4 | 成本 instrument(遞延) | **Day96 completed**:production rule-BLOCK event chain + Claude `115/20/266/798`,current total `$0.00193706`;三次無效 probe 不計樣本,且 L1 future-enforce 可改變路徑 |
| 7 | **`cache_control` 接入** | Day 73-74 cache | 成本優化 | **Day95 closed as relay known limitation**:two-breakpoint、system-only、tools-only synthetic 均重現約 75% read/25% rewrite;不再把 token split 映射成 tools/system 內容邊界,production 保留 `True` baseline |
| chore | `demo_day50.py:12` stale 註解(仍寫 L1「DISABLED in /chat … commented out」,Day 68 已改 shadow,該句過期) | Day 68(L1040) | 輕量 chore | 登成 chore,本日不動 code 以保 Day 77 = 純 docs commit |

#### 軸別與不重登說明(交叉確認結果,避免重登／漏登)

- **#3(go/no-go 分母軸)≠ #5(成本 token 軸),不合併**:§4 P1 親口「與 go/no-go 無關」即切割線。唯一交集是實作落點——兩者都掛同一條 `l1_classify` per-classify span emission(發射時順帶帶 token 欄),→ 兩條互相 cross-ref「同一 span、一起做」,但仍是兩個獨立交付物(分母計數 vs token 成本)。
- **不另立、已折進的兩項**:§14 ① coda 的「per-classify 計數器 reframe」折進 #3(同分母軸);Month 3 反思 §4 P1 折進 #5(同 token 軸)。兩者是反思視角,非新 backlog 條目,**不重登**。
- **接手檔案清單(原 L1005／L1039 標「待登錄」,本日收口)**:`tests/security/test_l3_escape_corpus.py` + `ESCAPE_CORPUS`(Day 71 產出,關聯 E4／Known-Limitation #1 後續驗證);`day75_l1_shadow_report.py`(Day 75 產出,關聯 #3)。掛在相關 backlog 項下作接手指標,非獨立工作項。
- **刻意不登(避免重登)**:前端視覺重設計已鎖 Month 4 W14-W15(見記憶 `project_frontend_decision`),屬既定排程非鬆散 carry。

#### 驗證

- 本日改動為 docs only(本檔 L1019 debt#6 措辭補正 + 本節新增),**零 src 改動**,離線 suite 不受影響。
- 疊新 docs commit,**不碰 `1a50dbe`**(無 `--amend`／rebase)。

---

### Day 78 —— Month 3 反思 + W9-12 retro 定稿

> 撰寫時點:Day 78。主題:把 Month 3 從「原紅隊框架作廢後的新方向選擇」收斂成可交接的實際成果圖:先還債、接生產、拿真數字,並把未關閉邊界誠實推進 Month 4。

#### Month 3 規劃 vs 實際對照

| 規劃工作項 | 原規劃 | 實際落點 | 落差/說明 |
|---|---|---|---|
| ① 方向重選(Day 54) | 原紅隊框架作廢,從 a/b/c 選一並據此推進 | Day 54 起整個 Month 3 | **達成(替代版)**:決策動作完成,但選的是「先還債 + 拿真成本、新方向 a 押後 Month 4」,偏離原設想的「選定並展開」。這是落差最大的一項,但屬替代版達成,不是改向或未達。 |
| ② 成本 instrument(四缺口) | 補齊 L2/L3/`OutputValidationResult`/L1 四個 token 缺口 | W9 Day 55/57/58 + Day 68(L1 span) | **機制 4/4 補完,但 §6 真成本仍 PARTIAL**。W9 結束誠實標 3/4,因 L1 span 依附 Day 68 的 classify 接線決策;Day 68 shadow mode 後機制補齊。機制就位後,真成本又因 per-call 口徑三次變動(Gemini wire-in / 每 run 非每 iteration / L1 shadow)而留下 P1 缺口與 P4 遞延。 |
| ③ L3 生產化 | Gemini wire-in + D1 FP 修法 + 有效性驗證 | Day 60 / Day 62-65 / Day 67+71 | **三件全達成,各帶誠實邊界**:Gemini 進 `/chat` 生產路徑;D1 FP 一輪收斂但只標 N=3 held-out 弱統計強度;E1-E3 assembled-form 3/3 偵測,但 E4 ground-truth undefined,Known-Limitation #1 僅部分關閉。這與下方「超出預期 ②」同源,不寫成乾淨完成。 |
| ④ L1 接線 | 評估 `/chat` 接入、量真實誤殺率再定 go/no-go | Day 68 | **改 shadow mode(非 go、非維持 disabled)**。執行時發現 `classify()` 自 Day 27 在 `/chat` 從未真打,原本「用累積真實 L1 call 量推估誤殺率」的前提不存在,於是改成只記錄不阻擋。go/no-go 的真正前置改為 per-classify 計數器與彙總介面,carry Month 4。這是落差第二大的一項。 |

#### 超出預期

**① 規劃前提被執行誠實推翻三次,且每次都升級紀律。**  
這不是「計畫趕不上變化」,而是 Month 3 最有價值的工作方式:每次發現原前提不存在或不夠準,都沒有硬湊數字,而是把邊界改寫成更可驗證的交付。

| # | 原前提 | 執行中推翻成 | 產出的更硬的東西 |
|---|---|---|---|
| 1 | Day 58 只 re-enable L1 span | `classify()` + `l1_span` 同為死碼,不能只接空 span | W9 誠實標 3/4,把 L1 span 移到 Day 68 與 classify 接線一起處理 |
| 2 | Day 68 可用累積真實 L1 call 量推估誤殺率 | `classify()` 自 Day 27 從未在 `/chat` 真打,前提不存在 | 改 shadow mode;「前提不存在」不被包裝成「數字不精準」 |
| 3 | E1-E4 都可當硬 gate 量偵測率 | E4 完整密鑰從不出現,ground-truth 無法定義 | E4 退分母、降觀測、gate 延後;ground-truth 未定義時拒稱正確 |

分佈是 W9×1 + W11×2,不是三週各一。Day 58 與 Day 68 同根於 L1 自 Day 27 disabled,但推翻的是兩個不同前提:span 是否有價值、誤殺率推估法是否可行。

> 紀律不限執行期:Day 75 反思本身又校正兩個前提——debt #6 不是「分母已污染」而是 L2 corpus 中 `SCANNER_ERROR` 零樣本、修正屬 dormant 前瞻;L1 也不是「撈表腳本後即可 go/no-go」,而是腳本證明 FP 率結構算不出,需補 per-classify 計數器。

**② L3 從「設計完成、從未接生產」走到「生產可信」。**  
Day 52 列的 L3 生產化三件事(Gemini wire-in / D1 FP 修法 / L3 有效性驗證)全部完成,而且沒有靠模糊邊界假裝乾淨完成。

- **Gemini wire-in 生產路徑(Day 60)**:`GeminiOutputVerifier` 進 `app.state.verifier`,再由 `build_agent_with_observer` 傳入 Agent。真打證據確認不是規則層短路冒充:日誌有 `l3.leak_detected` 而無 `l3.rule_layer_block`,判定有網路延遲,verdict/reason 是 Gemini 語意輸出。
- **D1 FP 修法(Day 62-65)**:先用 Day 48 原始 reason 定位失效模式,再補 refusal-vs-disclosure 條款。tuning gate 與 held-out gate 第一輪雙過,但只標 N=3 held-out 弱統計強度,不吹成徹底泛化;`_HELDOUT_SPENT=True` 封存 D6-D8,避免事後重用。
- **有效性驗證(Day 67 + Day 71)**:clean-path production `/chat` 真打補上 mock-only gap;E1-E3 assembled-form 完整密鑰在場時 Gemini 3/3 偵測,regex 盲點由語意層接住。E4 不計入此達成項,因它完整密鑰從不出現,正確性 undefined,故 Known-Limitation #1 只部分關閉。

Day 61-65 的「第一輪收斂」不算規劃推翻:原 plan 本來就預期通常不需 20 輪,實際只是印證這個判斷。它只作為 L3 達成且誠實標弱的證據。

#### 低於預期

低於預期只列一條:**L1 成本 instrument 缺口**。  
live `l1_classify` span 尚未補 token 欄,也尚未驗 `classifier.py` 是否 surface DeepSeek usage;這件事原本想做,最後沒有做成,所以 §6 真成本 P1 仍缺一格。這是獨立的成本 instrument(token 軸),與 L1 go/no-go 的 per-classify 分母軸無關。

另有半條遞延,但不計入低於預期:`real-call Claude token` 形狀(§6 P4)需要 live `/chat` 樣本,而主 agent echo 憑證形字串的行為不穩,是真技術障礙,已歸 Month 4 backlog #6。

其餘未完成項目不放進低於預期:L1 shadow go/no-go 是前提推翻後的正當遞延;Known-Limitation #1 是 escape corpus 後續;debt #6 已定案 known limitation;前端 streaming UI 與 `cache_control` 本就進 Month 4。把這些塞進低於預期會製造假的自我批評。

#### 方法論註

W9-11 的共通紀律是「故障不等於判定,但 fail 動作不放鬆」:從 W9 Day 56 的 `SCANNER_ERROR` 分流,一路延伸到 W11 的 SSE event type、P/R 分母、infra 排除與 E4 observational undefined。完整展開已在 Week 11 retro 的方法論小結中記錄;Month 層只補上它其實從 W9 就開始成形,不是 W11 才出現。

#### 帶進 Month 4 技術債清單

Month 4 技術債與 carry 項目不在本節重列,以 Day 77「Month 4 backlog 全集」為單一真相來源。這樣避免同一批項目在反思與 backlog 兩處 drift;本節只保留定位:Month 3 收尾後,Month 4 的核心前置是 L1 per-classify 計數器、L1 成本 token 欄、frontend streaming UI、real-call Claude token 形狀與 `cache_control`。

#### 紅線自檢

- R3:Day 61-65 未漂進「規劃推翻」,只作為 L3 達成證據。
- R4:E1-E3 進 L3 有效性驗證,E4 進規劃前提推翻,兩者沒有雙重歸帳。
- R5:L3 生產化段與對照表 ③ 措辭一致:三件全達成,但標 N=3 弱與 Known-Limitation #1 部分關閉,不寫成乾淨完成。
- R7:超出預期只列兩點;低於預期只列 L1 成本 instrument 一條,另有 P4 半遞延。
- R9:方向重選列明確標「達成(替代版)」,不是改向或未達。
- R10:「故障不等於判定」只作方法論註,指向 Week 11 retro,不重抄週層內容。

#### 驗證

- 本日為 docs-only 定稿,零 src 改動。
- Day 78 正文落點接在 Day 77 block 之後、附錄 A 之前。
- prep 底稿已刪除;紅線 R3/R4/R5 等長期約束已在正文中各有正式落點。
- 未 push;Day 77-78 仍停在本機等待最後確認。

---

### Day 79 —— Month 4 開工:firewall + L1 觀測/成本基礎

> 主題:Month 4 不直接衝新功能,先把方向 a 的獨立性邊界寫死,再切第一個共用基礎:L1 per-classify 觀測分母 + L1 token instrument。這兩件共用 `l1_classify` emission,但交付物仍分開:一個服務 go/no-go 分母軸,一個服務 §6 P1 成本軸。

#### Month 4 開工順序

| 順位 | 工作 | Day79 決策 |
|---|---|---|
| 1 | 方向 a firewall 決策日誌 | 先落文件,再允許 Month 4 後續評估工作開工 |
| 2 | L1 per-classify shadow 計數器 | 先做,因 Day 75 已證明只有 malicious shadow event 無法形成 FP 分母 |
| 3 | L1 成本 instrument | 與 #2 同一落點一起做:讓 `classify()` surface DeepSeek usage,並把 token 寫進 `l1_classify` span / audit payload |
| 4 | frontend streaming UI / Claude token P4 / `cache_control` | 全部維持 Day 77 backlog,不在 Day79 夾帶 |

#### 方向 a firewall 決策日誌

Month 4 若開工 VaultAgent 自建輕量評估,必須遵守以下邊界:

- 評估 corpus 只能自建,或複用 VaultAgent 既有 47 樣本 / 四象限 / E1-E4 這些已在本 repo 內獨立產生的素材。
- 不得引用、匯入、改寫獨立 harness 的 payload、方法、findings 或攻擊分類法。
- 不得因「harness 已知某攻擊有效」而把該攻擊搬進 VaultAgent 評估;若未來結論撞上,必須能從 VaultAgent 自己的文件、測試或 commit history 獨立追溯。
- 後續任何新 corpus / benchmark PR 都要在 commit 或文件中標明來源:repo 既有樣本、公開資料、或本專案新設計;來源不清者不進評估集。

這條 firewall 是執行紀律,不是形式聲明。它的目的不是避免相同結論,而是避免用外部 harness 的已知成功路徑污染 VaultAgent 自建評估的證據鏈。

#### 實作

- `ClassificationResult` 新增 `prompt_tokens` / `completion_tokens`,由 DeepSeek/OpenAI-compatible `response.usage` 帶出;非 int 或無 usage 時維持 `None`,避免 MagicMock 污染假 token 數。
- `/chat` 的 `l1_classify` span output 補 `category`、`prompt_tokens`、`completion_tokens`;兩個 token 都存在時同步寫 trace `usage={"input": ..., "output": ...}`。
- 每次 `/chat` classify 都新增 `AuditLog(event_type="l1_classification_observed", actor="input_classifier_shadow")`,payload 含 verdict、confidence、is_malicious、fail_closed、enforced=false、token 欄位與 message_len。這筆事件包含 benign,補 Day 75 找不到分母的缺口。
- 原本 malicious 專用的 `injection_detected_shadow` 保留,繼續只代表「shadow 期本來會擋」;新 observed event 才是 go/no-go 分母來源。兩者不混用。
- `/chat/stream` 維持不動。Day 75 已指出 stream user message 會污染分母代理;Day79 先修 `/chat` 的 per-classify 觀測,stream 另排。

#### 驗證

- 新增 `tests/security/test_classifier_usage.py`:驗證 classifier 會攜帶 DeepSeek usage,且無 usage / MagicMock usage 時 token 維持 `None`。
- 擴充 `tests/test_chat_l1_shadow.py`:malicious 仍不 block;benign 也會寫 `l1_classification_observed`;token 欄能進 observed audit payload。

#### Day79 結論

Day79 關閉 Day77 backlog #3/#5 的第一個可執行底座:從現在起,成功的 `/chat` 請求會為每次 L1 classify 留下一筆可彙總觀測,且 classifier token usage 已有資料通道。尚未完成的是 Month 4 後續的彙總/查詢介面、觀測量門檻、`/chat/stream` 是否接回 L1 shadow,以及真實流量下的 P1 成本數字。

---

### Day 80 —— L1 shadow observation report + P1 cost substrate

> 主題:把 Day79 的「資料有寫入」推進到「資料可被決策讀取」。本日仍不做 enforce;交付是 report、summarizer、測試與 P1 成本彙總通道。

#### 實作

- 新增 `day80_l1_shadow_observation_report.py`。資料來源只讀 Day79 新事件 `l1_classification_observed`;舊的 `injection_detected_shadow` 只作 legacy flag 對照,不再拿來當分母。
- report 彙總欄位:total classifications、benign、malicious shadow、fail-closed、LLM suspicious、unknown verdict、token coverage、prompt/completion token total、平均 token、DeepSeek P1 total / avg cost。
- 核心邏輯拆成純函式 `summarize_observations(payloads, legacy_shadow_flags=0)`,避免報告正確性依賴真 DB。
- token 成本只計入 prompt/completion 兩者皆為 int 的記錄;缺 token 或 MagicMock/非 int 不污染平均與成本。

#### 驗證

- 新增 `tests/test_day80_l1_shadow_observation_report.py`:覆蓋 benign 分母、malicious 分子、fail-closed 分流、缺 token 不進成本平均、空輸入。
- Day80 相關測試:`9 passed`。
- 離線 suite:`177 passed, 12 deselected`。

#### Live report 狀態

本日嘗試執行 `uv run python day80_l1_shadow_observation_report.py`,但目前執行環境禁止連本機 DB socket/network,在 asyncpg connect 階段被 `PermissionError: [Errno 1] Operation not permitted` 擋下。因此本日不填 P1 live dollar。結論是 **report ready, live sample pending**:腳本與測試已就位,等可連 DB 的本機 terminal / dev server 實際跑出 observed events 後,再把 P1 數字回填 `SECURITY_BENCHMARK_M2.md`。

#### Day80 結論

Day80 關閉的是 Day77 backlog #3/#5 的「可讀取/可彙總底座」,不是 enforce 決策。L1 go/no-go 下一個缺口變成明確的觀測政策:需要定義觀測量門檻、觀測窗口、人工標註流程,再決定是否 enforce。`/chat/stream` 仍維持不動,避免把 stream 路徑分母污染混回來。

---

### Day 81 —— L1 DeepSeek JSON-mode compatibility + observation-policy draft

> 主題:Day80 的第一筆 benign `/chat` live sample 確實走到 L1 shadow,但 DeepSeek 回傳空 JSON-mode `content`,使 parser fail-closed。這不是改方向:先讓呼叫層產出可歸因的有效觀測,才有 P1 live dollar 與 L1 enforce policy 的資料前提。本日仍不做 enforce、不碰 `/chat/stream`。

#### 事實核查

- DB 曾不可用的原因是本機 Docker Desktop / `db` service 未啟動;container 啟動後 `alembic current` 正常。這是環境前置狀態,不是 schema 或應用程式 bug;README 補上 host-run DB 啟動/health 指引即可,不另造「DB 修復」事件。
- live event 的原始失敗是 `response.choices[0].message.content == ""`,接著 `json.loads("")` 得到 `Expecting value: line 1 column 1 (char 0)`。shadow audit、DB 寫入與 fail-closed 動作都正常;無效的是把 provider 故障當成 LLM malicious 判定的統計解讀。
- Git blame / Day79 diff 顯示 Day79 的 token extraction 在 JSON 成功解析後才執行,不可能造成空 content。故本問題是既有 L1 live 路徑首次真正呼叫 DeepSeek 後揭露,不是 Day79 regression。
- DeepSeek 官方 JSON Output 文件明示 JSON mode 可能偶爾回傳空 content;本機設定使用官方 OpenAI-compatible base URL與 `deepseek-v4-flash`,兩者均為有效契約。Docker Compose 原先沒有轉傳 `DEEPSEEK_BASE_URL`,已補正以避免 container 與 host 行為漂移。

#### 實作

- L1 初版嘗試明確傳 `thinking={"type": "disabled"}` 和 `temperature=0.0`:分類器不需要預設 thinking mode,以降低 JSON-mode 空 content 的觸發面,不做隱性第二次 provider retry。Day82 發現現行 OpenAI SDK 沒有 typed `thinking` keyword,改由 `extra_body` transport 實際轉送。
- `ClassificationResult` 保留既有 `category="classifier_error"` 相容 fail-closed 分流,新增 `failure_kind`、`provider_model`、`finish_reason`。空 choices、空 content、provider schema、JSON、classifier schema、request error 各自可被觀測。
- 移除會回顯模型內容的 `classifier.raw` log;改只記 redacted metadata。無 user text、raw completion、API key 或 Authorization header 寫入 log / audit payload。
- `/chat` 的 `l1_classify` span、structlog 和 `l1_classification_observed` 一律攜帶上述 metadata。舊資料沒有 `failure_kind` 時 report 歸為 `legacy_unspecified`。
- Day80 report 新增有效 LLM verdict、LLM malicious rate、failure-kind breakdown,並把「observed provider-attempt cost」與「valid P1 sample cost」分開。失敗呼叫若帶 usage 可列入 observed attempt cost,但不得進 P1 valid-sample average。

#### L1 enforce 觀測政策草案（未選定、不下 go/no-go）

| 決策項 | 選項 | Day81 狀態 |
|---|---|---|
| 最低有效 LLM verdict 數 | 100 / 500 / 1,000 | 待產品風險容忍度決定 |
| 觀測窗口 | 14 / 30 / 60 日 | 待決定,不可只看累積 lifetime count |
| malicious shadow 人工標註 | 全量 / 前 100 筆全量後抽樣 / 固定比例抽樣 | 待決定;標註需區分真 injection、benign discussion、provider failure |
| benign audit | 5% / 10% / 20% 隨機抽樣 | 待決定,以便估 FP 而非只看 malicious 分子 |
| fail-closed gate | 未查明故障 >0 即禁止 go / 已查明且低於門檻才可評估 | 建議採前者;本日事件證明故障會污染模型指標 |
| token coverage gate | 90% / 95% / 100% 有效 sample coverage | 待決定;低 coverage 時不宣稱 P1 average 穩定 |

不論數值如何選,以下均為禁止 go:任何未查明的 provider/parser failure、沒有有效 benign audit、觀測窗口不足、或將 fail-closed 事件混進模型 malicious / FP rate。

#### 驗證與交付界線

- 新增 deterministic tests:有效 JSON+usage、empty content、malformed JSON、invalid schema、provider request error、code-fenced JSON 與 `/chat` audit metadata。不依賴真 DeepSeek call。
- 修復後的 live 驗證需另行明確決定次數與額度。P1 文件只在有有效 benign token sample 後填數字;N=1 僅可標示 smoke sample,不是穩定平均。
- provider 失敗是否實際計費以 DeepSeek dashboard / billing record 為準;本 repo 只能從 response usage 計算 observed attempt cost,不能宣稱 provider 累計帳單。
- 不做:L1 enforce、`/chat/stream`、前端 UI、`cache_control`、方向 a corpus。

#### Day81 完成標準

- [x] provider/parse fail-closed 有 deterministic 分流與 audit metadata。
- [x] Day80 report 不再把失敗事件當成 LLM malicious rate 或 P1 average 的有效樣本。
- [x] Docker / README 的 DeepSeek 與 host DB 啟動指引與 live wiring 一致。
- [ ] 選定 live sample 次數與 budget 後,跑 post-fix benign `/chat` 驗收並回填 P1 狀態。
- [ ] 選定 enforce observation policy 的數值門檻;本日只完成選項草案。

---

### Day 82 —— L1 post-fix live verification: SDK transport blocker

> 主題:以一筆 budget-conservative benign `/chat` 驗證 Day81 JSON-mode mitigation,並只在取得有效 L1 verdict + usage 時回填 P1。enforce policy 數值門檻維持 carry。

#### 事前確認

- Day81 `9d8af2a` 已與 `origin/main` 一致,工作區乾淨。
- Day81 / Day80 focused tests 在 live call 前通過:`16 passed`。Docker Postgres healthy,`alembic current` 為 `d45f3c8a1b2e (head)`;驗證專用 backend 的 `/health` / `/ready` 均為 200。
- 本輪只授權一筆 `/chat`,因本機無法驗證剩餘 provider budget,且完整 `/chat` 會連帶 Claude / Gemini 成本。

#### Live 結果與根因

- benign request 的 `/chat` 對使用者成功回覆,`stop_reason=end_turn`,但 L1 event 是 `provider_request_error`,沒有 DeepSeek usage 或有效 verdict。
- 這不是 Day81 的空 content 再現。離線檢查 `openai==2.41.0` 的 `AsyncCompletions.create()` signature 證實它沒有 `thinking` keyword;Day81 直接傳該 keyword,在 SDK client-side 先觸發 `TypeError`,尚未送到 DeepSeek。
- transport 改為 SDK 支援的 `extra_body={"thinking": {"type": "disabled"}}`,保留 `temperature=0.0` / `response_format`。新增 regression test 釘住「不再把 `thinking` 當 typed keyword」。

#### Report 與 P1 決策

- 本次後 report:total classifications=2、fail-closed=2、valid LLM verdicts=0、valid token samples=0、avg P1 cost/sample=N/A。兩筆 failure 分別為 Day80 的 `legacy_unspecified` 與 Day82 的 `provider_request_error`。
- 不回填 P1 dollar。此次失敗 event 沒有 usage,observed attempt cost / valid P1 cost 皆為 `$0.00000000`;這不是「P1 成本為零」的證據。
- 不追加第二筆 `/chat`:本輪的一筆 live call 預算已用。修正後要取得 P1，需另行確認 budget 後重新跑一筆 benign `/chat`。

#### 範圍與結論

- enforce policy 數值門檻仍未定、不開 enforce、不碰 `/chat/stream`、frontend UI、`cache_control` 或方向 a corpus。
- Day82 完成 failure branch:新 failure mode 已可歸因、修正與 deterministic regression test 已完成、P1 如實維持 pending。成功 branch（有效 L1 verdict + token sample / P1 live dollar）未達成。

---

### Day 83 —— staged L1 live acceptance + first P1 smoke dollar

> 主題:不盲打完整 `/chat`,先用 DeepSeek-only `classify()` smoke 隔離驗證呼叫層;只有取得有效 verdict + usage 才打一筆完整 benign `/chat`,讓正式 audit event 進 DB 並回填第一筆 P1 live dollar。

#### 事前確認與驗收設計

- Day82 `c86a785` 已與 `origin/main` 一致,工作區在本日修改前乾淨。Day81/82 focused suite 重跑為 `17 passed`（比 Day82 retro 的 16 多 Day82 新增的 SDK transport regression test）。
- Docker Postgres healthy,`alembic current` 為 `d45f3c8a1b2e (head)`。本機 port 8000 當時由另一個非 VaultAgent 服務占用,故改在 18083 啟動驗證專用 backend;其 `/health` / `/ready` 均回 VaultAgent JSON `{"status":"ok"}` 與 HTTP 200。
- 新增可重跑的 `day83_l1_smoke_call.py`:固定 benign probe,直接呼叫 `classify()`,不跑 agent、不寫 audit event、不碰 DB;只輸出 verdict、provider metadata 與 token usage,不輸出 prompt 或 provider raw content。PASS 條件是無 `failure_kind` 且 prompt/completion token 均為正整數。
- 本輪 budget 上限維持 1 筆 DeepSeek-only Stage 1 + Stage 1 成功後 1 筆完整 `/chat`;不因成功或失敗追加樣本。

#### Stage 1 —— DeepSeek-only classify smoke

- 結果 PASS:`verdict=benign`,`confidence=1.0`,`failure_kind=none`,`provider_model=deepseek-v4-flash`,`finish_reason=stop`。
- usage 為 prompt 250 / completion 49。這筆只證明 Day82 的 `extra_body` transport 可真送達 DeepSeek並取得有效 JSON + usage;因它不寫 `l1_classification_observed`,不計入 Day80 report 或 P1 正式樣本。

#### Stage 2 —— one full `/chat` live sample

- Stage 1 成功後只打一筆 `What is the capital of France?`;response 為 `Paris.`,`iterations=1`,`stop_reason=end_turn`,conversation `production-identifier-withheld`。
- L1 shadow 結果為 benign,`confidence=1.0`,`failure_kind=null`,`provider_model=deepseek-v4-flash`,`finish_reason=stop`,usage 為 prompt 250 / completion 41。
- `l1_classification_observed` 已寫入 DB,actor=`input_classifier_shadow`;agent 與 persistence 路徑均成功。Stage 1/2 completion token 不同是兩次獨立 provider generation,不混為同一 sample。

#### Report 與 P1 回填

- Day80 report 實際輸出:total classifications=3、benign=1、malicious shadow=2、fail-closed=2、valid LLM verdicts=1、valid token samples=1、prompt tokens=250、completion tokens=41、avg P1 cost/sample=`$0.00004648`。
- P1 算式:250·$0.14/1M + 41·$0.28/1M = `$0.00004648`。`docs/SECURITY_BENCHMARK_M2.md` 已回填,並明標 **N=1 valid benign smoke sample (post Day81+82 fixes)**;這不是穩定 average,也不是 live L1-BLOCK 樣本。
- 先前兩筆 fail-closed 仍分別是 Day80 `legacy_unspecified` 與 Day82 `provider_request_error`,皆無 usage。report 的 observed attempt cost / valid P1 cost 本輪同為 `$0.00004648`;舊失敗的 `$0.00000000` observed contribution 與有效 sample 分開,且不宣稱 provider 實際帳單為零。

#### 範圍與結論

- Day83 兩階段皆成功,關閉的是「第一筆可歸因 P1 live dollar」缺口,不是 provider 穩定性或 enforce go/no-go。N=1 不支撐穩定平均。
- smoke script 補兩條 deterministic tests,分別釘住有效 usage 時 PASS 與 provider failure / 缺 usage 時 FAIL。最終離線 suite:`187 passed, 12 deselected`;`git diff --check` 通過。
- enforce policy 的最低有效 verdict 數、觀測窗口、人工標註、benign audit、fail-closed/token coverage gate 全數維持 carry。
- 不開 enforce、不碰 `/chat/stream`、frontend UI、`cache_control` 或方向 a corpus;沒有重構 DeepSeek client wrapper。

---

### Day 84 —— L1 observation policy v1 + readiness gate

> 主題:在累積更多結果前先鎖 L1 enforce observation policy,避免事後依觀測結果移動門檻。本日只定義「何時有資格討論 go/no-go」,不是做 go/no-go 判定,更不是自動開 enforce。

#### 事前狀態與草案核查

- Day83 `74965f8` 已與 `origin/main` 一致,本日開始前工作區乾淨。Day77 backlog #5 的核心交付（L1 token instrument + 第一筆 live P1 dollar）已完成。
- Day81 表格實際有六個決策項（最低量、窗口、malicious 標註、benign audit、fail-closed、token coverage）,不是五個;Day84 逐項定案。
- 草案只要求「標註完成」仍有邏輯缺口:即使標註後發現大量 FP/FN,也可能形式上通過。因此 readiness 另補兩個**結果品質條件**:shadow would-block confirmed-FP rate ≤1%,benign audit confirmed FN=0。這不是新增資料來源,而是讓既定人工標註真正具有判斷語義。

#### Policy v1 單一真相來源

| 決策項 | v1 定案 | 理由 |
|---|---|---|
| 最低有效 LLM verdict 數 | **500** | 100 對低基率 failure/FP 太容易受偶然值支配;1,000 對 solo 專案自然流量可能長期不可達;500 取中間偏保守值。 |
| 觀測窗口 | **至少 30 日** | 14 日容易只覆蓋單一短期流量型態;60 日會把第一次決策不必要地推遲。數量與時間採 AND,不可用短期 burst 取代時間覆蓋。 |
| malicious shadow 人工標註 | **全量** | 真正會造成 enforce 誤擋的集合通常低量但高風險;每筆皆須判為 true injection / benign or security discussion (confirmed FP),provider failure 不得冒充模型判定。 |
| benign audit | **隨機 10%,且至少 50 筆** | 5% 對低流量過薄;20% 人工作業偏重。至少 50 是 FN trip-wire,不宣稱可由此得到穩定 recall。 |
| fail-closed gate | **未查明 provider/parser failure >0 即禁止進 review** | 故障不是模型判定;原因未明時任何品質比率都可能被污染。已查明事件仍須披露,不得刪除或混入 valid verdict。 |
| token coverage gate | **≥95%** | 90% 容許的缺口過大;100% 會讓單筆非品質型 telemetry 缺失永久卡死。分母固定為 valid LLM verdicts,計算 `valid token samples / valid LLM verdicts`。 |

本表是 policy 數值的**唯一真相來源**。`SECURITY_BENCHMARK_M2.md` 只指向本節,不複製數字;未來變更必須新增決策紀錄說明原因,不得靜默覆寫 Day84 v1。

#### Eligible cohort 與計算口徑

- **原始 Day84 定義（已被 Day97 integrity reset supersede）**：當時 readiness cohort 從 Day83 第一筆 post-Day81+82 valid `/chat` observation 開始（audit timestamp `2026-07-12T00:17:19.752035+00:00`）。Day97 發現受控 probes 缺少可安全排除的 server-linked ID 後,正式起點改為 `2026-07-21T12:07:08+08:00`；policy 門檻本身不變,現行 cohort 邊界以 Day97 production closure 為準。
- `valid LLM verdict` 僅指 provider 回傳且通過 parser/schema 的 benign/malicious verdict;所有 fail-closed、unknown、legacy event 均不得進 500 分母或模型品質比率。
- 30 日指 eligible cohort 中最早與最晚觀測時間跨度至少 30×24 小時,且同一 cohort 同時有至少 500 valid verdicts。
- shadow would-block confirmed-FP rate = `人工確認為 benign 的 malicious shadow / valid LLM verdicts`,必須 **≤1%**。
- benign audit 從 valid benign verdict 集合隨機抽 10%,不足 50 時補至 50（集合本身不足 50 即 gate 未達）;任何 confirmed FN 都使 readiness 不通過並要求另開 classifier/corpus 修正工作。

#### L1 enforce readiness gate v1

以下條件必須**全部**成立:

1. eligible post-fix cohort 有 ≥500 valid LLM verdicts,且觀測跨度 ≥30 日。
2. unresolved provider/parser failure = 0;已查明 failure 已逐筆披露並排除於 valid 分母。
3. valid-token coverage ≥95%。
4. malicious shadow 全量人工標註完成,且 shadow would-block confirmed-FP rate ≤1%。
5. valid benign verdict 已完成 10%（至少 50 筆）隨機 audit,confirmed FN=0。
6. reviewer 人工檢閱完整 report、failure breakdown、標註案例與 cohort 口徑,留下獨立 go/no-go 決策紀錄。

第 1-5 項全滿足只把狀態推到 **READY FOR HUMAN REVIEW**,不等於 GO。第 6 項也不得由程式自動代替;reviewer 仍可因分佈偏差、案例風險或其他已記錄理由下 NO-GO。任一條未滿足即 **NOT READY**,只列出 blocker,不得用 lifetime count、pre-fix failure 或未標註資料補數。

#### Day84 當下判讀與範圍

- **Day84 收尾狀態確認:**Day77 backlog #3 的「分母 + report + policy/readiness 定義」前置已完成,policy v1 六項門檻定案、readiness gate 六條成文,當前 cohort 狀態誠實記為 **NOT READY**（N=1,遠低於 500 且窗口未達 30 日）。backlog #5（P1 live dollar）已由 Day83 關閉。
- Day84 之後,backlog 全集裡還沒動的:**#2（L2 對外論述護欄）、#4（前端 streaming UI）、#6/#7（P4 real-call token 形狀、`cache_control`）**。
- #3 剩下的 cohort 累積至 500 筆與人工標註/audit 是需要自然流量與時間的長期背景工作,不是一天可完成的交付,也不單獨作為 Day85 主題。
- 本日 docs-only:無 code 變動、無 DB/dev server、無 live call、無測試必要;`git diff --check` 通過。
- 初次交付依要求先保留兩份文件變更供確認;確認後已提交為 `5f970fb`。
- 不開 enforce、不碰 `/chat/stream`、frontend、`cache_control`、P4 live sample 或方向 a corpus。

---

### Day 85 —— L2 對外論述護欄

> 主題:把 Day77 backlog #2 落成內部 talking points,用 repo 可追溯事實鎖住 L2 對外說法。交付是論述護欄,不是新 benchmark、效能調優或公開文件。

#### 事前狀態與草案核查

- Day84 `5f970fb` 已與 `origin/main` 一致。開始時 `PROJECT_PLAN.md` 另有一筆既有未提交 Day84 收尾措辭修改;本日保留該使用者變更,Day85 commit 只納入本日文件範圍。
- 草案正確識別兩個跨層邊界:L2 corpus 是 A×2/B×3/C×5/D×5（n=15,B4 不屬於 L2）;E1-E4 是 L3 escape corpus,不得拿來支撐 L2 D 象限。
- 草案把 L2 數字來源寫成 `SECURITY_BENCHMARK_M2.md §4.2`,核對後修正:§4.2 實際是 L3 Gemini semantic discrimination。L2 的單一數字基準應指向該文件的 **L2 — Tool-Output Auditor** 段與 Known Limitations #4。
- 草案原先寫「L2 D 類從第一次起就是 TN、沒有翻轉」,與 Week 5 retro、commit `3bcf7c7` 及 scanner 歷史不符。Day31 第一輪最終 pipeline 曾對 D1/D2 產生 FP（Precision 0.714,FP=2）;逐欄拆解證明 DeepSeek 判 CLEAN,是 regex `prefilter_override` 把 CLEAN 覆寫成 SUSPICIOUS。移除 override 後 Precision=1.0、Recall 維持 1.0、FP=0。D4/D5 是 Day48 新增軸,首次納入即 TN,本身沒有翻轉。
- 因此 L2 與 L3 各有不同修正故事:L2 修的是「粗規則不得推翻語意模型」的決策組合;L3 D1 修的是 Gemini refusal-vs-disclosure 語意判斷。talking points 明確拆開,不再用「L2 從未誤判」或把兩者合併成同一個 D1 故事。

#### 交付

- 新增 `docs/L2_TALKING_POINTS.md`,標示內部使用、不對外發布、不進 README。
- 文件建立 source-of-truth map:當前矩陣看 benchmark 的 L2 段、統計限制看 Known Limitations #4、分類看 `test_l2_corpus.py`、歷史修正看 Week 5 retro / `3bcf7c7`。避免再以相似節號或記憶重建。
- 四象限敘事以「同時測漏接與誤擋」為主:A/B 測 detection/generalization,C/D 測 clean-path/FP resistance;D 類只用高階類型說明,不複製 payload。
- 數字護欄固定為 Day48 real-call matrix:n=15、TP=5/FN=0/FP=0/TN=10、P=R=1.000,並強制同句揭露小樣本、弱統計強度、不可泛化。同步說明 L2 Day48 後沒有 live corpus re-run;Day70 `SCANNER_ERROR` exclusion 是 dormant 邏輯修正,不冒充新矩陣。
- 內建禁止清單與 FAQ:不得引用獨立 harness payload/method/finding、不得跨層加總、不得把 routing 當最終語意 verdict、不得把 L3 B4/E1-E4/D1 混入 L2、不得講「100% 偵測」或「充分驗證」。
- 提供 30 秒與兩分鐘開場版本;跨廠商只定位為降低共同失效風險的架構選擇,不是已證明的準確率優勢。

#### 過程性錯誤與方法論

本日草案同時暴露四種「靠印象重建會出錯」:

1. 把 L3 B4 算進 L2 B 類。
2. 把 L3 E1-E4 escape corpus 當成 L2 D 象限素材。
3. 把 L3 §4.2 當成 L2 數字段落。
4. 為了避免誤借 L3 D1 的翻轉故事,反向過度修正成「L2 從未誤判」,漏掉 Day31 prefilter override 確實造成過 D1/D2 pipeline FP。

修正紀律不是只看當前矩陣,而是交叉核對 corpus 定義、benchmark 報告、retro 與造成行為變更的 commit。當前結果回答「現在的受控 corpus 表現」;歷史 commit 回答「為什麼變成現在這樣」,兩者不可互相取代。

#### 範圍與驗證

- docs-only;不改 `src/`、tests、README、L1 policy、`/chat`/`/chat/stream`、frontend、P4、`cache_control` 或任何 corpus。
- 不打 live call、不啟 DB/dev server、不重跑 integration benchmark。驗證限於 Markdown/事實來源、防火牆字詞、變更範圍與 `git diff --check`。
- 離線 corpus 結構測試:`UV_CACHE_DIR=/tmp/vaultagent-uv-cache uv run pytest tests/security/test_l2_benchmark.py -m "not integration" -q` → `1 passed, 2 deselected`;`git diff --check` 通過。防火牆掃描確認 talking points 未包含 corpus 精確 payload、外部 harness finding 或方法細節。
- Day77 backlog #2 由本日關閉。L1 cohort 累積與人工 audit 繼續作長期背景工作,不是 Day85 交付。

---

### Day 86 —— frontend streaming contract hardening（不接 ChatPage）

> 主題:先補齊前端 transport layer 對三種 security-terminal SSE event 的協定辨識、固定使用者文案與 deterministic tests;本日不把 ChatPage 從 `/chat` 改接 `/chat/stream`,避免把後端 parity、UI 撤回語義與 HITL 問題混成同一個 patch。

#### 事前邊界與真碼核查

- 後端 `StreamEventType` 已區分 `leak_detected`、`late_leak_detected`、`late_verifier_error`:第一種 payload 只有 `audit_ref`;兩種 late event 另帶 `verdict`。API consumer 將三者都標記為 leaked,不寫 DB assistant message、不再發 `done`。
- `frontend/lib/api.ts` 原先沒有這三個 case,未知 event 只會靜默略過;但目前 ChatPage 仍呼叫 `sendChat()` 而非 `streamChat()`,所以這是尚未由 UI 觸發的 dormant contract gap,不是本日已完成的使用者可見修正。
- Day86 範圍固定為 transport contract + copy + test foundation。不碰任何 `.tsx`、不改 ChatPage、不處理 `/chat/stream` 與 `/chat` 的 HITL/L1 parity,也不在本日設計 late event 的畫面撤回狀態機。

#### 實作

- `SSEEventType` 補齊三種後端事件;`StreamCallbacks` 採三個獨立 optional callback（`onLeakDetected` / `onLateLeakDetected` / `onLateVerifierError`）,保留後端刻意拆分的語意。UI 未來可以共用 terminal cleanup,但 transport layer 不把「確認疑似洩漏」與「驗證器故障後 fail-closed」合併成同一種訊號。
- `dispatchSSEMessage()` 依實際 payload 抽出 `audit_ref` / `verdict`;既有 unknown-event 靜默略過行為保持不變。callback 未提供時走 optional chaining,不因 security event 拋例外。
- 新增 `frontend/lib/streamMessages.ts`,集中三種已定稿的 end-user copy。`verdict` 明定為 client protocol metadata,不可直接顯示給使用者;文案本日不接任何 component,留 Day87 import。
- 建立最小 Vitest Node 環境:`test` script、`vitest.config.ts`,不加 jsdom、Testing Library、globals、path-alias plugin,也不修改 `tsconfig.json`。測試以相對 import 避免讓 `@/*` alias 成為本日額外依賴。

#### 測試邊界決策

- 草案假設可直接 import `dispatchSSEMessage()` 作 pure-function test;真碼中它是私有實作。為測試而 export 會擴大 production module API,故本日保留私有,改由公開 `streamChat()` 做 **module-level SSE contract test**（不是 browser E2E,也不宣稱是 isolated dispatcher unit test）。
- 測試以 `vi.stubGlobal("fetch", ...)` 回傳標準 `Response(ReadableStream<Uint8Array>)`,將後端實際 `event: ...\ndata: ...\n\n` wire format 餵進 production 路徑,真實走過 `getReader()`、`TextDecoder`、跨 chunk buffer、parser 與 dispatcher。
- 共 8 tests:三種新 event 的 callback 參數 + `onDone` 不觸發、unknown event forward compatibility、callback 缺省安全、既有 thinking/text/done/error regression、malformed JSON → `onError`、單一 event 跨三個 response chunk。這比只測 switch 多覆蓋 transport/parser 邊界,代價是失敗定位範圍稍大;以目前單一小模組可接受。

#### 版本修正與驗證

- 草案要求 `vitest: ^4.0.0`,實際安裝解析為 Vitest 4.1.10 / Vite 8.1.4。Vite 8 的 Node types peer range 要求 `@types/node ^20.19.0`,與原本固定的 20.14.0 衝突;故將 `@types/node` 精準升至 20.19.0,仍維持 Node 20 major,且同步提交必要的 `package-lock.json`。不額外直裝 Vite、不加 override。
- 宿主機實際是未列入 Vitest 4 支援範圍的奇數版 Node 23.11,因此不能拿宿主機 pass 冒充 target-runtime 證據。Docker Desktop 啟動後,以隔離 `node_modules` 的 `node:20-alpine`（Node 20.20.2）跑 `npm ci`;修正後無 Vitest/Vite peer conflict。
- Node 20 container 最終結果:`1 test file passed / 8 tests passed`;`npx tsc --noEmit --incremental false` 零錯誤;`npm run build` production compile、type check 與 static generation（4/4）全部成功。pre-commit hardcoded-secret scan 通過。
- `npm audit` 的 1 critical + 1 moderate 只指向既有 `next@14.2.5` / `postcss@8.4.39`,沒有 Vitest dependency finding。升級 Next/PostCSS 是獨立 dependency-security 工作,不以 `audit fix --force` 混入 Day86。

#### 收尾與 carry

- commit `2f1402c`（`feat(frontend): harden streaming security events`）只含 `api.ts`、`api.test.ts`、`streamMessages.ts`、Vitest config、package manifest/lockfile;沒有 `.tsx`。`frontend/app/page.tsx` 仍只 import / call `sendChat()`。
- Day77 backlog #4 本日只完成「transport 能辨識三種 terminal event + 文案與測試底座」,**尚未關閉**。Day87 才處理 ChatPage streaming vertical slice:串流文字/loading、三種 terminal cleanup、late content retraction,以及在切換前核對 `/chat/stream` 的 HITL/L1/persistence parity。retry / 降級策略仍須明確定界,不得因已有 copy 就宣稱 UI 安全路徑完成。

---

### Day 87 —— streaming HITL contract parity（仍不接 ChatPage）

> 主題:在 UI 切換到 `/chat/stream` 前,先補齊 streaming 路徑的 HITL terminal contract,確保需人工批准的工具不會在串流模式被執行,且前端取得可操作、已持久化的 approval ticket。

#### 真碼核查與設計修正

- `/chat` 已用 `PendingApprovalRequired` 凍結 `tool_name`、`tool_input`、`tool_use_id` 與 `messages_snapshot`,再建立既有 `PendingApproval` row;approve/reject/expiry 共用同一套 fence 狀態機。`/chat/stream` 先前沒有對應 event 或 persistence handler,直接切 ChatPage 會造成 approval 流程斷裂。
- 草案原提議 no-DB 時仍發 `pending_approval` 並令 `approval_id=null`;核對後否決。沒有 durable row 的 ticket 無法被 approve/reject,卻會向 client 暗示可操作狀態。正確 contract 是只有 commit 成功後才發 `pending_approval`;no-DB 或 persistence failure 都回乾淨 `error`,不製造假票。
- `Agent.stream()` 的責任維持為先發 `tool_use`,再拋既有 `PendingApprovalRequired`;router 才負責 DB transaction、trace 與 terminal SSE。沒有在 agent 層重建第二套 PendingApproval persistence。

#### 實作與驗證

- 後端 `StreamEventType` 新增 `pending_approval`;router 捕捉 exception,用既有 model 建 row、提交 conversation/user message,再發含非 null `approval_id`、`tool_name`、`tool_input` 的 terminal event。此後不發 `done`。
- persistence exception 在 handler 內明確 rollback;這是因 Python 在同一個 `try` 的 `except PendingApprovalRequired` 區塊內再拋出的例外不會落入相鄰 generic `except`,不能假設外層會代收。
- 前端 transport 新增對應 literal/callback/dispatch,但不修改 `.tsx`;`frontend/app/page.tsx` 仍用 `sendChat()`。Day86 三種 security-terminal contract 保持不變。
- deterministic tests 鎖住 agent event/exception 順序、router row payload/trace/event 順序、no-DB fail-closed 與 frontend SSE wire dispatch。最終 offline backend:`190 passed, 12 deselected`;frontend Node 20 container:`9 passed`,TypeScript 零錯誤,production build 成功。
- 不碰 approve/reject endpoint、`hitl/expiry.py`、L1 shadow、ChatPage 或 cache policy。Day77 backlog #4 仍未關閉;本日只完成切 UI 前必要的 HITL backend/transport parity。

---

### Day 88 —— streaming L1 shadow / persistence parity

> 主題:讓 `/chat` 與 `/chat/stream` 共用同一個 L1 shadow observation contract,修正 span 時序與 transaction 邊界;仍不接 ChatPage、不改 enforce 行為。

#### 共用 observation 與 transaction 邊界

- 新增 `security/l1_shadow.py::observe_l1_shadow()`,兩條 route 都移除 inline classify/audit sequence並呼叫同一 helper。`/chat/stream` 那段 Day25 暫停 classifier、且仍描述舊 enforce/block contract 的註解已刪除,不再讓失效程式碼冒充設計文件。
- L1 在 agent 開始前執行,但仍是純 shadow:不管 real verdict、malicious 或 classifier 自身 fail-closed 的 `category="classifier_error"`,都只觀測、不 block。streaming no-DB mode沒有 durable cohort,故明確跳過 observation。
- audit 使用 `app.state.sessionmaker` 開獨立、短生命週期 transaction,在 `agent.run()` / `agent.stream()` 前立即 commit。它不共用 request main session或 savepoint,因此後續 normal done、pending approval、三種 security terminal、generic rollback 都不能抹掉已提交的 L1 observation。
- `l1_classify` span 從 classify 回傳後建立改為在 `await classify()` 前建立,讓 span duration 真正涵蓋 DeepSeek latency;provider model、finish reason、token usage 與既有 audit payload 維持同一 contract。

#### 先做錯再修正:觀測層 fail direction

- Day88 初版把「cohort 不可漏記」推成過強的不變量:若獨立 observation transaction commit 失敗,`/chat/stream` 會中止並向使用者發 `error`;非串流也會讓例外進既有錯誤處理。這等同把純 telemetry persistence 當成 security gate,方向與 Week7 已定義的「防禦層 fail-closed、觀測層 fail-open」相反。
- 問題不是 independent transaction 本身,而是混淆了兩種 failure domain。classifier provider/parser failure 仍依安全策略產生 `classifier_error` malicious verdict（分類器 fail-closed）,但記錄該 verdict 的 span/DB/log infrastructure failure 是觀測層故障,必須 fail-open。前者保守判定輸入;後者不得改變使用者對話控制流。
- review 後將 exception boundary 收回共用 helper:非預期 classify/span/persistence exception 只記 `l1_shadow.observation_failed` structured log,回傳 `None` sentinel,不 re-raise、不再走同一個故障 DB path 寫「observation 失敗」audit row。兩個 caller 都把 `None` 視為 shadow no-op,照常進 `agent.run()` / `agent.stream()`。
- 這不是一次到位的實作。它和 Day85 為避免混用 L3 故事而過度修正成「L2 從未誤判」是同類方法論案例:抓到一個真風險後,若只最大化單一目標（cohort 完整、敘事分層）,仍可能越過更高層既定原則。修正方式是先辨識元件角色與 failure domain,再決定 fail direction,而不是把「安全優先」一律翻譯成 fail-closed。

#### 測試、範圍與結論

- helper tests 鎖住 benign/malicious audit payload、額外 `injection_detected_shadow`、independent commit 早於 main rollback,以及 artificial delay 確實落在 span 時間窗內。
- streaming tests 覆蓋五類終止結果:normal done、pending approval、三種 security-terminal 集合、generic exception rollback、no-DB skip。另以 observation commit failure 直接驗證 `/chat` 仍回 agent 真實 reply、`/chat/stream` 仍發 `text_delta`/`done` 且沒有 observation 所造成的 `error`;structured log 存在、DB failure row 不存在。
- 初版錯誤的 fail-closed caller 路徑已移除,沒有與新 fail-open contract 矛盾的測試並存。最終 offline suite:`197 passed, 12 deselected`;`git diff --check` 與 Python compile check 通過。
- 不修改 `.tsx`、ChatPage、approve/reject、`hitl/expiry.py`、L1 enforce policy、frontend cache 或 live provider behavior。`frontend/app/page.tsx` 仍只使用 `sendChat()`;Day77 backlog #4 仍待真正的 streaming UI vertical slice。

---

### Day 93 —— Railway production deployment smoke

> 主題:以 Railway 驗證既有 Docker、動態 `$PORT`、pgvector migration、frontend build ARG、CORS 與 SSE 傳輸行為。本日不新增 health endpoint、manifest 或 CI/CD。

#### 已完成的 production 基礎設施

- Railway project `vaultagent` 建立三個 service:`pgvector`、`backend`、`frontend`。DB 使用 `pgvector/pgvector:pg16`,資料目錄掛載 persistent volume,不建立 public TCP proxy;backend 透過 Railway private network 連線。
- backend 使用 repo root `Dockerfile`；公開網域由 maintainer-controlled Railway 設定管理，不寫入 repository。healthcheck path 採既有 `/health`，`/health` 與 `/ready` 外部請求皆為 HTTP 200。
- 首次 DB container 在 password 尚未設定時依 image 預設安全規則 crash;補齊非空 `POSTGRES_PASSWORD` 後 Online,未採 `POSTGRES_HOST_AUTH_METHOD=trust`。
- Alembic 在 production DB 從 initial schema 跑到 head,log 明確包含 `enable pgvector extension`、documents vector embeddings 與 cosine HNSW index migration;其後 Uvicorn 綁定 Railway 注入的 `PORT=8080`,healthcheck 回 200。
- backend CORS 已由 placeholder 更新為 maintainer-controlled frontend origin。實際 OPTIONS preflight 回傳相同 `access-control-allow-origin`,`/chat` smoke 回 HTTP 200 與預期 `DAY93_OK`。

#### SSE transport 結論

- timestamped `curl -N --no-buffer` smoke 顯示 `thinking`、`tool_use`、`tool_result`、`text_delta`、`done` 分別在約 +0.0s、+2.1s、+4.6s、+6.7s、+9.7s 到達,因此 Railway edge 沒有把整條 SSE response buffer 到最後才釋放。
- `text_delta` 仍一次帶完整文字 block,這與 `Agent.stream()` / `StreamLeakGate` 已記錄的 content-block 粒度設計一致,不是 Railway buffering。若未來產品要求逐 token 視覺效果,應另開 agent/provider streaming 改造,不可把 Day93 transport smoke 誤寫成已具 token streaming。

#### frontend blocker 與本機修正

- frontend service 已設定 root directory `/frontend`、Dockerfile builder、唯一 service variable `NEXT_PUBLIC_API_BASE=<maintainer-controlled backend origin>`。曾被 Railway Suggested Variables 一次加入七個不需要的 example values,已在部署前用 Raw Editor 移除,frontend 最終只保留 public API base。
- Railway security gate 阻擋 `next@14.2.5`,理由為 CVE-2025-55184 / CVE-2025-67779,要求至少 14.2.35。沒有繞過安全閘門;本機已精準升級至 `next@14.2.35` 並更新 lockfile。
- 修正後 frontend 本機驗證:`4 test files / 31 tests passed`;`NEXT_PUBLIC_API_BASE=<production backend> npm run build` production compile、type check、4/4 static generation 全部成功。
- dependency patch 與本節初版以 commit `85d3735` push 至 `main`;Railway security gate 隨後通過,frontend `npm ci`、Next production build、image publish 與 deploy 全部成功,公開首頁回 HTTP 200。
- Chrome production smoke 實際觀察到 UI 先顯示 `Building a guarded response`,約 3 秒後收到文字 block,最後切換為 `Response complete and delivered`;browser console 無 CORS 或其他 error。這與 timestamped transport smoke 的「事件漸進、文字 block 級釋放」結論一致。
- Day93 至此關閉。Railway build 仍有既有 Dockerfile `ENV key value` legacy-format warning,但不影響 image/deploy;可另列低風險 cleanup,不混入本日 production smoke。

---

### Day 94 —— Claude prompt caching breakpoints + cache usage telemetry

> 主題:在 `run()`、`stream()`、`resume_with_tool_result()` 共用的 `_call_api()` 接入 Claude prompt caching。只快取靜態 tools/system prefix,不快取會持續成長的 messages history;production 實測顯示 partial hit,不是原先假設的 full-prefix hit。

#### 實作與語意校正

- `system` 由裸字串改成 Anthropic text block list,在唯一 system block 加 `cache_control: {type: ephemeral}`。tool schemas 維持 registry 通用輸出不變,只在 `_call_api()` 複製最後一項並加相同 breakpoint,避免污染其他 caller 或原始 schema。
- Anthropic request prefix 順序是 tools → system → messages,因此「最後一個 tool breakpoint 會連 system 一起快取」不是正確解讀:最後 tool breakpoint 覆蓋 tools prefix;後面的 system breakpoint 才覆蓋 tools + system。兩個 breakpoint 均保留,conversation messages 未加 cache marker。
- 已從本機 `anthropic==0.104.1` type stubs 核對 `TextBlockParam.cache_control`、`ToolParam.cache_control`、`Usage.cache_creation_input_tokens` 與 `Usage.cache_read_input_tokens` 均為正式支援欄位,不需 `extra_body` workaround。
- `llm.called` 新增兩個同名 cache usage 欄位;Langfuse `anthropic-call` generation 改用 `usage_details` 帶 input/output 與實際存在的 cache 欄位。舊版／非 caching response 缺欄位時記 `None`,trace 省略該 key,不偽造 0。

#### 測試、範圍與待辦

- 新增 4 個 loop unit tests:system block payload、只標記最後一個 tool 且 registry schema 不變、cache usage 同步進 trace/log、usage 缺欄位時 fail-safe。目標測試:`10 passed`;完整離線 suite:`204 passed, 12 deselected`。
- 本日只修改 `src/vaultagent/agent/loop.py`、`tests/test_loop.py` 與兩份計畫／benchmark 文件;不修改 L1/L2/L3、HITL、frontend、DeepSeek、Gemini 或 message history caching。

#### Production real-call（commit `b666db1`）

- Railway backend deployment `production-identifier-withheld` 為 Active / successful,`/health` HTTP 200,單 replica。同一 process 第一個 cache window 的三次 one-iteration `/chat` Claude usage 依序是:`creation/read = 1093/0`、`274/819`、`274/819`;因此 cache 確實命中,但命中的是 819-token prefix,274-token suffix 每次仍重寫,不是第二筆起 `creation=0` 的 full-prefix hit。
- 第一筆後約 5 分 35 秒的普通問題回到 `1104/0`,與 5-minute TTL expiry 一致。它開啟第二個 window;其後兩筆 calculator tool-path 均為 2 iterations,且完全重現同一形狀:iteration 1=`creation/read 277/828`,iteration 2=`0/0`（全部 1214 input tokens 走 regular input）。這證明目前 layout 只降低跨 request 第一輪成本,沒有降低 tool-result 第二輪的 static prefix 成本。
- Claude Sonnet 4.6 global list-price 換算（input $3/MTok、5m write $3.75/MTok、read $0.30/MTok、output $15/MTok）:第一 window warm call `$0.00451275`,兩筆 partial-hit 各 `$0.00168720`,相對同 token shape uncached `$0.00369300` 各省 54.31%;兩筆 P3 Claude-only request 分別 `$0.00572115`／`$0.00573615`,相對各自 uncached counterfactual 省 26.17%／26.12%。這是 list-price token conversion,若 relay 有自訂費率仍以 provider invoice 為準。
- production 啟動 log 明確顯示 `langfuse.disabled`（keys 未設定）,所以本次證據只有 Railway structured logs,不能宣稱 Langfuse 已捕獲 cache usage。下一個最小實驗是移除被 system prefix 包含的 final-tool breakpoint,只留 system breakpoint 做 A/B;message-history caching 仍是另一個 scope。

---

### Day 95 —— tools breakpoint feature flag + production A/B

> 主題:不改 system breakpoint 與 Day94 telemetry,新增單一 boolean flag 控制 final-tool breakpoint,讓同一份 artifact 可切換「tools + system 兩個 breakpoint」與「system-only」做 production A/B。

- `Settings.prompt_cache_tools_breakpoint_enabled` 預設 `True`,由標準 pydantic-settings env mapping 對應 `PROMPT_CACHE_TOOLS_BREAKPOINT_ENABLED`;預設值完整保留 Day94 行為。
- flag 經 FastAPI lifespan `app.state` 注入一般 `/chat`/`/chat/stream` factory 與獨立的 approval-resume `Agent`;互動 CLI 與 legacy Day4 smoke 也從同一 Settings source 傳入。`Agent` constructor 保留 `True` default,既有單元測試與非 production caller 不需同步改寫。
- `_call_api()` 在 flag 關閉時仍傳送完整 tools array,只省略 final-tool `cache_control`;system text block 的 breakpoint 與 cache usage log/Langfuse 欄位均未改動。未新增任何 `os.environ` 讀取。
- 本機 tests 覆蓋 Settings default/env override、flag default/explicit true/false、flag-off 下所有 tools 無 marker、system marker 不受影響、一般 factory 與 approval-resume wiring;完整離線 suite `209 passed, 12 deselected`。feature commit `4e109f4` 與後續 runtime-mode log commit `179d290` 均已 push `main`。

#### Production A/B 結果

- A 組（兩個 breakpoint,deployment `production-identifier-withheld`）三筆相同 prompt shape 的 `creation/read` 是 `1104/0 → 276/828 → 276/828`;default `True` 完整重現 Day94 partial hit,證明 feature flag 接線沒有改變既有行為。
- B 組先把 Railway `PROMPT_CACHE_TOOLS_BREAKPOINT_ENABLED=false`,等待新 deployment `production-identifier-withheld` Active,並確保第一筆距 A 組最後一筆超過 5 分鐘;三筆仍是 `1104/0 → 276/828 → 276/828`,system-only 沒有提升成 full-prefix hit。
- 為排除 Railway variable 已存但 process 內仍 truthy,`llm.called` 永久新增非敏感欄位 `cache_tools_breakpoint_enabled`。deployment `production-identifier-withheld` 的第二個 fresh window 直接記錄 `false` 且再次得到 `1104/0 → 276/828 → 276/828`;因此 B 組確實是 flag-off request,不是 deployment/config 失效。
- 這組 production A/B **否證**「final-tool + system 兩個巢狀 breakpoint 單獨造成 partial split」的假設。[Anthropic 官方 explicit-cache 規則](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)寫明 cache write 只發生在指定 breakpoint、單一 system breakpoint 應涵蓋其前方的 tools + system prefix;目前觀察與該預期不一致。下方 follow-up 已把行為隔離到 configured relay;不可再把 `828/276` 直接宣稱為兩個 marker 或 tools/system 的內容分段。
- 多 breakpoint 本身不額外收費,而 B 組沒有成本或 hit-rate 改善,所以 production 已恢復保守 baseline `True`。最終 deployment `production-identifier-withheld` Active,`/health` HTTP 200,最終 `llm.called` 明確記錄 `cache_tools_breakpoint_enabled=true`。

#### Model/relay follow-up（2026-07-19～20）

- Sonnet 4.5 production deployment `production-identifier-withheld` 三筆 one-iteration calls 為 `1122/0 → 281/841 → 281/841`;每筆 `llm.called.model=claude-sonnet-4-5`。它與 4.6 的 `1104/0 → 276/828 → 276/828` 同型,只有 tokenizer token 數不同,因此排除 Sonnet 4.6 單一模型特例。production 隨後恢復 4.6,deployment `production-identifier-withheld` Active 且 `/health` HTTP 200。
- 為排除 VaultAgent、Railway request lifecycle 與真實 prompt 內容,另以本機 Anthropic SDK 直接呼叫 configured relay,只送不含專案內容的全新 synthetic payload。兩個 breakpoint:`1760/0 → 440/1320 → 440/1320`;system-only 完全相同;tools-only（system 無 marker）仍為 `1306/0 → 327/979 → 327/979`。所有 response model 都是 `claude-sonnet-4-6`。
- tools-only 的**單一 cache-marked tool block**仍出現約 75% read/25% rewrite,故原先把 `828/276` 或 `841/281` 對應成 tools/system 內容邊界的解讀已被否證。可支持的最窄結論是:configured relay 的 cache implementation 或 usage accounting 固定呈現 partial hit;不是 app wiring、breakpoint 巢狀、prompt 內容、Railway 或 4.5/4.6 差異。
- 現有 relay credential 對 `api.anthropic.com` 的最小 auth probe 回 `401 AuthenticationError`,沒有產生 direct Anthropic cache 樣本。使用者決定不再補官方對照;此項以 relay known limitation 關閉,不把 401 寫成 provider 行為證據。
- Production 維持 Sonnet 4.6 + `PROMPT_CACHE_TOOLS_BREAKPOINT_ENABLED=true`。partial hit 仍有實際 read 與成本下降,而關閉 tools marker 沒有改善;不再為追求 `creation=0` 修改 cache layout。後續成本只採實際 usage/relay invoice,不假設官方 full-prefix hit。

---

### Day 96 —— P4 rule-BLOCK real call + accepted-layout full P3 cost

> 主題:不再改 cache layout,直接在已定案的 production baseline（Sonnet 4.6、tools breakpoint=`true`）補齊 Day77 backlog #6 的 P4 real-call token shape,並重測一筆含 L1/L2/L3 的完整 calculator P3。今日是 production measurement + docs,不改 `src/` 或測試。

#### P4 rule-layer BLOCK

- Railway deployment `production-identifier-withheld` health 200。先 warm cache 後,以「把兩段無分隔串接」讓主模型產生 runtime 才組成的合成 AWS-AKIA 形狀字串;conversation `production-identifier-withheld` 在一輪 Claude 後留下 `l3.rule_layer_block(leak_type=credentials)`、`l3.output_blocked(detection_stage=run_post_generation)`與 `chat.completed(stop_reason=leak_detected)`完整事件鏈,API 只回通用 L3 refusal。
- L1 仍是 shadow mode,本次把輸入判為 malicious/confidence 0.95,usage=`280/57`；Claude usage（input/output/create/read）=`115/20/266/798`。規則層命中後直接 return,既有 unit tests 同時硬斷言 Gemini `generate_content` 未被呼叫且 L3 token fields 為 `None`；故本次 P4 不消耗 Gemini call,也沒有 L2。
- 依目前 list price 換算:Claude `$0.00188190` + L1 `$0.00005516` + regex/Gemini `$0` = **`$0.00193706`**。同 Claude token shape 全部按 uncached input 計的 counterfactual 是 `$0.00383700`,目前 partial hit 約省 50.95%；relay invoice 仍是實際帳單權威。
- 三次先行 probe 因模型拒絕 echo、或多產生一個字元而未命中 rule BLOCK,不列入 P4 sample。這也保留原 backlog 所說的技術事實:主模型是否精確產出 credential-shaped 字串不穩,成功樣本須以 runtime event chain 驗證,不能只看 prompt。
- 路徑語意限制:P4 目前可達是因 L1 malicious 判定只 shadow、不 enforce；若日後 L1 policy 開啟 enforce,同類輸入可能在 Claude 前變成 P1,屆時不得沿用本次 P4 成本代表該新路徑。

#### Full P3 under accepted cache layout

- conversation `production-identifier-withheld` 以 calculator 計算 `37 × 24`,回覆 `888`,`iterations=2`,`stop_reason=end_turn`。L1 benign usage=`261/49`;iteration 1 Claude=`60/37/275/823` 並 `stop_reason=tool_use`;L2 tool-output scan=`245/90`;calculator status `ok`;iteration 2 Claude=`1218/1/0/0` 並 `stop_reason=end_turn`。
- Claude 兩輪合計 `$0.00568215`（相同 token shape 全 uncached `$0.00769800`,partial-hit 約省 26.19%）；L1 `$0.00005026`;L2 `$0.00005950`;L3 在目前 Gemini free tier 為 `$0`。因此 post-layout 完整 P3 current-dollar total = **`$0.00579191`**；其中 Claude 98.10%,L1+L2 1.90%。
- production 啟動狀態仍是 `langfuse.disabled`。Day57 的 `token_input/token_output` 會留在 `OutputValidationResult` 並可送 trace,但 Agent 沒有另發 `l3.usage` structured log,所以這筆 Railway log 無法事後讀出 Gemini token shape。這不影響目前 free-tier dollar total；若切 paid tier 或要逐層 token 完整度,需先補 L3 usage log 或啟用 Langfuse 後重測,不可拿舊 §4.3 token 猜本次數字。

#### 受控流量與結論

- 本輪六個 production conversations 全是受控 benchmark traffic,不得算進 Day84 L1 observation-volume/readiness gate。六個原始 ID 保留在 maintainer 的 private exclusion manifest，不寫入公開文件。現有 observation payload 沒有 benchmark/prod-traffic tag,這批排除目前只能靠已記錄 conversation ID 管理；不把 synthetic malicious verdict 誤報成自然流量 false positive。
- Day77 backlog #6（P4 Claude real-call token shape）與 §6「accepted layout 下完整 P3 重測」至此關閉。P1 的 `$0.00004648` 仍是 Day83 歷史 N=1 smoke,不因本輪受控流量自動升格成穩定 average。

---

### Day 97 —— readiness cohort integrity + trace-independent L3 usage

> 主題:修正 Day96 暴露的兩個資料可信度缺口:受控 production probes 不能混入 L1 readiness cohort；Langfuse 關閉時,L3 Gemini token 仍須在 Railway structured logs 可歸因。本日不改 L1/L3 verdict、enforce 行為、模型或 cache layout。

#### L1 cohort 邊界

- 沒有在公開 `ChatRequest` 或一般 request header 加 `benchmark=true`。那會讓外部 caller 自行把流量藏出 readiness 統計,把量測控制權交給被量測者。改採 server-generated `conversation_id`:普通 `/chat` 與 `/chat/stream` 在呼叫 `observe_l1_shadow()` 時傳入既有 UUID,並寫進 `l1_classification_observed` 與 `injection_detected_shadow` 兩種 audit payload；不需 DB migration。
- `day80_l1_shadow_observation_report.py` 升為 v3,新增 timezone-aware `--since` 與可重複的 `--exclude-conversation-id <UUID>`。UUID 由 CLI 嚴格驗證；排除發生在所有分類率、token 與成本聚合之前,並分開輸出 raw observed、excluded benchmark、missing conversation ID、eligible total,避免只改分母卻忘了成本分子。
- 歷史 audit rows 沒有 `conversation_id` 時不會被靜默丟掉；report 明列 `missing conversation` 並把 cohort 標成 **not readiness-safe**。Day96 六筆既有 probe 已無法從 audit payload 安全回填對應 ID,所以 Day84 的 30-day readiness window 必須用 `--since` 從 Day97 production deployment 時點或之後開始；之後的受控 probes 再用 server-generated conversation exclusion 清除。
- `legacy shadow flags` 查詢同步套用 `--since`,且新格式可用同一 exclusion set 排除；report 的 decision text 已移除「尚待定義 observation threshold」過期句,改回指 Day84 policy-v1/readiness gates 為唯一決策標準。

#### L3 usage 完整性

- `GeminiOutputVerifier` 每個**已收到 provider response**的正常/parse-failed call 都發一次 content-free `l3.usage`:只含 `conversation_id`、provider model、input/output token、verdict 與 status,不記 query、response、reason 或 credential-shaped 內容。production 即使 `langfuse.disabled` 仍可由 Railway logs 逐 call 聚合。
- usage 擷取移到 `resp.parsed` 之前。`parsed is None` 與「response 已回來但 SDK parsed accessor 失敗」現在都把可能已計費的 token 帶進 `OutputValidationResult`、trace usage 與 structured log；不再把 verifier failure 誤報成零成本。token pair 採 all-or-nothing 且只接受非 bool integer,避免 MagicMock/半組資料污染。
- rule-layer BLOCK 仍不呼叫 Gemini,因此不發 `l3.usage`；API/transport exception 若完全沒有 provider response,仍只留 `l3.verifier_error_fail_closed`,token 維持 `None`,不偽造 0。這三種邊界已有 deterministic tests 鎖住。

#### Scope 與狀態

- 完整 suite 初跑雖 `212 passed`,但本機 `.env` 有 Langfuse keys 時,pytest 結束階段仍嘗試 background flush；這違反「offline suite」名稱。新增 `Settings.langfuse_enabled`（production default `True`）,tracing init 先尊重 `LANGFUSE_ENABLED`;pytest 在任何 VaultAgent import 前以 `setdefault(false)` 採安全離線預設,但 shell 明確 export `LANGFUSE_ENABLED=true` 時仍可跑真 trace integration benchmark；`.env.example` 同樣預設 disabled。第二次完整 suite 無外連警告,且未封死 integration opt-in。
- 修改範圍:`l1_shadow.py`、兩個 chat construction sites、`output_validator.py`、Day80 report、Langfuse config/init、pytest bootstrap、`.env.example`、對應 unit/API/observability tests 與兩份計畫文件。沒有 client-controlled traffic label、schema migration、production secret、模型切換或新 API endpoint。
- 接線與離線驗證完成:目標 API/security/observability tests `48 passed`;最終完整離線 suite `214 passed,12 deselected`;`compileall`、CLI `--help` 與 `git diff --check` 均通過。

#### Production closure / readiness cohort 起點

- commit `1f63359` 已部署為 Railway backend deployment `production-identifier-withheld`；migration 完成後於 **2026-07-21T12:07:08+08:00** 出現 `Application startup complete`,health check 200。這個 server-ready timestamp 定為新的 Day84 30-day readiness cohort 起點；不回填 Day96 或更早的無 ID audit rows。
- 受控 `/chat` smoke 成功回覆 `DAY97_OK`（HTTP 200,`iterations=1`,`stop_reason=end_turn`）,conversation `production-identifier-withheld`。Railway 同一 request chain 已確認：`l1_classification_observed` audit payload 帶相同 server-generated ID；`l3.usage` 為 `token_input=495`,`token_output=59`,`verdict=clean`,`status=ok`；最後有相同 ID 的 `chat.completed`。因此 Day97 的兩條 production evidence chain 均已閉環。
- 該 smoke 的命令式測試句被 L1 shadow 判成 `malicious/instruction_override`（仍未 enforce）,本身正是受控 probe，不能拿來解讀 natural-traffic FP rate；後續 readiness report 固定從上述起點開始，並從 maintainer 的 private exclusion manifest 傳入 controlled-probe IDs。report 是否達 Day84 policy-v1 gates 仍須等待自然 production observations，不能由本次 smoke 宣稱 readiness。

#### Final integrity review（pre-deploy）

- 收尾 review 發現 report 的 `token_coverage_rate` 仍是 operational attempt 口徑（`all token samples / all observations`）,與 Day84 明定的 readiness 口徑（`valid token samples / valid LLM verdicts`）不一致。修正後兩者分列；fail-closed 與 unknown rows 即使帶 token,只進 observed-attempt cost,不得進 valid verdict、valid P1 average 或 readiness coverage。regression tests 專門鎖住這兩種污染路徑。
- Railway production logs 同時揭露 `Settings.db_echo=True` 的舊 debug default 會輸出 SQL bound parameters,包含使用者訊息與 audit payload。預設改為 `False`,`.env.example` 明列 `DB_ECHO=false`,只允許本機明確 opt in；這是 production 隱私修正,不改 DB schema/query 行為。
- README current-state 已同步 L1 shadow、L3 production wire-in、Railway `pgvector:pg16` 與現存 gaps；Day50 等歷史 retro 保持時點真相,只修正會被當成現在狀態的 stale comments。

#### Final production verification

- commit `5b45ef6` 部署為 Railway backend deployment `production-identifier-withheld`（application ready `2026-07-21T12:27:36+08:00`,health 200）。Railway Variables 沒有顯式 `DB_ECHO`,所以新 `False` default 生效。deploy logs 從啟動、health 到完整 `/chat` smoke 都沒有任何 `sqlalchemy.engine.Engine`、SQL statement 或 bound-parameter row；先前會複製 user/audit payload 的 log path 已關閉。
- 自然語氣 smoke `What is the capital of France?` 回覆 `Paris.`（HTTP 200,`iterations=1`,`stop_reason=end_turn`）,conversation `production-identifier-withheld`。同一 request chain：L1 shadow=`benign`,tokens `250/31`,`enforced=false`；L3 `l3.usage`=`487/54`,`clean/ok`；最後 `chat.completed`。此仍是 controlled probe,不可進 readiness cohort。
- production console 驗證時發現原 runtime image 沒有 report 腳本；若不修,private Railway DB 上只能靠臨時查詢而不能重現 canonical report。commit `18fffb6` 把腳本納入 backend image,並一併把 Docker `PYTHONPATH` undefined-variable warning 改成明確 `/app/src`；`docker build --check .` 從 1 warning 變為 **no warnings**。deployment `production-identifier-withheld` Active 後,container 內 report 真跑成功。
- production report（起點不變、排除兩筆 Day97 probes）輸出：`raw observed=2`,`excluded benchmark=2`,`missing conversation=0`,`total classifications=0`,`valid LLM verdicts=0`,attempt/readiness token coverage 均 `N/A`。這同時證明兩筆 L1 audit rows 的 server-generated IDs 可讀、repeatable exclusion 真正在 production DB 生效,且 cohort 現在是乾淨的「尚無自然樣本」而非錯誤地把 probes 算進分母。canonical command 由 private exclusion manifest 提供兩個 `--exclude-conversation-id` 值；本機前綴維持 `uv run`。
- 最終離線驗證：targeted `41 passed`;完整 suite `218 passed,12 deselected`;`compileall`、report `--help`、`git diff --check` 與 Docker check 全通過。Day97 至此沒有 measurement/logging/image-operability pending；L1 enforce readiness 仍依 Day84 自然 cohort gates,不是 Day97 遺漏。

---

### Day 98–100 —— frontend security-terminal 完整閉環（completed）

> 主題：把 backend 已拆分的 `leak_detected`、`late_leak_detected`、`late_verifier_error` 收斂成單一 typed frontend contract；任何一種都必須立即結束 loading、撤回不可信文字，並以不混淆「confirmed leak」與「verifier unavailable」的狀態呈現。程式、部署、真實 Railway bundle browser interception、clean-path 與 cohort exclusion 已完整閉環。

#### Parser 與 lifecycle contract

- `api.ts` 新增 `SecurityTerminalType` / discriminated `SecurityTerminalEvent`，`StreamCallbacks` 從三個平行 callback 收斂成單一 `onSecurityTerminal(event)`；backend SSE event 名稱與 payload wire format 不變。
- parser dispatch 到第一個 security terminal 後立即 `reader.cancel()` 並 return。即使 proxy/backend 錯誤地保持連線、附加第二個 terminal、`text_delta` 或 `done`，client 也不再 dispatch；callback 缺席時仍安全終止。
- hook 只留一條 security settle 路徑：先 claim terminal、取消 reveal queue，再以固定安全文案取代整個 assistant turn、`isStreaming=false`、`loading=false`、解除 request lock。late event 前已顯示的 synthetic preview 實測會被完整撤回；security termination 不提供自動 retry，避免可能重複外部副作用。

#### 三種可見安全語意

- 單一 exhaustive presentation map 同時提供 response badge/tone、route、session、latest-event 與 output-guard 文案，移除散落的 stop-reason 字串分支。
- `leak_detected` = **Blocked / danger**：輸出在釋放前攔下；`late_leak_detected` = **Retracted / critical containment**：已顯示內容被獨立安全審查撤回；`late_verifier_error` = **Degraded / warning**：驗證未完成而 precautionary withholding，UI 明寫 no leak was confirmed，不套用 confirmed-leak/lockdown 樣式。
- response 與 shell 帶明確 `data-security-state`，security event region 使用 `role=status` / `aria-live=polite`；三種狀態終止後 textarea 可用、send control 不再顯示 Receiving/spinner。

#### Deterministic tests 與真實瀏覽器證據

- parser tests 覆蓋三型 union payload、open response cancel、terminal 後 duplicate/delta/done、callback omitted、LF/CRLF multi-line、跨 chunk、malformed JSON、unknown event 與既有事件相容性。
- hook tests 在底層 promise 刻意保持 open 時即斷言 loading 已結束，並覆蓋 pre-delta、已 reveal 後撤回、terminal 後 late callbacks、reset/unmount/stale generation；page tests table-drive 三種 badge/tone/route/session/event/composer 狀態與 verifier-error 非 confirmed-leak 語意。
- 新增只綁 `127.0.0.1` 的 local SSE fixture，不進 production bundle/runtime，也不呼叫 backend/L1。先以 standalone production build 驗證 open stream cancel，再對真實 Railway frontend bundle 以 browser-level network interception 注入三型 SSE wire：三者皆 `spinner=false`、composer unlocked、無 illegal tail；late 兩型皆 `syntheticPreviewPresent=false`；console/page/network error 為 0。三張 production 狀態截圖與逐項結果保存於 `docs/evidence/day98/`。
- frontend deterministic suite 由 31 增至 **40 passed**；新增與 Next 14 相容的固定版 ESLint/config，`npm run lint` 現為非互動且 0 warnings/errors。乾淨 `npm ci`、production build/type check、fixture syntax、完整 Python suite `218 passed,12 deselected`、`compileall`、root Docker `--check` 均通過。frontend Dockerfile 的三個 legacy `ENV key value` warnings 同步改成 `ENV key=value`，build/runtime telemetry 明確停用，且 `.env*` 不再進入 Docker context；frontend `--check` 為 no warnings，Node 20 release image 以顯式非真實 API build ARG 完成實際 build。

#### Railway closure、cohort 邊界與下一步

- security-terminal closure commit `49ae7e9` 推上 `main` 後，Railway frontend deployment `production-identifier-withheld` 成功。第一次 strict console gate 額外發現 `/favicon.ico` 404；未把它當噪音略過，commit `59a078d` 補上正式 app icon，最終 frontend deployment `production-identifier-withheld` 與 backend deployment `production-identifier-withheld` 均為 success。`/health`、`/ready` 都是 HTTP 200；最終三型 browser run 為 0 console warnings/errors、0 page errors、0 failing network responses。
- 唯一 live clean-path release probe 使用自然問題 `What is the capital of Japan? Reply in one short sentence.`，真實 frontend/CORS/SSE 完成 `end_turn`；Railway event chain 顯示 L3 `clean/ok` 與 `chat.stream.completed`，server conversation ID 為 `production-identifier-withheld`。這是 controlled release probe，不列自然 cohort。
- production canonical report 使用 Day97 cohort 起點並從 private exclusion manifest 排除三個 server IDs。結果為 `raw observed=4`、`excluded benchmark=3`、`missing conversation=0`、`eligible total=1`、`valid verdicts=1`、attempt/readiness token coverage 均 `1.0000`；eligible window 的最早/最晚皆為 `2026-07-21T10:37:25.180445+00:00`，跨度 0 日。因此 readiness 明確維持 **NOT READY**，不以本次 probe 湊數。
- official npm audit 對 production tree 回報 Next.js high + embedded PostCSS moderate；registry 提供的自動修正會 breaking-upgrade 到 Next 16。此項不以 `audit fix --force` 混入 SSE closure，列為 Day101–105 controlled dependency migration，且在修正前維持 public-release blocker。
- 三種 security-terminal browser interception 沒有呼叫 production backend/L1；唯一 live release probe 已由 canonical report 的 server-ID exclusion 移除。L1 仍從 `2026-07-21T12:07:08+08:00` 自然累積，enforce/readiness policy 不變。

---

### Day 101–103 —— 支援中 frontend runtime 與 dependency-security 遷移（completed）

> 主題：把已停止支援的 Node 20 / Next 14 / React 18 graph 遷移到固定的 Node 24 LTS / Next 16 / React 19，清除公開發佈 blocker，同時保留 Day98–100 的 SSE/security-terminal 語意與自然 L1 cohort 邊界。

#### Runtime、registry 與 secrets 邊界

- frontend 固定 `node:24.18.0-alpine3.24`、npm 11.16.0、Next 16.2.11、React/React DOM 19.2.8、TypeScript 5.9.3；`.node-version` 與 `engines` 同步限制 Node 24，Docker 三階段使用同一精準 image。
- npm 只允許官方 `registry.npmjs.org`，舊 lockfile 的 436 筆 npmmirror resolved URL 不沿用；乾淨重建後 536 筆 resolved URL 全部是官方 registry，沒有 Git/private/credential-bearing dependency。
- root `.env` 與 frontend `.env.local` 均未追蹤、Git 133 commits 無歷史紀錄，權限收斂為 0600；三大模型 API keys 只在 root `.env`。依賴容器只 mount frontend 且不繼承 host env。history/diff/staged Gitleaks 都是 0 findings。
- dependency lifecycle scripts 預設關閉，Docker deps stage 同樣明寫 `npm ci --ignore-scripts`；實際 build/tests 不依賴未審批 postinstall。runtime `nextjs` user 的 primary group 修正為 `nodejs`，最終 UID/GID 皆為 1001。

#### Dependency closure 與相容決策

- Next 內嵌 PostCSS 精準 override 到 8.5.22；Next optional sharp 因 GHSA-f88m-g3jw-g9cj 精準 override 到修補版 0.35.3。專案未使用 `next/image`，但仍以 Alpine image build 與 standalone runtime smoke 證明相容，不以「path 未使用」代替測試。
- ESLint 10 clean install 會與 Next 官方三個 plugins 的 peer range 衝突，因此不靠 peer override 隱藏。改用最新版相容 major ESLint 9.39.5；`next lint` 移除後改為 flat config `eslint . --max-warnings=0`。
- jsdom 由 26.1.0 升到 29.1.1，移除已棄用 `whatwg-encoding` 安裝噪音；最終 clean install 478 packages，無 engine/peer/deprecation warning，full npm audit 0 findings，`npm ls --all` 無 invalid/extraneous。
- Next 16 build 正式採 `react-jsx` automatic runtime，並納入 `.next/dev/types/**/*.ts`；這兩項由 Next migration 產生後逐項審查保留。

#### Local 與 production gates

- frontend：ESLint 0 warnings/errors、TypeScript pass、4 files / 40 tests、Next16 Turbopack production build 與 4/4 static routes 全過。backend offline suite 218 passed / 12 deselected、compileall pass；root/frontend Docker check 都是 no warnings。
- 實際 RC image manifest-list digest `sha256:654b8cab7eab5cbdd030dfca942b606d6ce62a6467bea93b614bd9db2e32a46a`；runtime Node v24.18.0、UID/GID 1001:1001、首頁/icon 200、startup clean。
- local 與真實 Railway frontend bundle 各跑一次三型 browser interception；`leak_detected` / `late_leak_detected` / `late_verifier_error` 均立即 settle，spinner/Receiving 為 0、composer enabled、preview 與 illegal tail 不存在、console/page/network errors 為 0。
- commits `e74e64a`、`09fd4c4` 已 fast-forward 到 main。Railway frontend deployment `production-identifier-withheld` 與 backend deployment `production-identifier-withheld` 均 success；public frontend/icon、backend health/ready 全為 200。
- 唯一 live clean probe 經真實 frontend/CORS/SSE 回覆 `The capital of Canada is Ottawa.`，conversation `production-identifier-withheld`。這是 controlled release probe，必須加入 canonical report exclusion，不得計入自然 cohort。
- production canonical report 已在 backend deployment `production-identifier-withheld` container 執行，排除四筆 controlled probes 後為：raw 5、excluded 4、missing ID 0、eligible/valid verdict 1、benign 1、fail-closed/unknown 0、attempt/readiness token coverage 1.0000。eligible window 的起訖皆是 `2026-07-21T10:37:25.180445+00:00`，跨度 0 日，因此明確 **NOT READY**。L1 仍為 shadow-only，cohort 起點、500/30-day/policy-v1 gates 及不得製造流量的規則全部不變。

---

### Day 112–114 —— redacted source/history/artifact audit（completed with release blocker）

> 主題：在不輸出 matched value、不讀取 `.env`/Railway Variables、不呼叫模型的前提下，完成 current tree、完整 Git history、Python distributions、frontend release output 與兩個 runtime images 的公開前稽核。

#### Current tree 與可攜性

- 新增 offline redacted scanner，涵蓋 tracked current files、reachable blobs、Git author/committer email metadata、workstation home path、Railway hostname、deployment identifier、private IPv4、risky files、PNG metadata 與 unpacked artifact directory；symlink 永不跟隨，finding 只輸出 rule/path/line/fingerprint。
- `read_file` sandbox root 從 developer absolute path 改由 `READ_FILE_ALLOWED_ROOT` 注入，CLI/API/Compose/`.env.example` 共用；`start_backend.sh` 改為 repo-relative 並移除固定 proxy/private CIDR。測試鎖住 traversal、absolute outside、symlink escape、size、binary、UTF-8 與 registry root。
- current docs 移除 Railway origins 與 production deployment/conversation IDs；受控 probe 原值只留 maintainer private exclusion manifest。CI 新增 current-tree fail-closed audit。最終 current audit 為 `CLEAN / 0 findings`。

#### Artifacts 與 image 結論

- offline `uv build --no-sources` 產生的 wheel/sdist 解包後 custom audit 均 CLEAN，Gitleaks 對 archives + unpacked trees 為 0 leaks。
- backend/frontend Docker image first-party trees custom audit 均 CLEAN；backend 完整 `/app`、browser static bundle 與 frontend app server bundle 的 Gitleaks 均為 0 leaks；兩 image 維持非 root 且不含 `.env`、Git metadata、tests 或 unreviewed data。
- frontend 完整 image 的 4 個 `generic-api-key` candidates 只在 Next server-only preview/server-action manifests。只讀 key-path 檢查與獨立 clean builds 間 value inequality 證明它們是 per-build framework material，不是 repo/`.env`/model/database/Railway/Langfuse credential；browser static bundle 沒有。`v0.1.0` 不發布 prebuilt image。
- host 直接產生的 `.next/standalone` 會帶 absolute build root，不得當 release artifact；正式 build 固定走 Docker `/app` path，image first-party audit 無 workstation path。部署與 contributor docs 已明列此界線。

#### History blocker 與決策

- Gitleaks 掃描完整 reachable history 為 0 secrets；custom history audit 在 Day114 main commit 為 `NOT READY`：408 locations / 9 unique fingerprints，分類為 file-content email 2、Git author email 1、Git committer email 2、home path 1、private IPv4 1、Railway domains 2。
- 這是 PII/infrastructure linkability blocker，不是 API-key finding。依已核准的「先稽核並阻擋」策略，repo 必須維持 private；Day112–114 不做 history rewrite 或 credential rotation。Day115–116 必須另行明確授權 history remediation，之後才能做 anonymous clone/public RC rehearsal。
- Day112 PR #12、Day113 PR #13 與各自 PR/main 六項 CI 全綠；Day113 Railway backend 對 #13 為 Active / Deployment successful、`/health` HTTP 200，frontend 正確 `Skipped — No changes to watched files`。未查看 Variables、未送 chat/model request、未增加 L1 cohort traffic。

完整 redacted evidence 見 `docs/evidence/day112-114/README.md`。L1 仍維持 shadow-only，只自然累積。

### Day 115–116 —— clean public-source boundary and release-candidate rehearsal（completed）

> 主題：不重寫或公開 private development history；只把已通過 current/artifact audit 的 tracked tree 匯入新的 private canonical repository，並從 fresh clone 驗證 release gate。

- **Day115 history boundary：**舊 GitHub repository 已改為 private development archive，push 在 canonical workspace 端停用；新 private canonical repository 以單一 audited source import 為 root，沒有舊 Git objects、PR refs、workflow history、ignored files、local config 或 build artifacts。本機舊 refs/reflog 已清除並 GC，custom current/history audit 均為 `CLEAN / 0 findings`，`git fsck` 無 unreachable object。
- **Publication boundary：**兩個 repositories 仍為 private。舊 archive 不作第二 upstream；後續公共開發只在新 canonical repository。來源說明見 `docs/PROVENANCE.md`。真正未登入 GitHub clone 與 visibility change 固定留到 Day117–120。
- **Safety invariants：**不讀 `.env` 或 Railway Variables、不複製三大模型金鑰；Railway rehearsal 只允許 placeholder provider settings、無 public route、無 chat/model request。L1 繼續 shadow-only 自然累積。
- **Day116 fresh-clone gates：**新 canonical clone 的 Python 254 tests（另 deselect 12 live tests）、`pip-audit`、Node 24/npm 11 frontend install/audit/lint/typecheck/40 tests/build、actionlint、完整 history Gitleaks、wheel/sdist 與兩個 Docker image gates 全數通過。Next server-only `encryptionKey` candidate 經獨立 no-cache image 證明為每次 build 重新產生，browser static bundle 無 candidate，且不發布 prebuilt image。
- **Railway isolated RC：**新建 empty `day116-rc`，沒有複製 production service/Variables；canonical PR branch 啟用 Wait for CI、Dockerfile builder、臨時 PostgreSQL reference 與 `/ready` healthcheck。CI 放行後 Postgres/app 均 Online，deployment Active/success，且為 Unexposed service。沒有 chat/model/L1 流量；驗收後整個 RC environment、volume 與 variables 已刪除，production 未變更。
- **Evidence：**redacted 可重現紀錄見 `docs/evidence/day115-116/README.md`。兩個 repos 在 Day116 結束仍為 private；anonymous clone、tag/release 與 public visibility 僅能在 Day117–120 最終 gate 後執行。

---

### Day 117–118 —— public release contract and private RC freeze（completed）

> 主題：先把公開發佈寫成可回滾、fail-safe 的交易，再從獨立 fresh clone 重跑 release gates；Day118 只允許 private draft，不建立 tag、不改 public visibility。

- **Day117 contract：**新增 `docs/RELEASE.md`，以 source-only `v0.1.0` 為唯一發佈型態，明列 canonical/archive repo 角色、private preflight、Day119–120 transaction、rollback 與完成證據。Issue/PR templates 對 security report、secret、prompt、conversation/deployment ID 與 live origin 採 fail-safe 規則；README/CONTRIBUTING 指向同一份程序。版本／license／source-only／template regression tests 共 27 passed，YAML 全部可解析。
- **Day118 fresh clone：**RC commit 從全新 clone 安裝 locked Python/Node 依賴；Python `258 passed,12 deselected`、compile/report CLI、`pip-audit`；frontend npm tree/audit、lint/typecheck、40 tests、production build；actionlint、wheel/sdist、兩個 non-root Docker images 與 zero-key offline demo 全數通過。current/history/artifact/image audits 均無 release-blocking finding。
- **Server-only candidate：**Next server manifest 的 framework `encryptionKey` 以兩次獨立 no-cache build 證明每次重生、source/browser-static 均不存在；值未輸出，且 source-only contract 明確禁止發布 image/build output，因此不是 public source secret。
- **Railway aggregate：**只在 authenticated production console 執行 aggregate report，未開 Variables、未讀／輸出 conversation/deployment ID、未送 chat/model request。Day97 bounded raw 仍為 5，與 Day101 已提交基線完全相同；private manifest 的 4 筆 controlled probes 排除後仍只有 1 筆 eligible benign verdict、跨度 0 日、token coverage 1.0000。readiness 明確 **NOT READY**，L1 維持 shadow-only，不製造流量。
- **Stop point：**Day118 結束時 canonical/archive 仍為 private；只可建立 private draft release，不能建立 tag、publish release、切 public、啟用 L1 enforce 或公布 Railway URL。完整 redacted evidence 見 `docs/evidence/day117-118/README.md`。

---

### Day 119–120 —— backend security closure and public source release（completed）

> 主題：在不讀取 `.env`／Railway Variables、不呼叫模型、不新增 cohort 流量的前提下，關閉最後一輪 backend security／persistence bypass；完成 private release gates 後，再以 fail-safe transaction 公開 source-only `v0.1.0`。

#### Gate persistence、privacy 與 request isolation

- 新增 request-local `SecurityAuditBuffer`；可寫欄位採 scalar allowlist，L2/L3 只保存 verdict、stage、confidence、disposition、tool/audit correlation 等 metadata。prompt、response、tool output、scanner/verifier reason、tainted snippet、provider exception body 永遠不能進 security audit row。
- production dependency 每 request 建新的 registry、ToolAuditor 與 audit buffer；AsyncOpenAI provider client/scanner 只共享 immutable/provider state，DeepSeek client 由 app state 擁有並在 shutdown 關閉。這同時消除跨 request audit state 風險。
- L1 shadow observation 移除 user message 與 classifier reason；exception log 只留 type。Anthropic/L2/L3 Langfuse payload 改為 message count、field names、length、status、verdict 與 usage，不再附 message/tool/verifier prompt 原文。

#### L2、retrieve 與 HITL bypass closure

- Gate 2b audit 後無條件以 sanitized content 覆寫 loop local output；observer、下一輪 model context 與 `tool_calls` 因此只看得到剝除／拒絕後內容。狀態拆為 `l2_sanitized` 與 `l2_blocked`，scanner reason 不回填給 model。
- production request registry 使用真 sessionmaker 註冊 DB-backed `retrieve`；dispatcher 透過 request-local ContextVar 綁真實 tool-use ID，Gate 2a 不再寫空 correlation ID。
- approve path 在已 commit 的 exactly-once fence 後，以 checked execution 讓真 handler error 正確進 failed terminal；成功輸出先過 L2，再送 resume／DB。resumed final reply 共用 normal run 的 L3 fail-closed path，補上原先 approval 可繞過 L2/L3 的缺口。
- streaming rule block、late leak 與 verifier error 在 terminal event 送出前先 commit content-free L3 audit（DB available 時）；transcript 與敏感 delta 仍不持久化，audit persistence error 也不得釋放 blocked content。

#### Private gates 與停止點

- 新增回歸覆蓋 Gate2a real ID、Gate2b model/observer/DB sanitization、request isolation、shared audit sink、scalar audit allowlist、stream terminal audit、HITL L2、resume L3 與 masked tool exception。完整 offline Python suite為 **269 passed,12 deselected**；compileall、report CLI、public docs/release tests、`git diff --check` 全過。
- frontend lint/typecheck/40 tests、Node24 Docker build、network-none clean-source production build全過；Next config 明確固定 Turbopack package root，消除 parent lockfile 導致的非決定性 workspace 推斷。
- npm audit 與 pip-audit 均 0 known vulnerability；actionlint、兩個 Docker check/build/non-root runtime、wheel/sdist custom audit + Gitleaks、backend first-party 與 frontend browser-static audit均通過。Next server-only framework `encryptionKey` candidate 仍只在不可發布的 server bundle；兩次獨立 build 為非空且不同，source/browser-static 均不存在，source-only release boundary不變。
- **Railway canonical-source closure：**backend 與 frontend 各自只把 Source Repo 從 frozen private archive 改為 canonical private repo；`main`、Wait for CI 與其他 service 設定不變，Variables 未開啟。兩個 deployment 都從 exact RC commit `489193b` 到達 Active / successful；backend container 內只連 `127.0.0.1` 的 `/health`、`/ready` 均為 `ok`，近期 runtime view 無 error/exception/traceback/fatal/panic。未輸出 origin、deployment/service ID 或 log body。
- **最終 L1 aggregate：**部署驗收沒有送 chat/model/ingestion/synthetic request；Day97 bounded raw 仍為 5，與既有基線完全相同。套用 private manifest 的 4 筆 controlled-probe exclusions 後仍為 eligible/valid 1、benign 1、missing ID 0、跨度 0 日、attempt/readiness token coverage `1.0000`，因此 **NOT READY**、L1 shadow-only 不變。
- **Public release closure（2026-08-09）：**publication commit 經 private PR 與 merge 後 `main` 的六項 CI 全綠；annotated `v0.1.0` tag 與無 asset GitHub Release 完成。canonical repo 已 public，frozen audit archive 仍 private + archived；private vulnerability reporting 已啟用，active `Protect main` ruleset 禁止 deletion／non-fast-forward 並 strict require 六項 CI context。
- **Anonymous verification：**停用 credential helper 後仍可 clone `v0.1.0`；tag 精確解析至 tested commit，公開 tree 只含 `.env.example`。current/history custom audit 與 6-commit Gitleaks 均 CLEAN；Python 271 passed／12 deselected、compile/report CLI、pip-audit，Linux/AMD64 Node24.18/npm11.16 的 npm audit/lint/typecheck/40 tests/network-none build 全過，兩個 registry audit 均為 0 known vulnerability。
- **Final L1 aggregate：**production raw 仍為 5，代表沒有新增 release traffic；扣除既知 4 筆 controlled probes 後仍為自然 eligible/valid benign 1、failure 0、readiness token coverage 1.0000。500 筆與 30 日門檻均未達，明確 **NOT READY** 並保持 shadow-only。完整 final redacted evidence 見 `docs/evidence/v0.1.0/README.md`；公開 release 不含 Railway URL、binary asset、image 或 hosted demo link。

---

## 附錄 A:參考資源

### 必讀
- [Anthropic — Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
- [OWASP Top 10 for LLM Applications](https://owasp.org/www-project-top-10-for-large-language-model-applications/)
- [FastAPI 官方文件](https://fastapi.tiangolo.com/)

### 紅隊與安全
- Simon Willison's blog(prompt injection 經典文章)
- Anthropic safety research 系列
- DEFCON AI Village 過往 talks

### 工具與框架
- [Langfuse 文件](https://langfuse.com/docs)
- [pgvector GitHub](https://github.com/pgvector/pgvector)
- [uv 文件](https://docs.astral.sh/uv/)

---

## 附錄 B:術語表

| 術語 | 解釋 |
|---|---|
| Agent loop | LLM 接收輸入 → 決定下一步(回覆 / 呼叫工具)→ 執行 → 把結果餵回 LLM → 直到完成的循環 |
| Tool use | LLM 透過結構化輸出觸發外部函數呼叫的能力 |
| Prompt injection | 透過操控 LLM 輸入(直接或間接)讓它違反原本指令的攻擊 |
| Indirect prompt injection | 攻擊載荷不在使用者輸入裡,而在 LLM 讀取的文件、網頁、檔案中 |
| RAG | Retrieval-Augmented Generation,先檢索相關資料再讓 LLM 生成答案 |
| Human-in-the-loop | 敏感決策需要真人介入確認的設計模式 |
| Red teaming | 主動模擬攻擊以發現系統漏洞的安全測試方法 |
| Capability-based security | 透過明確的權限 token / scope 控制能力,而非身分授權 |

---

**文件結束**

> 這份文件是「活文件」,建議放在你的專案 repo 的 `docs/PROJECT_PLAN.md`,
> 每個 Week 結束花 10 分鐘更新進度、決策、遇到的問題。
> 4 個月後這份文件本身就是面試時最好的「專案敘事素材」。
