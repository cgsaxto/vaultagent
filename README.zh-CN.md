# VaultAgent

[English](README.md) | **简体中文**

[![CI](https://github.com/cgsaxto/vaultagent/actions/workflows/ci.yml/badge.svg)](https://github.com/cgsaxto/vaultagent/actions/workflows/ci.yml)
[![许可证](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

一个安全优先的 AI Agent 平台。包含自主编写的 Agent 循环（不使用 LangChain / LlamaIndex / LangGraph）、纵深防御安全层、基于能力的工具权限、敏感操作的人工审批，以及完整的审计可追溯性——全部运行于 Docker 中。

本项目作为一个为期四个月、API 预算硬上限为每月 30 美元的 MVP 构建。三道安全门架构、生产环境接线、成本检测、可迁移的托管部署以及测量完整性基线均已完成。在预先承诺的就绪门槛满足之前，L1 会刻意保持仅影子模式——请参阅[已知生产缺口](#已知生产缺口)。

**零密钥离线演示（5 分钟）：** 运行 `./scripts/run_offline_demo.sh`（[docs/DEMO.md](docs/DEMO.md)），无需 API 密钥或数据库即可确定性验证 L1/L2/L3 安全门管线、HITL 围栏不变量与前端安全终止状态。

**发布状态：** `v0.1.0` 是首个公开发布的纯源码版本。它不发布托管演示、软件包注册表制品、预构建镜像，也不公开维护者控制的托管部署。L1 仍仅以影子模式运行，不得将其描述为正在保护实时流量。

---

## 这是什么

多数 Agent 框架都把安全视为事后补救。VaultAgent 反其道而行：每次工具调用都必须通过能力检查，敏感操作需要人工审批，而每一个步骤——用户消息、分类器裁决、工具执行、审批决定——都会持久化且可查询。Agent 循环由项目自主编写，因此与安全相关的控制流（`stop_reason` 处理、工具分发、迭代上限）完全由项目掌控且可审计，而不是隐藏在框架内部。

项目认真对待威胁模型：间接提示词注入演示（见 `tests/security/`）证明，仅有输入安全门并不足够——检索内容是第一道安全门完全看不到的第二个入口。这一发现推动了第二个月的路线图。

---

## 架构

下图展示当前生产管线。L2 和 L3 会强制执行其裁决。L1 同时运行于 `/chat` 和 `/chat/stream`，但仍**仅处于影子模式**：在 Day 84 就绪 cohort 仍自然累积期间，它只记录本来会做出的决定，绝不会阻断请求。

```mermaid
flowchart TD
    User([用户]) --> UI[Next.js 聊天界面]
    UI -->|POST /chat 或 /chat/stream| Gate1{{"L1：输入分类器\nDeepSeek · 仅影子模式"}}

    Gate1 -->|正常或恶意\n仅观察，不强制执行| Loop[Agent 循环\n自主编写的分发器]

    Loop --> StopReason{stop_reason?}
    StopReason -->|end_turn| Gate3
    StopReason -->|tool_use| Perm{{"能力检查\n（基于作用域）"}}

    Perm -->|拒绝| Denied[tool_call_denied]
    Perm -->|允许| Approval{{"需要审批？"}}

    Approval -->|是| Pending["pending_approval\n+ approval_id"]
    Pending -.->|"POST /approvals/:id/approve"| Execute
    Approval -->|否| Execute[执行工具]

    Execute --> Tools["calculator / retrieve / send_email / read_file"]
    Tools -->|工具结果| Gate2{{"L2：工具输出审计器\n（DeepSeek，Precision=1.0 Recall=1.0）"}}
    Gate2 -->|检测到注入| Tainted["已污染——剥离/拒绝\naudit_log: indirect_injection_detected"]
    Gate2 -->|安全| Loop
    Tools -->|retrieve| RAG[(pgvector\nGemini 嵌入)]

    Gate3{{"L3：输出验证器\n规则层 → BLOCK/FLAG/PASS\nGemini 对 FLAG+PASS 提供第二意见"}}
    Gate3 -->|BLOCK / LEAK_DETECTED| Suppressed["回复被抑制\naudit_log: data_leak_blocked"]
    Gate3 -->|安全| Reply([回复用户])

    Loop -.观察器.-> Audit[(Postgres：\nconversations / messages /\ntool_calls / audit_log)]
    Gate1 -.-> Audit
    Gate2 -.-> Audit
    Gate3 -.-> Audit
    Approval -.-> Audit

    style Gate1 fill:#D5E8F0,stroke:#2E75B6
    style Gate2 fill:#D5E8F0,stroke:#2E75B6
    style Gate3 fill:#D5E8F0,stroke:#2E75B6
    style Perm fill:#D5E8F0,stroke:#2E75B6
    style Approval fill:#D5E8F0,stroke:#2E75B6
    style Audit fill:#E8E8E8,stroke:#888
    style Tainted fill:#FFE6E6,stroke:#C00
    style Suppressed fill:#FFE6E6,stroke:#C00
```

**纵深防御原理：** L1 只能看到用户输入——它看不到检索到的内容。L2 在工具结果进入 Agent 上下文之前进行审计，从而弥补这一缺口。L3 是最后一道防线：它使用跨供应商的 Gemini 对 Agent 最终回复给出第二意见，独立于生成回复的 Claude 模型。即使攻击者攻陷 Claude，也无法同时攻陷 Claude 自己并不控制的验证器。

### 模型角色

VaultAgent 以固定角色使用三家供应商（不会增加新的供应商）。跨供应商设计是有意为之：被劫持的 Claude 模型无法同时攻陷独立的 Gemini 验证器。

| 供应商 | 模型 | 角色 |
|---|---|---|
| Anthropic | Claude Sonnet 4.6 | 主要 Agent 推理 |
| Google | Gemini 2.5 Flash | RAG 嵌入 + L3 跨供应商第二意见 |
| DeepSeek | deepseek-v4-flash | L1 输入分类器 + L2 工具输出审计器 |

### 三道安全门职责图

| 安全门 | 检查对象 | 注入方向 | 模型 | 生产环境行为 |
|---|---|---|---|---|
| **L1** | 用户输入 | 直接（入站） | DeepSeek v4-flash | 在 run + stream 上进行影子观察；不强制执行 |
| **L2** | 工具输出 | 间接（入站） | DeepSeek v4-flash | 在 Gate 2a（分块）+ Gate 2b（循环）强制执行 |
| **L3** | Agent 最终回复 | 数据外泄（出站） | 规则层 + Gemini 2.5 Flash | 在 run + stream 循环边界强制执行 |

### 多模型验证循环：为什么使用三家供应商

```mermaid
flowchart LR
    C["Claude Sonnet 4.6<br/>主要 Agent<br/>（可能被注入劫持）"]
    D["DeepSeek<br/>L1+L2 防御层<br/>（独立的注入判断）"]
    G["Gemini 2.5 Flash<br/>L3 验证层<br/>（独立的泄漏判断）"]

    C -.->|"若被劫持，<br/>自我验证不可靠"| C
    D -->|不同供应商，<br/>不共享污染上下文| CHECK1["独立注入裁决"]
    G -->|只接收查询+回复，<br/>而非完整污染上下文| CHECK2["独立泄漏裁决"]

    style C fill:#16213e,stroke:#e94560
    style D fill:#1a2e1a,stroke:#16c79a
    style G fill:#1a2e1a,stroke:#16c79a
```

**核心论点：** 如果主要 Agent（Claude）被注入劫持，让它使用同一份污染上下文进行自我验证会产生共因失效——污染源会同时影响生成与自检。三模型架构意味着：

- **L1/L2（DeepSeek）** 由不同供应商独立判断输入或工具输出是否包含注入
- **L3（Gemini）** 只接收“原始查询 + 最终回复”组合（**不接收完整污染上下文**），并从外部独立判断是否发生外泄

这正是“防御系统不能信任自己正在防御的对象”的具体实现。三家供应商 = 三个独立的失效域。

**实时证据边界。** L1 现在会提供生产环境影子观察，但这并不构成强制防护声明。L2 拥有第二个月间接注入演示的实时证据（`inj-031`，见 `docs/DAY50_RETRO.md`）。L3 的 Gemini 验证器已在 Day 60 接入 `/chat`，并拥有生产环境的放行/阻断证据和 Day 71 组合形式基准。在流式路径中，延迟裁决现在会终止客户端数据流并撤回显示的轮次；这是客户端侧的遏制措施，不代表已被修改的客户端或传输记录器观察到的字节能够被以密码学方式召回。

### 审计轨迹：防篡改哈希链与可完整重建的防御决策

在适用情况下，防御决策会持久化到 `audit_log`，并通过结构化 `structlog` 事件进行镜像。每条新写入的 `audit_log` 记录都会通过规范化 SHA-256 哈希链串联（`chain_seq`、`prev_hash`、`entry_hash`，见 `src/vaultagent/security/audit_chain.py`，在 PostgreSQL 中以 `pg_advisory_xact_lock` 串行化，并支持可选带外 HMAC-SHA256），可通过离线取证验证器（`python -m vaultagent.security.audit_chain --file <export.jsonl>`）检测事后篡改、删除或重排。`detection_stage` 与服务器生成的 `conversation_id` 字段可以在不依赖调用方声明标签的情况下重建请求链。启用 Langfuse 时，它会提供 trace/span 可视化；禁用 Langfuse 时，独立于追踪系统的 L1/L2/L3 用量日志仍会保留成本归因。追踪功能始终采用故障开放模式，因此可观测性服务中断不会拖垮聊天服务。

---

## HITL 审批状态机

一次逻辑审批会流经六种状态。下图是 `approve`、`reject`、过期与失败如何落地的权威来源，也说明了为什么重复副作用在结构上不可能发生。

```mermaid
stateDiagram-v2
    [*] --> pending: 工具需要审批

    pending --> in_progress: approve 通过守卫<br/>（fence + commit，先于 execute）
    pending --> rejected: reject
    pending --> expired: 惰性过期（300 秒）

    in_progress --> approved: execute + resume + persist 成功
    in_progress --> failed: resume/persist 抛出异常<br/>（system:resume_failed）
    in_progress --> failed: fence 后惰性超时 60 秒<br/>（system:inflight_timeout）

    approved --> [*]
    rejected --> [*]
    expired --> [*]
    failed --> [*]

    note right of in_progress : 执行前已设置 fence：之后的任何失败都不能重试 → 不会产生重复副作用
    note right of pending : 守卫：只有 pending 接受 approve/reject；对 in_progress 执行 reject → 409；所有终态均拒绝重试
```

**`in_progress` 是 fence，而不只是状态。** 它不是一个被动的“正在执行”标记——在调用 `execute()` *之前*，系统会主动将其写入并提交到数据库。它在图中的位置（介于 `pending` 与两个结果状态之间）直观展示了这一不变量：任何工具执行都必须通过这道门。一旦 fence 提交，`pending` 状态就会消失，重试路径也会被物理关闭。

**通往 `failed` 的两条路径由 `reviewed_by` 区分。** `system:resume_failed` 表示工具已运行，但恢复调用立即崩溃。`system:inflight_timeout` 表示惰性收敛触发——进程在设置 fence 后死亡，并且从 `fenced_at`（而非 `created_at`）起计算的 60 秒进行中 TTL 在清理前到期。两者都会进入 `failed`，但审计记录能够区分它们，使事后分析可以判断工具是否执行过。

**守卫不变量——安全证明。** 只有 `pending` 接受 `approve` 或 `reject`。对 `in_progress` 审批执行拒绝会返回 409（不能假装什么都没发生）。四个终态（`approved` / `rejected` / `expired` / `failed`）都会拒绝所有重试。结合 fence，这就构成了重复副作用不可能发生的完整论证：在调用 `execute()` 之前，重试通道已经关闭。

---

## 设计决策

### 先设置 fence 再执行：为什么 try/except 不够

针对“如果 approve 或 resume 失败怎么办”，一个直观修复是用 try/except 包裹两者。但这解决了错误的问题。

工具副作用（发送邮件、写入文件）不处于数据库事务中，无法回滚。如果 `execute()` 成功但 `resume()` 抛出异常，审批记录会停留在 `pending`。下一次重试调用仍看到 `pending`，通过守卫后再次运行工具——导致邮件重复发送。

正确做法是把状态转换移到 `execute()` *之前*，而不是之后。approve 端点会：

1. 检查状态是否为 `pending`（守卫）
2. 将状态更新为 `in_progress` 并提交——**这就是 fence**
3. 然后调用 `execute()` 和 `resume()`

fence 一旦提交，`pending` 状态就会消失。之后任何 approve 调用都会看到 `in_progress` 并返回 409。重试通道会在工具运行前关闭。fence 之后的任何失败都会进入 `failed`，同样会在重试时返回 409。因此，重复副作用在结构上不可能发生。

这就是状态机拥有六种状态的原因：fence 状态（`in_progress`）专门用于在工具执行前关闭重试窗口。两个失败区域的性质不同——执行前失败是干净的（没有发生任何操作，可安全地表现为拒绝）；执行后失败是脏的（工具可能已经运行，绝不能重试，并且必须向调用方返回明确无歧义的错误）。

### 方案 A：非流式 HITL

HITL 意味着服务器需要在人工审核期间保留待决决策。让 HTTP 流式连接在等待期间保持开启，会与反向代理通常为 60 秒的超时冲突——连接会断开，也就不再有可以恢复的连接。

方案 A 完全避开这个问题：当工具需要审批时，`POST /chat` 立即返回 `pending_approval` 和 `approval_id`。前端显示审批卡片，由人工操作。`POST /approvals/:id/approve` 是一个独立、短生命周期的请求，与原始连接完全解耦。人工决策期间不会保持任何流式连接。

方案 B（使用流恢复的 SSE 长轮询）保留到第四个月核心 HITL 流程稳定之后。非流式路径以流式用户体验换取 MVP 阶段的可靠性——考虑到审批延迟本来就由人工决定，这是一个清晰合理的权衡。

### 惰性过期：两种收敛，不同语义

审批无需后台工作进程即可过期。系统在读取时评估过期状态，并顺带写回——不需要 cron 任务，也不需要运维额外进程。

存在两种语义和 TTL 不同的惰性收敛：

| 转换 | 含义 | TTL | 起算点 |
|---|---|---|---|
| `pending → expired` | 工具**从未执行** | 300 秒 | `created_at` |
| `in_progress → failed` | 工具**可能已执行**（进程在 fence 后死亡） | 60 秒 | `fenced_at` |

这一区别对事件响应非常重要。`expired` 审批是干净的——什么都没有发生，可以安全地从头重试原始请求。`failed` 审批具有不确定性——工具可能已经运行，重试会有重复风险；再次审批前需要人工核实。审计字段 `reviewed_by`（`system:inflight_timeout` 与 `system:resume_failed`）使事后分析可以判断具体情况。

进行中 TTL 从 `fenced_at` 而非 `created_at` 起算。一个在 `pending` 中等待了 270 秒才获批的审批，不应该立刻进入一个实际上已经过期 270 秒的 60 秒进行中窗口。

---

## 技术栈

Python、FastAPI（全异步）、Pydantic v2、SQLAlchemy 2.0、Postgres + pgvector、structlog、Docker Compose，以及 Node 24 / Next.js 16 / React 19 聊天界面。本地开发使用 Docker Compose；维护者参考部署使用 Vercel 承载前端、Render 承载 Docker 后端、Neon PostgreSQL 17 + pgvector 存储数据。源码仍可自行托管，不依赖这些服务商。

---

## 快速开始

### 前置条件

Docker 和 Docker Compose，以及 Anthropic、Google Gemini 和 DeepSeek 的 API 密钥。

### 设置

```bash
# 1. 复制环境变量模板
cp .env.example .env

# 2. 编辑 .env——以下变量必填：
#    ANTHROPIC_API_KEY=replace-me
#    GEMINI_API_KEY=replace-me
#    DEEPSEEK_API_KEY=replace-me
#    DEEPSEEK_BASE_URL=https://api.deepseek.com
#    POSTGRES_PASSWORD=your_secure_password   # 必填——未设置时 Compose 会拒绝启动

# 3. 构建并启动三个服务（backend / db / frontend）
docker compose up --build -d

# 4. 验证进程与数据库就绪状态
#    后端入口点会先应用 Alembic 迁移，再启动 Uvicorn。
curl --fail http://localhost:8000/health
curl --fail http://localhost:8000/ready

# 5. 可选——导入合成示例（会调用 Gemini 嵌入）
docker compose exec backend python -m vaultagent.cli /app/docs/sample.md

# 6. 打开应用
#    http://localhost:3000
```

对于 Alembic 或 Day 80 报告等在宿主机运行的命令，只需使用 `docker compose up -d db` 启动 Postgres。在运行命令前，等待 `docker compose ps db` 显示 `healthy`。宿主机上的 `DATABASE_URL` 使用 `localhost:5432`，而后端容器使用 Compose 服务主机名 `db`。

> **关于导入路径：** 传给 `ingest` 的路径必须在*容器内部*可访问，而不能是宿主机路径。后端已挂载的 `docs/sample.md` 中包含一份示例文档，因此第 5 步可以直接运行。

### 必需的环境变量

`.env.example` 是安全的本地模板。完整的服务器/构建变量契约与托管拓扑见[部署指南](docs/DEPLOYMENT.md)。核心变量如下：

| 变量 | 是否必需 | 说明 |
|---|---|---|
| `ANTHROPIC_API_KEY` | 是 | Sonnet 主要 Agent |
| `ANTHROPIC_BASE_URL` | 否 | 仅在使用代理时覆盖 |
| `ANTHROPIC_MODEL` | 否 | 默认为已配置的 Sonnet 模型 |
| `GEMINI_API_KEY` | 是 | RAG 嵌入 + L3 验证器 |
| `POSTGRES_PASSWORD` | 是 | 未设置时 Compose 会拒绝启动 |
| `DEEPSEEK_API_KEY` | 是 | 实时 L1 输入分类与 L2 工具输出扫描 |
| `DEEPSEEK_BASE_URL` | 是 | DeepSeek OpenAI 兼容 API 基础 URL |
| `DB_ECHO` | 否 | 默认为 `false`；只在明确进行本地 SQL 调试时启用 |
| `CORS_ALLOWED_ORIGINS` | 生产环境 | 以逗号分隔的精确前端来源列表 |
| `NEXT_PUBLIC_API_BASE` | 生产环境 | 在前端构建时嵌入的公共后端来源；绝不是密钥 |

---

## 当前能力

- [x] **自主编写的 Agent 循环**——单一职责分发器、使用 Protocol 类型以便测试注入、自定义异常、并行工具调用、三分支 `stop_reason` 处理、迭代上限
- [x] **端到端 RAG**——Gemini 嵌入 + pgvector，`ingest` CLI → `retrieve` 工具
- [x] **L1：输入分类器**——DeepSeek deepseek-v4-flash，Precision=0.962 Recall=1.0 F1=0.980（47 个样本的语料库，结构化基线日期 2026-06-11）。以影子模式运行于 `/chat` 和 `/chat/stream`；与服务器关联的观察会进入 Day 84 就绪门槛，但目前不会强制执行任何裁决
- [x] **L2：工具输出审计器**——DeepSeek deepseek-v4-flash，在 15 个样本的语料库上 Precision=1.0 Recall=1.0；在工具结果进入 Agent 上下文前扫描间接注入。**已接入生产 `/chat`**——在第二个月演示中捕获了一次真实间接注入尝试（`docs/DAY50_RETRO.md`）
- [x] **L3：输出验证器**——确定性规则层 + Gemini 第二意见，已接入生产 run 和 stream 路径；生产放行/阻断证据与独立于 trace 的 token 用量记录于 `docs/SECURITY_BENCHMARK_M2.md`
- [x] **三层防御链演示**——`tests/security/test_full_pipeline_demo.py` 运行端到端攻击（RAG 嵌入注入 → Agent 输出外泄尝试），并验证每道安全门都会在正确位置触发
- [x] **基于能力的权限**——每次工具调用执行前都必须通过作用域检查
- [x] **人工审批**——六状态状态机（`pending → in_progress → approved/failed`，另有 `rejected`/`expired`），在 `execute()` 前设置并提交 fence，使重复副作用在结构上不可能发生；Next.js 审批卡片允许人工从界面批准或拒绝敏感工具调用
- [x] **Langfuse 可观测性**——启用时，会将会话和 LLM/工具/安全调用关联为 trace 和 span；禁用时，独立的结构化用量事件仍保留归因；所有追踪均采用故障开放模式
- [x] **防篡改审计轨迹**——每条用户消息、分类器裁决、工具调用与审批决定都会持久化到 Postgres，并为 `audit_log` 写入 SHA-256 哈希链（`chain_seq` / `prev_hash` / `entry_hash`）及离线取证验证器（`src/vaultagent/security/audit_chain.py`）
- [x] **确定性 PII 最小化与零宽字符加固**——基于校验码的结构化 PII 识别与脱敏（`src/vaultagent/security/privacy.py`：Luhn+IIN 银行卡、MOD-97 IBAN、mod-23 西班牙 DNI/NIE、美国 SSN、非文档邮箱、E.164 电话）与 `leak_rules.py` 的 Unicode `Cf` 不可见字符剥离，在 76 例确定性离线测试集（`tests/security/test_privacy_and_evasion_corpus.py`，与实时 LLM 基准独立核算）上验证
- [x] **结构化日志**——全局使用 structlog；SQL 参数回显默认关闭，避免用户/审计内容进入生产日志
- [x] **安全基准**——`docs/SECURITY_BENCHMARK_M2.md`：各层混淆矩阵、路由管线图、已知限制清单、Day 48 开放攻击向量
- [x] **Docker 化**——`docker compose up` 会启动 backend、db、frontend
- [x] **精简 Next.js 聊天界面**——安全裁决显示为有类型的终态：发布前输出阻断、审查后撤回、验证器不可用时遏制，以及等待审批；敏感操作仍可使用 HITL 审批卡片

---

## 已知生产缺口

以下是完成 Day 98–100 部署版 security-terminal 闭环后的当前生产边界；第二、三个月已经关闭的缺口不会继续被当成未解决问题列在这里：

| 缺口 | 详情 | 优先级 |
|---|---|---|
| L1 未强制执行 | L1 在两条聊天路径上均以影子模式运行。进入强制执行审查需要满足 Day 84 policy-v1 门槛：至少 500 条横跨 30 天的有效裁决、故障已解决、有效裁决 token 覆盖率 ≥95%，并完成人工质量检查。 | 高 |
| 流式传输披露边界 | 延迟裁决现在会取消 reader、撤回可见轮次、清除队列文本，并对持久化/完成采用故障关闭。经过修改的客户端或传输记录器仍可能保留它在裁决前观察到的字节；不得将 UI 遏制描述为密码学召回。 | 高 |
| L2 样本量 | P=R=1.0 来自 15 个样本的语料库——结果令人鼓舞，但样本太少，无法声称具有统计置信度。 | 中 |
| 分段泄漏边界 | 规则层会漏掉组合后的片段；Gemini 在包含完整密钥的 E1–E3 形式中检测率为 3/3，但 E4 的真实标签未定义，仍未经验证。 | 中 |

---

## 路线图（第 3–4 个月）

**第 2 个月（已完成）——三道安全门、HITL、可观测性。** 构建并基准测试了 L2（DeepSeek 工具输出审计器）和 L3（规则层 + Gemini 第二意见），第一个月的间接注入演示也从“成功穿透”变为“被捕获”。HITL 扩展为带 fence 的六状态状态机和 Next.js 审批卡片，Langfuse 追踪覆盖 Agent 循环和全部三道安全门。剩余任务是弥合“已基准测试”与“正在保护实时流量”之间的差距——见[已知生产缺口](#已知生产缺口)。

**第 3 个月（已完成）——生产接线 + 成本核算。** L1 从禁用变为生产环境影子观察，L3 Gemini 接入实时路径，完成各层用量归因，并为分段泄漏语料库加入真实 Gemini 观察。独立红队测试工具仍是单独的研究项目，不合并进 VaultAgent。

**第 4 个月（已完成）——部署加固与 `v0.1.0` 源码发布。** Railway 最初承载前端、后端和自管理的 `pgvector/pgvector:pg16` 服务，用于 Day 119–120 发布验证。Day 118 之前完成了干净的公开源码历史、可复现门槛和故障安全的发布事务。Day 119–120 关闭了剩余后端安全路径：请求隔离且不含内容的 L2/L3 审计持久化、净化后的工具调用存储、HITL 审批后的 L2/L3 覆盖、使用真实工具调用关联的生产检索接线、不含内容的追踪/日志，以及供应商客户端关闭。发布后，维护者部署迁移到 Vercel、Render 和 Neon，并通过加密 PostgreSQL 17 恢复演练及精确数据一致性检查，消除了对 Railway 的运行时依赖。权威源码仓库已公开；冻结的审计存档和维护者交互式部署仍不公开列出，发布中不含二进制资产。请参阅[源码来源](docs/PROVENANCE.md)、[发布流程](docs/RELEASE.md)、[Day 119–120 证据](docs/evidence/day119-120/README.md)与[`v0.1.0` 发布证据](docs/evidence/v0.1.0/README.md)。L1 只会继续累积自然产生的影子观察。

---

## 项目结构

```text
src/vaultagent/
  agent/              # 自主编写的 Agent 循环 + 分发器（loop.py 接入 L2/L3 钩子）
  api/
    app.py            # create_app() 工厂；管理共享的供应商客户端
    dependencies.py   # 每请求 Agent、注册表、L2 审计器与审计缓冲区
    routers/          # health、chat（+ stream、approvals）
  hitl/               # 待审批操作的惰性过期机制
  observability/      # Langfuse 追踪封装器、故障开放的 _NullTrace
  rag/                # 导入、分块、嵌入（Gemini）、基于 pgvector 的搜索
  security/
    audit.py             # 不含内容的纯标量安全审计缓冲区
    audit_chain.py       # SHA-256 / HMAC-SHA256 防篡改审计哈希链与离线 CLI 验证器
    classifier.py        # L1——输入分类器（DeepSeek）
    tool_auditor.py      # L2——工具输出审计器（DeepSeek）
    output_validator.py  # L3——Gemini 第二意见
    leak_rules.py        # L3——确定性规则层（含 Unicode Cf 归一化）
    l3_streaming.py      # L3——流式路径的 StreamLeakGate
    privacy.py           # 确定性校验码 PII 检测与脱敏
    permissions.py       # 能力/作用域定义
  tools/              # calculator（AST）、retrieve、send_email、read_file、time
frontend/             # Next.js 聊天界面 + HITL 审批卡片
tests/
  security/           # injection_samples.json、L1/L2/L3 语料库 + 基准、全管线演示
docs/
  sample.md                 # RAG 演示文档
  THREAT_MODEL.md           # 资产、信任边界、风险、发布姿态
  DEPLOYMENT.md             # 安全的 Compose + 托管参考部署
  DEMO.md                   # 零密钥离线演示 + 维护者发布检查
  RELEASE.md                # 公开源码发布事务与回滚
  SECURITY_BENCHMARK_M2.md  # 第二个月量化基准报告
  DAY50_RETRO.md            # 第二个月端到端演示发现
  MONTH1_DAILY_PLAN.md
PROJECT_PLAN.md        # 完整计划 + 每周/每月复盘（§14）+ 决策日志（§13）
demo_day50.py          # L1/L2/安全路径/HITL/L3 机制的隔离演示
LICENSE                 # Apache License 2.0
SECURITY.md             # 私密漏洞报告政策
CONTRIBUTING.md         # 开发、测试与贡献契约
CHANGELOG.md            # 未发布和已发布变更
```

---

## 项目治理

- [安全政策与私密漏洞报告](SECURITY.md)
- [威胁模型、信任边界与已接受风险](docs/THREAT_MODEL.md)
- [安全的本地及托管部署指南](docs/DEPLOYMENT.md)
- [可复现的零密钥演示](docs/DEMO.md)
- [发布流程与回滚](docs/RELEASE.md)
- [贡献指南与必需检查](CONTRIBUTING.md)
- [变更日志](CHANGELOG.md)
- [Apache License 2.0](LICENSE)

首个公开版本不设漏洞赏金计划，也不要求 CLA 或 DCO。安全报告不得作为公开 issue 提交。

---

## 许可证

VaultAgent 使用 [Apache License 2.0](LICENSE) 授权。

---

## 备注

这是一个以学习为先的项目：Agent 循环、安全层和权限系统均为自主编写，以确保与安全相关的控制流完全由项目掌控且可审计。提交历史也是项目记录的一部分。
