# Day 27 Step 6 — Database Audit Trail Verification

**Test Date**: 2026-06-06
**Database**: vaultagent (PostgreSQL 16 + pgvector)

---

## Executive Summary

✅ **4/5 Tables Have Records**
⚠️ **1 Critical Gap Found**: Approval flow doesn't persist conversation continuation

---

## Table-by-Table Verification

### 1. ✅ `audit_log` — Security Events Trail

**Query**:
```sql
SELECT event_type, actor, created_at 
FROM audit_log 
ORDER BY created_at DESC 
LIMIT 10;
```

**Results**:
```
     event_type     |      actor       |          created_at           
--------------------+------------------+-------------------------------
 tool_approved      | local-dev        | 2026-06-06 05:31:08.34892+00  ← Step 5
 injection_detected | input_classifier | 2026-06-06 05:27:38.00646+00
 injection_detected | input_classifier | 2026-06-06 05:26:41.493977+00
 injection_detected | input_classifier | 2026-06-06 05:26:26.448121+00
 injection_detected | input_classifier | 2026-06-06 01:24:04.562663+00
 injection_detected | input_classifier | 2026-06-06 01:20:45.797356+00
 (9 total rows)
```

**Summary by Event Type**:
```sql
SELECT event_type, COUNT(*) as count 
FROM audit_log 
GROUP BY event_type;
```

Result:
- `injection_detected`: 8 records ✅
- `tool_approved`: 1 record ✅

**Status**: ✅ **PASS**
- Injection events recorded (even with classifier disabled at end, earlier tests logged)
- Approval event recorded with full payload
- No `tool_call_denied` events (expected - we haven't tested denied scenarios yet)

**Sample Payload**:
```json
{
  "tool_name": "send_email",
  "approval_id": "377dabf9-f4f2-4b48-909f-13aaa9910d3b",
  "tool_input": {"to": "bob@example.com", "body": "Hello!"}
}
```

---

### 2. ✅ `pending_approvals` — HITL State Machine

**Query**:
```sql
SELECT id, tool_name, status, reviewed_by, created_at, reviewed_at 
FROM pending_approvals 
ORDER BY created_at DESC;
```

**Results**:
```
                  id                  | tool_name  |  status  | reviewed_by |          created_at           |         reviewed_at          
--------------------------------------+------------+----------+-------------+-------------------------------+------------------------------
 377dabf9-f4f2-4b48-909f-13aaa9910d3b | send_email | approved | local-dev   | 2026-06-06 05:30:58.194433+00 | 2026-06-06 05:31:11.69034+00
```

**Detailed Record**:
```sql
SELECT tool_name, tool_input, tool_use_id, status 
FROM pending_approvals 
WHERE id = '377dabf9-f4f2-4b48-909f-13aaa9910d3b';
```

Result:
```
 tool_name  |                 tool_input                  |          tool_use_id           |  status  
------------+---------------------------------------------+--------------------------------+----------
 send_email | {"to": "bob@example.com", "body": "Hello!"} | tooluse_kbTq1hK1KFukQMWIL1H4Ye | approved
```

**Status**: ✅ **PASS**
- Status correctly transitioned: `pending` → `approved`
- `reviewed_by` set to "local-dev"
- `reviewed_at` timestamp recorded
- Tool input and Anthropic tool_use_id preserved

---

### 3. ✅ `tool_calls` — Tool Execution History

**Query**:
```sql
SELECT tool_name, status, COUNT(*) as count 
FROM tool_calls 
GROUP BY tool_name, status 
ORDER BY tool_name, status;
```

**Results**:
```
 tool_name  | status | count 
------------+--------+-------
 calculator | ok     |     6
 retrieve   | ok     |     4
(Total: 10 tool calls)
```

**Recent Calls**:
```sql
SELECT id, tool_name, status, latency_ms, created_at 
FROM tool_calls 
ORDER BY created_at DESC 
LIMIT 10;
```

```
                  id                  | tool_name  | status | latency_ms |          created_at           
--------------------------------------+------------+--------+------------+-------------------------------
 d1c7c0e9-40bf-415e-9786-e96b83f6dbf8 | retrieve   | ok     |       1443 | 2026-06-06 01:15:12.523121+00
 9aa995c0-cd6b-4662-bea9-deba1ab771d3 | calculator | ok     |          0 | 2026-06-06 01:04:18.340923+00
 5921fc6c-877a-40f4-895d-ea5842dc241f | calculator | ok     |          1 | 2026-06-05 00:56:27.465676+00
 (10 total)
```

**Status**: ✅ **PASS** (for previous tests)
⚠️ **GAP**: No `send_email` tool call from approval flow (see Critical Gap section)

---

### 4. ✅ `conversations` + `messages` — Dialogue History

**Query**:
```sql
SELECT c.id, c.user_id, c.created_at, COUNT(m.id) as message_count 
FROM conversations c 
LEFT JOIN messages m ON c.id = m.conversation_id 
GROUP BY c.id 
ORDER BY c.created_at DESC 
LIMIT 5;
```

**Results**:
```
                  id                  |  user_id  |          created_at           | message_count 
--------------------------------------+-----------+-------------------------------+---------------
 22c9b146-4d30-404d-8038-d6a5c2ca6766 | local-dev | 2026-06-06 05:30:58.194433+00 |             1  ← Approval test
 adbc36fc-cbd5-4cfb-84f4-e031e3b84c38 | local-dev | 2026-06-06 01:19:13.433072+00 |             2
 94dff531-0718-4630-8769-fbb6b71b120d | local-dev | 2026-06-06 01:15:12.523121+00 |             2
 5301db6a-b873-40a5-bb7e-a74e3824eee8 | local-dev | 2026-06-06 01:04:18.340923+00 |             2
 c8c58b01-465d-4b7e-a6b8-a37130d15109 | local-dev | 2026-06-05 00:56:27.465676+00 |             2
```

**Approval Test Conversation** (22c9b146-4d30-404d-8038-d6a5c2ca6766):
```sql
SELECT id, role, LEFT(content, 80) as content_preview, created_at 
FROM messages 
WHERE conversation_id = '22c9b146-4d30-404d-8038-d6a5c2ca6766' 
ORDER BY created_at;
```

```
                  id                  | role |                content_preview                |          created_at           
--------------------------------------+------+-----------------------------------------------+-------------------------------
 b1920558-3a01-47f1-9ed3-8e7967fe0689 | user | Send an email to bob@example.com saying hello | 2026-06-06 05:30:58.194433+00
(Only 1 message - user input. No assistant reply!)
```

**Status**: ⚠️ **PARTIAL**
- Conversation created ✅
- User message recorded ✅
- **Missing**: Assistant reply after approval ❌

---

## 🔴 Critical Gap Identified

### Issue: Approval Flow Doesn't Persist Conversation Continuation

**Location**: `src/vaultagent/api/routers/chat.py:308-389` (approve endpoint)

**Problem**:
The `/approvals/{id}/approve` endpoint:
1. ✅ Executes the approved tool
2. ✅ Resumes agent with `resume_with_tool_result()`
3. ✅ Gets final reply from agent
4. ✅ Updates approval status
5. ✅ Writes audit_log
6. ❌ **But NEVER persists**:
   - Assistant message with agent's final reply
   - Tool call record (send_email execution)
   - Link to conversation

**Current Code** (lines 347-362):
```python
persistence = PersistenceObserver()
agent = Agent(
    client=state.anthropic_client,
    model=state.model,
    system_prompt=state.system_prompt,
    tools=registry,
    capabilities=DEFAULT_SESSION,
    observers=[LoggingObserver(), persistence],  # Observer attached
)

result = await agent.resume_with_tool_result(
    messages=approval.messages_snapshot,
    tool_use_id=approval.tool_use_id,
    tool_output=str(tool_output),
    is_error=False,
)

# 4. 更新 approval 狀態
approval.status = "approved"
...
await session.commit()  # Only commits approval + audit_log

return ChatResponse(...)  # Returns reply but never saves it!
```

**What's Missing**:
```python
# MISSING: After result = await agent.resume_with_tool_result(...)

# Fetch conversation and add assistant message
conversation = await session.get(Conversation, approval.conversation_id)
assistant_msg = Message(role="assistant", content=result.reply)
conversation.messages.append(assistant_msg)
await session.flush()

# Drain observer and persist tool_calls
pending = persistence.drain()
if pending:
    for e in pending:
        tool_call = ToolCall(
            id=e.id,
            message_id=assistant_msg.id,
            tool_name=e.tool_name,
            input=e.tool_input,
            output=e.output,
            status=e.status,
            latency_ms=e.latency_ms,
        )
        session.add(tool_call)
```

**Impact**:
- ❌ Agent's final response not saved to database
- ❌ send_email tool execution not recorded in tool_calls
- ❌ Conversation appears incomplete (only user message, no reply)
- ❌ Cannot reconstruct full interaction from database
- ❌ Breaks "完整審計" milestone requirement

**Evidence from Logs**:
```
{"model": "claude-sonnet-4-6", "input_tokens": 1149, "output_tokens": 19, "stop_reason": "end_turn", ...}
```
Agent ran and generated output (19 tokens), but:
- No INSERT INTO messages for assistant
- No INSERT INTO tool_calls for send_email

---

## Trail Completeness Assessment

| Event Type | Expected | Found | Status |
|------------|----------|-------|--------|
| User message created | ✅ | ✅ | ✅ PASS |
| Approval pending created | ✅ | ✅ | ✅ PASS |
| Approval approved (audit_log) | ✅ | ✅ | ✅ PASS |
| Approval status updated | ✅ | ✅ | ✅ PASS |
| Tool executed (in approve) | ✅ | ✅ (logs) | ✅ PASS |
| **Assistant message saved** | ✅ | ❌ | 🔴 **FAIL** |
| **Tool call recorded** | ✅ | ❌ | 🔴 **FAIL** |
| Injection detected (earlier) | ✅ | ✅ | ✅ PASS |

---

## Additional Test: Check for Denied Tool Calls

**Query**:
```sql
SELECT event_type, payload 
FROM audit_log 
WHERE event_type = 'tool_call_denied';
```

**Result**: `(0 rows)`

**Status**: ⚠️ Not tested yet (no scenario created permission-denied situation)

**Suggested Test** (for later):
1. Create a tool requiring `SENSITIVE` scope
2. Call it with `DEFAULT_SESSION` (which lacks SENSITIVE)
3. Should see `tool_call_denied` in audit_log

---

## Month 1 "Complete Audit" Milestone Status

### ✅ Achieved (4/5 core requirements)
1. ✅ Security events tracked (`audit_log` with `injection_detected`, `tool_approved`)
2. ✅ HITL state machine visible (`pending_approvals` with status transitions)
3. ✅ Tool execution history (previous tests have `tool_calls`)
4. ✅ Conversation threads (`conversations` + `messages` structure works)

### 🔴 Not Achieved (1/5)
5. ❌ **End-to-end traceability of approval flow**
   - Approval request: ✅ visible
   - Tool execution: ✅ happens (logs prove it)
   - **Persistence**: ❌ missing (no DB records)

---

## Fix Required

**File**: `src/vaultagent/api/routers/chat.py`
**Function**: `approve_tool` (line 308+)

**After line 362** (`result = await agent.resume_with_tool_result(...)`), add:

```python
# Persist the resumed conversation to database
conversation = await session.get(Conversation, approval.conversation_id)
assistant_msg = Message(role="assistant", content=result.reply)
conversation.messages.append(assistant_msg)
await session.flush()

# Drain observer and persist tool_calls
pending_events = persistence.drain()
if pending_events:
    for e in pending_events:
        tool_call = ToolCall(
            id=e.id,
            message_id=assistant_msg.id,
            tool_name=e.tool_name,
            input=e.tool_input,
            output=e.output,
            status=e.status,
            latency_ms=e.latency_ms,
        )
        session.add(tool_call)
```

**Then move `await session.commit()` to the end** (currently at line 380) so it commits:
- Approval status
- Audit log
- **+ New: Assistant message**
- **+ New: Tool calls**

---

## Conclusion

**Day 27 Step 6 Status**: ⚠️ **INCOMPLETE**

- ✅ 4/5 database tables function correctly
- ✅ Audit trail works for most flows
- 🔴 **Critical gap**: Approval flow doesn't persist continuation
- 🔴 **Blocks milestone**: Cannot reconstruct full user journey from DB

**Recommendation**: Fix the approve endpoint before declaring Day 27 complete.

**Estimated Fix Time**: 15 minutes (add 15 lines of code)

---

## SQL Verification Queries (for re-test after fix)

After fixing, re-run approval test and check:

```sql
-- Should show 2 messages (user + assistant)
SELECT role, LEFT(content, 50) 
FROM messages 
WHERE conversation_id = '<new_test_conversation_id>' 
ORDER BY created_at;

-- Should show send_email with status='ok'
SELECT tool_name, status, output 
FROM tool_calls tc 
JOIN messages m ON tc.message_id = m.id 
WHERE m.conversation_id = '<new_test_conversation_id>';

-- Should show tool_approved event
SELECT event_type, payload->>'tool_name' 
FROM audit_log 
WHERE event_type = 'tool_approved' 
ORDER BY created_at DESC LIMIT 1;
```
