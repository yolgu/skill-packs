# Brief examples

Two short briefs. They show the shape, not wording to copy: every path, name, and number is made up. The first three items of each brief are goal, done condition, and scope.

## 1. Exploration (context isolation, fresh context, read-only)

```text
Goal: find every place where an order's status is changed, so the parent can add an audit log without missing a path. Why: the parent will edit these call sites next and does not need the raw search output.

Done when: you return a list of call sites as file:line with the function name and the status values written there, plus any place that changes status without going through OrderService.

Scope: read only, under services/order/ and services/payment/. Do not edit, create, or delete files. Do not propose a design for the audit log. Do not spawn your own subagents.

Already known: OrderService.changeStatus at services/order/order_service.py:88 is the intended single entry point. Batch jobs under jobs/ were checked and do not touch status.

Inputs: start from services/order/order_service.py and the callers of changeStatus. Branch: feature/order-audit. Date: 2026-12-08.

Write mode: none. You are a read-only delegate; return everything in your reply.

Expected effort: a handful of searches and about ten file reads. Stop and report if two searches in a row turn up nothing new.

Return (at most 25 lines):
Status: DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED
Summary: number of call sites, and how many bypass OrderService
Evidence: one line per call site as file:line, function, status values
Unverified and assumptions: directories you did not search, anything you inferred instead of reading
Detail path: none
```

## 2. Implementation (one of two independent pieces, write-capable)

```text
Goal: add CSV export to the settlement report endpoint. Why: finance downloads this weekly, and it is one of two independent pieces; the other delegate owns the PDF export.

Done when: GET /reports/settlement?format=csv returns the rows that the JSON response returns, tests/reports/test_settlement_csv.py passes, and lint and type check pass on the files you own.

Scope: you own reports/export/csv_exporter.py (new) and tests/reports/test_settlement_csv.py (new). Do not edit reports/router.py, reports/export/base.py, or pyproject.toml: the parent wires both exporters in after you finish. Another worker is editing reports/export/pdf_exporter.py at the same time; do not touch or revert changes outside your files. Do not spawn your own subagents.

Shared contract (fixed, do not change): class Exporter in reports/export/base.py with export(rows: list[SettlementRow]) -> bytes and content_type: str. Column order follows SettlementRow field order. An empty list returns the header row only.

Inputs: reports/export/base.py, reports/models.py:40-71 (SettlementRow), tests/reports/test_settlement_json.py as the test pattern. Branch: feature/settlement-export. Python 3.13.

Write mode: edit only the two files you own. Run only tests/reports/test_settlement_csv.py, lint, and type check on your files. Do not run the full test suite, install packages, or run git commands that change the index or branches. No pushes, no network writes.

If the contract cannot express something you need, return NEEDS_CONTEXT instead of changing base.py. If you settle a local detail yourself (for example the line ending), record it under assumptions.

Return (at most 25 lines):
Status: DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED
Summary: files created or changed
Evidence: commands run with exit codes, the test count, the key line of output
Unverified and assumptions: what you did not run, defaults you chose and why
Detail path: /tmp/session-1234/settlement-export/csv-report.md (write the long notes there)
```

### What changes when the same piece is sent for review

- Remove the goal's "why", the design intent, and anything about how confident the author is. Send the diff, the requirement text, the contract, the risks to look at, and the tests already run with their results; nothing else.
- Ask a neutral question: "Does this change meet the requirement? List defects with file:line, how to reproduce each, and its severity."
- Write mode becomes none, and a fresh context is required.
- Ask for evidence per finding and for "no material findings" as a valid result, so the reviewer is not pushed to invent one.
