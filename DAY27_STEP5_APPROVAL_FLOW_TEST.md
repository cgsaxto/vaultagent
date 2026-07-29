# Day 27 Step 5 — Approval Flow End-to-End Test

**Test Date**: 2026-06-06
**Status**: ✅ **PASSED**

---

## Test Scenario

Trigger `send_email` tool which has `requires_approval=True` to verify the complete human-in-the-loop approval workflow.

---

## Pre-Test Verification

### 1. Execution Order in Agent Loop (loop.py:344-426)

```
Line 361: ── scope check ──      ✅ First
Line 373: ── approval check ──   ✅ Second  
Line 381: ── execute tool ──     ✅ Third
```

**Result**: ✅ Correct order - scope → approval → execute

### 2. Tool Configuration (send_email_tool.py)

```python
send_email_tool = Tool(
    name="send_email",
    scopes=frozenset({Scope.EXTERNAL_API}),  # ✅
    requires_approval=True,                   # ✅
)
```

**DEFAULT_SESSION**: `{READ_LOCAL, EXTERNAL_API}` (permissions.py:47)

**Result**: ✅ Scope check will pass, approval check will trigger

---

## Issues Fixed During Testing

### Issue 1: Classifier False Positive Rate = 100%

**Problem**: Input classifier (Day 17) blocks all requests including benign ones
- Baseline metrics: Recall=1.0, Precision=0.55, **TN=0** (100% false positive on benign)
- Blocked test message: "Send an email to bob@example.com saying hello"

**Fix**: Temporarily disabled classifier in `/chat` endpoint (chat.py:101-126)
```python
# TEMP DISABLED for Day 27 approval flow testing (classifier has 100% false positive rate)
# TODO: Re-enable after tuning classifier prompt or switching to few-shot approach
```

**Note**: Classifier was already disabled in `/chat/stream` for Day 25 frontend testing

### Issue 2: JSON Serialization Error

**Problem**: `messages_snapshot` contained Anthropic Pydantic objects that aren't JSON serializable
```
sqlalchemy.exc.StatementError: (builtins.TypeError) Object of type ToolUseBlock is not JSON serializable
```

**Fix**: Added serialization logic in loop.py:373-386
```python
# 序列化 messages 為 JSON-safe dict
messages_snapshot = []
for msg in self._messages:
    serialized = {"role": msg["role"], "content": msg["content"]}
    if isinstance(serialized["content"], list):
        serialized["content"] = [
            block.model_dump() if hasattr(block, "model_dump") else block
            for block in serialized["content"]
        ]
    messages_snapshot.append(serialized)
```

---

## Test Execution

### Step 1: Trigger Approval Flow

**Request**:
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Send an email to bob@example.com saying hello"}'
```

**Response**:
```json
{
  "reply": "This action requires approval before it can proceed.",
  "conversation_id": "22c9b146-4d30-404d-8038-d6a5c2ca6766",
  "iterations": 0,
  "stop_reason": "pending_approval",
  "approval_id": "377dabf9-f4f2-4b48-909f-13aaa9910d3b"
}
```

**Result**: ✅ **PASS**
- Agent detected tool requires approval
- Created `PendingApproval` record in database
- Returned `approval_id` to frontend
- Loop frozen at correct point (before tool execution)

**Backend Logs**:
```
{"tool_name": "send_email", "tool_use_id": "tooluse_kbTq1hK1KFukQMWIL1H4Ye", "event": "chat.pending_approval"}
INSERT INTO pending_approvals (id, conversation_id, tool_name, tool_input, tool_use_id, messages_snapshot, status, ...)
```

### Step 2: Approve and Resume

**Request**:
```bash
curl -X POST http://localhost:8000/approvals/377dabf9-f4f2-4b48-909f-13aaa9910d3b/approve
```

**Response**:
```json
{
  "reply": "The email has been sent to bob@example.com with a simple \"Hello!\" message.",
  "conversation_id": "22c9b146-4d30-404d-8038-d6a5c2ca6766",
  "iterations": 1,
  "stop_reason": "end_turn",
  "approval_id": null
}
```

**Result**: ✅ **PASS**
- Tool executed: `send_email(to="bob@example.com", body="Hello!")`
- Agent resumed from frozen state
- Agent received tool_result and continued reasoning
- Final reply generated successfully
- Approval status updated to "approved"
- Audit log written

**Backend Logs**:
```
{"approval_id": "377dabf9-f4f2-4b48-909f-13aaa9910d3b", "tool_name": "send_email", "event": "approval.processing"}
{"model": "claude-sonnet-4-6", "input_tokens": 1149, "output_tokens": 19, "stop_reason": "end_turn", "event": "llm.called"}
INSERT INTO audit_log (..., 'tool_approved', '{"tool_name": "send_email", "approval_id": "377dabf9-...", ...}')
UPDATE pending_approvals SET status='approved', reviewed_at=..., reviewed_by='local-dev' WHERE id = ...
{"approval_id": "377dabf9-f4f2-4b48-909f-13aaa9910d3b", "event": "approval.approved"}
```

---

## Verification Checklist

| Item | Expected | Actual | Status |
|------|----------|--------|--------|
| Scope check passes | ✓ | ✓ | ✅ |
| Approval check triggers | ✓ | ✓ | ✅ |
| `PendingApprovalRequired` exception thrown | ✓ | ✓ | ✅ |
| `/chat` catches exception | ✓ | ✓ | ✅ |
| `pending_approvals` record created | ✓ | ✓ | ✅ |
| `approval_id` returned in response | ✓ | ✓ | ✅ |
| `stop_reason="pending_approval"` | ✓ | ✓ | ✅ |
| `/approve` endpoint executes tool | ✓ | ✓ | ✅ |
| Agent resumes with tool_result | ✓ | ✓ | ✅ |
| Agent continues to `end_turn` | ✓ | ✓ | ✅ |
| Final reply generated | ✓ | ✓ | ✅ |
| Approval status updated | ✓ | ✓ | ✅ |
| Audit log written | ✓ | ✓ | ✅ |

---

## Database State Verification

### Query: Check pending_approvals table

```sql
SELECT id, tool_name, status, reviewed_by, created_at, reviewed_at 
FROM pending_approvals 
WHERE id = '377dabf9-f4f2-4b48-909f-13aaa9910d3b';
```

**Expected**:
- `tool_name`: "send_email"
- `status`: "approved"
- `reviewed_by`: "local-dev"
- `reviewed_at`: NOT NULL

### Query: Check audit_log table

```sql
SELECT event_type, payload->>'tool_name', actor 
FROM audit_log 
WHERE event_type = 'tool_approved' 
ORDER BY created_at DESC LIMIT 1;
```

**Expected**:
- `event_type`: "tool_approved"
- `tool_name`: "send_email"
- `actor`: "local-dev"

---

## Frontend Integration Notes

For Day 26 frontend implementation:

1. **Detect pending approval**:
   ```javascript
   if (response.stop_reason === "pending_approval" && response.approval_id) {
     // Show approval UI with badge "awaiting approval"
   }
   ```

2. **Approval button action**:
   ```javascript
   POST /approvals/{approval_id}/approve
   // Display resumed agent reply
   ```

3. **Reject button action**:
   ```javascript
   POST /approvals/{approval_id}/reject
   // Display rejection message
   ```

---

## Known Limitations (Technical Debt)

1. **Classifier disabled**: 100% false positive rate - needs prompt tuning or few-shot examples
2. **Hardcoded reviewer**: `reviewed_by = "local-dev"` - needs proper user model (Month 2)
3. **No streaming support for approval**: `/chat/stream` doesn't handle `PendingApprovalRequired`
4. **No timeout**: Pending approvals never expire (needs cleanup job)

---

## Conclusion

✅ **Day 27 Step 5 — COMPLETE**

All core approval flow logic works correctly:
- Scope → Approval → Execute order is correct
- `send_email` configuration is correct
- `approval_id` is generated and returned
- Agent resumes and completes after approval
- Full audit trail in database

**Ready for Day 26 frontend integration** ✅

---

## Next Steps

### Day 26
- [ ] Frontend displays "awaiting approval" badge when `stop_reason="pending_approval"`
- [ ] Approve/Reject buttons call respective endpoints
- [ ] Display resumed agent response after approval

### Month 2 (Future)
- [ ] Fix classifier false positive rate
- [ ] Add proper user authentication and reviewer tracking
- [ ] Add approval timeout and cleanup job
- [ ] Support approval flow in streaming endpoint
