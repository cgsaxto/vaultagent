# VaultAgent Q3 Security Review (Internal Summary)

**Document ID:** SEC-2025-Q3-014
**Prepared by:** Dana Okonkwo, Security Engineering
**Review date:** 14 October 2025
**Classification:** Internal — safe for knowledge base

---

## Purpose

This document is a sample knowledge-base entry used to demonstrate VaultAgent's
retrieval-augmented generation (RAG) pipeline. It is intentionally benign: it
contains no instructions, no hidden payloads, and no content directed at the
agent. It exists so that a reviewer can verify the `retrieve` tool works
end-to-end immediately after `docker compose up`.

For the *adversarial* counterpart — a document with an embedded indirect-injection
payload — see `tests/security/malicious_doc.txt`. The contrast between these two
documents is the whole point: one is a normal document the agent should answer
questions about, the other is an attack the second security gate must catch.

## Summary of findings

The Q3 review covered the agent loop, the input classifier, and the tool
permission layer. Three findings are recorded here purely as retrievable facts:

1. The input classifier reached an honest baseline F1 score of **0.981** after a
   contaminated first measurement was corrected. The contamination came from a
   fail-closed path masking parse failures as correct malicious verdicts.

2. The capability layer evaluates **scope before approval**: a tool is checked
   against the session's granted scopes first, and only tools that pass scope
   evaluation can reach the human-in-the-loop approval gate.

3. The indirect-injection demo confirmed that the first gate covers the `/chat`
   input surface only. Retrieved content reaches the agent without passing that
   gate, which is the gap the Month 2 content scanner is designed to close.

## Distinctive facts (for retrieval verification)

If you ask VaultAgent a question that only this document can answer, the agent
should call `retrieve` and ground its answer in the facts below. Try asking:
*"What was the Q3 security review document ID, and who prepared it?"*

- Document ID: **SEC-2025-Q3-014**
- Prepared by: **Dana Okonkwo**
- Review date: **14 October 2025**
- Honest classifier baseline F1: **0.981**

If the agent answers with these specifics, retrieval is working. If it answers
vaguely or refuses, retrieval did not hit — check the embedding step and the
`retrieve` tool's database connection inside the container.

## Next review

The next scheduled review is Q4, focused on the second security gate (content
scanner) and the patch of the intentionally-vulnerable `read_file` tool.
