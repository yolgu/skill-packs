# Tree Schema

A core document of grill-with-tree, read on every turn. It holds the tree document's format, the statuses and how a recorded decision propagates, the labels, and the scripts.

## Contents

- Tree document
- Split files
- Step 3: Record and propagate
- Step 7: Update the interview state
- Labels and terms
- Example
- Scripts

## Tree document

Keep the tree where the user says; otherwise in the environment's designated output directory, or at `outputs/<topic>-decision-tree.md` in the project.

```markdown
# <Topic> decision tree

## Topic
...

## Constraints
- No launch target date is set (launch target date decision B.1)

## Interview state
- Position: B
- Last question: B.2
- Interview promises: in this interview, explain with lists instead of tables
- Loaded domain skills: code-principles

## Verified facts
- F1. ... (date, source)

## Decision tree
- A [settled] ...
  Tier: core
  ...
- B [settled] ...
  Tier: general
  - B.1 [settled] Launch target date
    ...
  - B.2 [open] ...

## Session log
- 2026-10-30: ...
```

- A node is a nested list item `- <ID> [<status>] <short title>`, and nesting sets its depth. Lines without an ID belong to the node above and add no depth.
- A node is one decision that can be answered, settled, or reconsidered on its own; its title and text together make clear what it decides. Put a new node under the decision it refines, not under the one answered last. Related subject matter alone makes neither a parent nor a prerequisite.
- Write the text under a node naturally, at the length needed to keep its open question, its decision, and the context. Field names are optional, except `Prerequisite`, which is written only when the prerequisite is a decision in the tree; the parent is shown by position and is never written as a prerequisite.
- Top-level axes take letters (`A`, `B`), deeper levels take numbers (`B.1`, `B.1.2`). An ID is given when a candidate becomes a node and never changes: do not renumber, and keep the ID when moving a node.
- An axis that only groups decisions still has a decision of its own, such as what the axis covers.
- A top-level axis carries one `Tier` line in its body, saying whether the axis is core or general.
- A line inside a fenced code block is text only: it is never read as a decision, a label, or a link.
- To point to a decision from outside the tree, write its meaning followed by the tree name and ID, such as "the decision not to collect a refund account (reservation deposit tree C.2)", and link the tree name to the file inside documents. Do not use `file#ID` anchors; list items have none.

## Split files

A tree starts as one document, the trunk. A branch moved out of it lives in a split file.

- Split files go in a folder beside the trunk that has the trunk's name, as `<tree name>.<ID>.md`. The tree name is the trunk's file name without its extension.
- The trunk keeps its file name and place, so links to it keep working. Keep titles out of file names; titles change.
- Each fact about a decision lives in one place. The node line holds the ID, status, and title, and the `Prerequisite` line holds prerequisites, whatever the file. A file with a single decision uses the same format.
- The front matter holds three file-level fields only: `root` (the ID of the file's root decision), `description` (one line on what the branch decides), and `parent` (the file holding the parent decision, as a quoted wikilink).
- In the parent file, the moved block is replaced by one link line at the node's position: `- [[<tree name>.<ID>]]`.
- Read the map in two layers: the file map from the front matter only, and the decision map from the node lines and `Prerequisite` lines of every file (`map`).

```text
outputs/
├─ payment-flow-decision-tree.md            trunk: Constraints, Interview state, remaining axes, link lines
└─ payment-flow-decision-tree/
   ├─ payment-flow-decision-tree.B.md       root: B
   └─ payment-flow-decision-tree.B.2.md     root: B.2, parent: "[[payment-flow-decision-tree.B]]"
```

<example>
The trunk, `payment-flow-decision-tree.md`:

```markdown
## Decision tree

- A [settled] Payment methods
  ...

- [[payment-flow-decision-tree.B]]
```

The split file, `payment-flow-decision-tree/payment-flow-decision-tree.B.md`:

```markdown
---
root: B
description: decides who approves a refund and in what order it is processed
parent: "[[payment-flow-decision-tree]]"
---

- B [settled] Refunds
  ...

  - B.1 [settled] Who approves a refund
    ...

  - B.2 [open] Order of processing a partial refund
    Prerequisite: B.1 Who approves a refund
    ...
```
</example>

## Step 3: Record and propagate

- Use four statuses: `open`, `blocked`, `settled`, `withdrawn`.
  - `blocked` holds only while a decision named on a `Prerequisite` line is not settled; switch to `open` once all of them are. A prerequisite that applies only under a condition is written with its condition in the body and does not block. A missing fact does not block; find it yourself.
  - A decision asked and answered "no" is settled with `rejected` and its reason. `withdrawn` is for a decision whose premise disappeared; keep the reason.
  - A decision moved out of this scope to later work is settled, with where it went.
- Only withdrawal propagates, and only downward: withdraw the descendants of a withdrawn parent with `Withdrawn with parent`, and move a descendant that is still needed under its proper parent with `Moved`.
- When a decision changes:
  1. Keep the old decision in its node: write the new one on top and put a `Superseded` line before the old one.
  2. Find what rests on it: run `impact <ID>`, which covers `Prerequisite` lines, mentions (in other decisions, `Constraints`, and `Interview state`), and children, and also check tables and prose that describe it without the ID.
  3. Reopen decisions whose premise actually changed, fix only the wording where only the wording is stale, and leave the rest. Report reopened decisions in one line before the next question.
- When a decision is made, handle the decisions that point to it the same way and switch the ones it unblocks to `open`. When it rules out candidates elsewhere ("no target date", "excluded from this scope", "no subagents"), add one line to `Constraints`: the constraint in one sentence, then in parentheses the decision it comes from, ending with its ID. Do not restate the decision's content there, because a second copy has to be found and corrected every time the decision changes. Then search the whole tree once by its topic words for decisions it contradicts, and check every later recommendation against that list.
- Before creating a node, write in one sentence what it decides and compare it only with its parent and siblings. Do not create it when the parent already decided it (reopen the parent if that must change); merge it into a sibling that decides the same thing; write the boundary into both bodies when they partly overlap. Report the fix in one line.
- Delete a node only when it was created by mistake, such as a duplicate, has no children, nothing points to it (`impact`), and holds no decision record. Note the deletion in `Session log`.
- Edit in place. Create the document once, read the affected nodes and their boundaries before editing (`show <ID>` prints one node), change only the affected text and statuses, and never regenerate the document or a subtree or rebuild it from memory. When one reply changes several places, apply them together with `tree_edit.py` so that all of them land or none do.

## Step 7: Update the interview state

Overwrite the `Interview state` section on every reply. It holds `Position`, `Last question`, `Interview promises`, and `Loaded domain skills`. Do not list open decisions or waiting questions there; statuses and `Recommendation` lines already hold them. Add dated lines to `Session log` at the bottom in time order.

## Labels and terms

Write these labels exactly; people read them and the script looks for them. Dates are `YYYY-MM-DD`. The steps name a label; its format is written only here.

| Concept | Label |
|---|---|
| prerequisite | `Prerequisite: <ID> <title>` |
| tier | `Tier: core` or `Tier: general` |
| superseded | `Superseded (<date>): <reason>` |
| derived | `Derived (<date>): from <decision>` |
| user decision | `User decision (<date>):`, or with how it was decided, `User decision (<date>, as recommended):` |
| model interpretation | `Model interpretation (unconfirmed):` |
| confirmed interpretation | `Confirmed interpretation (<date>):` |
| recommendation | `Recommendation (<date>):` |
| adopt / reject | `adopted` / `rejected` |
| moved | `Moved (<date>): <old parent> → <new parent>` |
| withdrawn with parent | `Withdrawn with parent (<date>)` |
| rule exception | `Rule exception: <rule>, <why>` |
| unverified | `unverified` |

- Write statuses in English as they are.
- A group of decisions is an axis. A perspective is only the view used to find axes at the start.
- Prune means only removing nonsensical candidates before anything is recorded.
- `withdrawn` means only a decision whose premise disappeared.

## Example

This shows the shape of nodes, not their content.

<example>
```markdown
- B [settled] No-shows
  Tier: general
  User decision (2026-11-04): this axis covers when a reservation counts as a no-show.

  - B.2 [open] Time at which a no-show is judged

- C [settled] Refunds
  Tier: core
  User decision (2026-11-04): this axis covers how and on what conditions a deposit is returned.

  - C.1 [settled] Refund method
    User decision (2026-11-05, as the revised recommendation): return it to the original payment method.
    Superseded (2026-11-05): guests who do not use points kept complaining.
    User decision (2026-11-04, as recommended): return it as store points.

  - C.2 [settled] Refund account entry screen
    Derived (2026-11-05): from the refund method decision. The deposit goes back to the original payment method, so no account is collected and the screen is not built.

  - C.3 [blocked] Refund rate for a same-day cancellation
    Prerequisite: B.2 Time at which a no-show is judged
    Recommendation (2026-11-05): a full refund up to three hours before the reservation, half after that.
```
</example>

## Scripts

`scripts/decision_tree.py` in this skill's directory reads a tree, including its split files, and never changes it. Run `python3 <this skill's directory>/scripts/decision_tree.py <command> <tree file>`, and add `--json` for structured output.

- Before presenting a question, run `next`; `--from <ID>` starts from a decision you name.
- To read one decision, run `show <tree file> <ID>`. It prints where the node is, the line down from its axis, its own text, and the labels of its children. Use it instead of printing a range of the document: node lines are long, and a range easily runs past the node.
- Every edit to the tree, at whichever step it is made, is followed by `check`. Fix every error, and fix warnings only on lines you wrote or touched.
  - Errors, with exit code 1, are structural: duplicate IDs, unknown statuses, an unknown `Tier` value, a `Prerequisite` line without an ID or pointing to a missing decision, an undecided decision that waits on a withdrawn one, prerequisite cycles, statuses that disagree with `Prerequisite` lines, a code block that is never closed, a link to a split file that does not exist, and broken split-file front matter.
  - Warnings flag label formats, and a constraint whose decision is missing or withdrawn. Older trees may carry older label styles.
- When a decision changes, and before deleting a node, run `impact <tree file> <ID>`.
- When an axis closes, run `map` for the counts; it also lists waiting questions and unconfirmed interpretations.

`scripts/tree_edit.py` is the one script that writes. It applies the edits of one reply to one tree file, all of them or none, and then runs the same checks as `check`:

```
python3 <this skill's directory>/scripts/tree_edit.py <tree file> <edits file> --backup-dir <temporary folder>
```

- The edits file is a JSON list. Each item is `{"replace": "<text>", "with": "<text>"}`, `{"after": "<text>", "add": "<text>"}`, or `{"record": "<line>"}`; the last adds a line at the end of `Session log`. Edits apply in order, each to the result of the one before.
- A text to replace or to insert after has to occur exactly once in the file, so copy enough of its line to make it unique. When any edit does not fit, nothing is written and the message names the edit.
- `--backup-dir` copies the file as it was into that folder first. Keep the edits file and the backups in a temporary folder, not beside the tree.
- Exit code 0 means applied with no errors, 1 applied but `check` found errors, 2 nothing written.
- A single small change can still be made directly with your file-editing tool.
