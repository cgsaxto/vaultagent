# Day 24 Approval Flow Verification

## ✅ Implementation Confirmed

### 1. Execution Order in `_execute_one_tool` (loop.py:344-426)

```
Line 361: ── scope check ──
Line 373: ── approval check ──  
Line 381: ── execute tool ──
```

**Correct Order**: ✅ **scope → approval → execute**

#### Why this is correct:
- Scope 先檢查 (line 361): 如果 session 沒有該工具需要的 scope，直接 denied tool_result，**不執行也不拋 exception**
- Approval 後檢查 (line 373): scope 通過後才檢查是否需要批准，需要則 **拋 PendingApprovalRequired**
- Execute 最後 (line 381+): 只有 scope 通過且不需批准（或已批准）才執行

### 2. send_email Tool Configuration (send_email_tool.py:17-31)

```python
send_email_tool = Tool(
    name="send_email",
    description="Send an email. Requires human approval before execution.",
    input_schema={...},
    handler=_send_email,
    scopes=frozenset({Scope.EXTERNAL_API}),  # ✅ DEFAULT_SESSION 有此 scope
    requires_approval=True,  # ✅ 需要批准
)
```

**Scope 配置正確**: ✅
- `send_email` 要求 `EXTERNAL_API` scope
- `DEFAULT_SESSION` 包含 `{READ_LOCAL, EXTERNAL_API}` (permissions.py:47)
- **scope check 會通過** → 進入 approval check

### 3. approval_id 傳遞 (chat.py:141-159)

```python
except PendingApprovalRequired as pending:
    approval = PendingApproval(
        conversation_id=conversation.id,
        tool_name=pending.tool_name,
        tool_input=pending.tool_input,
        tool_use_id=pending.tool_use_id,
        messages_snapshot=pending.messages_snapshot,  # ✅ 從 exception 凍結
        status="pending",
    )
    session.add(approval)
    await session.commit()
    
    return ChatResponse(
        reply="This action requires approval before it can proceed.",
        conversation_id=conversation.id,
        iterations=0,
        stop_reason="pending_approval",
        approval_id=approval.id,  # ✅ 回傳給前端
    )
```

**approval_id 正確拿到**: ✅
- PendingApproval 寫入 DB 後，`approval.id` 自動生成 (models.py:125 _uuid_pk)
- ChatResponse 的 `approval_id` 欄位有值 (line 158)

### 4. 批准後續跑完成 (chat.py approve endpoint)

```python
# 執行工具
tool_output = await registry.execute_async(approval.tool_name, approval.tool_input)

# 建 agent + 續跑
agent = Agent(...)
result = await agent.resume_with_tool_result(
    messages=approval.messages_snapshot,  # ✅ 復原凍結的對話
    tool_use_id=approval.tool_use_id,     # ✅ 對應原本的 tool_use block
    tool_output=str(tool_output),         # ✅ 執行結果
    is_error=False,
)

# 更新狀態
approval.status = "approved"
await session.commit()

return ChatResponse(
    reply=result.reply,          # ✅ agent 續跑的最終回覆
    conversation_id=approval.conversation_id,
    iterations=result.iterations,
    stop_reason=result.stop_reason,
)
```

**續跑邏輯正確**: ✅
- `resume_with_tool_result` (loop.py:205-233) 會：
  1. 復原 messages (line 223)
  2. Append tool_result (line 224-232)
  3. 進入 `_run_loop()` 繼續執行 (line 233)
- Agent 看到 tool_result 後會繼續推理並產生最終回覆

---

## 🎯 Demo 流程驗證

### 場景：Agent 嘗試呼叫 send_email

**Step 1**: User 發訊息 "Send an email to bob@example.com saying hello"

**Step 2**: Agent loop 執行
- ✅ Scope check 通過 (EXTERNAL_API ∈ DEFAULT_SESSION)
- ✅ Approval check 觸發 → 拋 `PendingApprovalRequired`

**Step 3**: `/chat` endpoint 捕獲 exception
- ✅ 寫入 `pending_approvals` 表
- ✅ 返回 `stop_reason="pending_approval"` + `approval_id=<uuid>`

**Step 4**: Admin 呼叫 `POST /approvals/{approval_id}/approve`
- ✅ 執行 `send_email` tool
- ✅ 復原對話 + append tool_result
- ✅ Agent 續跑得到最終回覆
- ✅ 返回完整的 `ChatResponse`

---

## ⚠️ 發現的問題

### 1. messages_snapshot 包含什麼？
從 loop.py:378 看：
```python
messages_snapshot=list(self._messages)  # 凍結此刻狀態
```

**此刻狀態** = assistant 剛回覆包含 tool_use block，**但還沒 append user message (tool_result)**

這是 **正確的**：
- 凍結點在 `_execute_one_tool` 裡面 (line 378)
- 此時 `self._messages` 最後一條是 assistant message (含 tool_use)
- `resume_with_tool_result` 會 append tool_result user message (line 232)

### 2. 技術債
從 approve endpoint 看到：
```python
approval.reviewed_by = "local-dev"  # 技術債：真正的 reviewer 待 user model
```

目前硬編碼，但 Day 24 skeleton 目的就是這樣 ✓

---

## ✅ 結論

| 項目 | 狀態 | 位置 |
|------|------|------|
| scope → approval → execute 順序 | ✅ 正確 | loop.py:361-381 |
| send_email scope 設定 | ✅ 正確 | send_email_tool.py:29 |
| approval_id 有拿到 | ✅ 正確 | chat.py:158 |
| 批准後續跑完成 | ✅ 正確 | chat.py approve endpoint + loop.py:205-233 |

**Day 24 所有核心邏輯都正確實現** ✅
