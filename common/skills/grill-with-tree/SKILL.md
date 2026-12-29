---
name: grill-with-tree
description: Use only when the user directly invokes grill-with-tree, or when continuing an interview that is already running with this skill.
---

# Grill with Tree

Run a decision interview from the first map until the user confirms shared understanding, and keep every decision in a persistent decision tree document. Load the `grilling` skill the way the harness loads skills (where it has no such way, read `../grilling/SKILL.md`) and follow it; this skill sets the question order, the tree, and the stages around the interview.

Conduct and record the interview. Do not carry out the plan being discussed.

## Documents

This file holds the order of a turn, the red flags, and two examples of a reply. The rules live in five documents under `references/`.

- Core documents hold the rules of every turn. Read both in full when this skill loads; step 1 of Each turn says when to read them again.
  - [Tree Schema](references/core/tree-schema.md): the tree document and its split files, statuses, recording and propagation, labels, and the scripts.
  - [Interview Protocol](references/core/interview-protocol.md): domain skills, reading an answer, choosing the question, building and presenting the recommendation, terms, and finishing.
- Plugin documents hold the rules of one stage each. Read one in full when its stage begins, as Stages says.

## Stages

1. Start: draft, widen perspectives, show the map, expand each axis, then decide each candidate. Read [Starting a Tree](references/plugins/starting-a-tree.md) in full whenever you create a new tree.
2. Interview: the turn order below, with its rules in the two core documents.
3. Split and graph: Read [Splitting and Graph View](references/plugins/splitting-and-graph.md) in full when a split signal appears or the user asks to see the tree as a graph.
4. Finish: see Finishing in the [Interview Protocol](references/core/interview-protocol.md).

Read [Subagents](references/plugins/subagents.md) in full before you spawn an agent for the interview, as the start stage does for its perspective strands and for expanding each axis, and when an agent's result arrives. Read a stage reference again each time you enter its stage; compaction can drop it.

## Each turn

Go through these steps in order. Each step names the core document that holds its rules. The labels and fixed phrases in this skill are literal: write them exactly as shown, in English, and write everything else in the user's language.

1. Restore what the turn needs. When resuming, after compaction, or whenever either core document is not in context, do these four in order before replying. A compaction summary drops constraints and promises; the documents and the tree still hold them.
   1. Read both core documents in full.
   2. Read the tree document from the top through the end of `## Interview state`.
   3. Load, as skills, the base skill (`grilling`) and every skill on the `Loaded domain skills` line that is not in context.
   4. Run `map` and `next`, then `show` only the decision `next` names.

   A plugin document is read again only when its stage begins. Domain skills for a new axis or a changed topic: [Interview Protocol](references/core/interview-protocol.md), step 1.
2. Read the answer: [Interview Protocol](references/core/interview-protocol.md).
3. Record and propagate: [Tree Schema](references/core/tree-schema.md).
4. Choose one question: [Interview Protocol](references/core/interview-protocol.md).
5. Build the recommendation: [Interview Protocol](references/core/interview-protocol.md).
6. Present the question: [Interview Protocol](references/core/interview-protocol.md).
7. Update the interview state: [Tree Schema](references/core/tree-schema.md).

The [Interview Protocol](references/core/interview-protocol.md) also says what to do when the frame changes and when an axis closes.

## Red flags

These thoughts come right before the most common mistakes.

| Thought | Instead |
|---|---|
| "These two questions are independent, so I can ask both." | Ask one; the other waits its turn. |
| "Their alternative is as good as mine, so I'll record it." | A question-form reply is not a decision: compare, then ask the same question again. |
| "I answered what they asked, so this turn is done." | Present the same decision question again. |
| "It ends in a question, but it only flags a missing decision; it can wait its turn." | An item raised as a question is asked first. |
| "Settling that one too would treat one answer as permission for another decision." | If the answer leaves it no choice, settle it with `Derived` and report it; if it only narrows the candidates, keep it open. |
| "This turn writes no code, so the domain skills don't apply." | Load them and read the references that own the decision's topic; the recommendations become the code. |
| "A simple, safe option is enough here." | Compare small and fundamental options and recommend the best. |
| "This rule doesn't fit here, so I'll recommend an exception." | First put the strongest option that follows the rule among the candidates and say what it loses. |
| "The parent was settled that way, so the child follows from it." | A parent narrows the candidates and is not a reason. If the child needs an exception because of the parent, present the parent again. |
| "This axis looks unnecessary, so I'll drop it before the map." | Prune only clear nonsense, and report what you pruned once, outside the tree. |
| "I'll ask which axes to keep." | Show the map; the user adds or removes axes whenever they like. |
| "This preference should last, so I'll save it to memory." | Write an `Interview promises` line; use memory only when asked. |
| "The ID search found nothing else, so nothing else is affected." | Search by topic words too, and add a `Constraints` line. |

## Examples

These show the shape of a reply, not its content.

<example>
Recorded: The accepted formats are JPEG, PNG, and HEIC (user decision). Because HEIC is accepted, converting it to JPEG on the server before storing was settled as derived.

[Current node-B.5-Size limit for one photo]

```text
Photo upload                           settled
├─ 4 settled decisions
├─ ▶ Size limit for one photo          open    ← current question
└─ Resuming an interrupted upload      open
```

This decides how large a photo people can upload. If the limit is 10 MB, a 12 MB photo straight from a phone is refused.

What size limit should one uploaded photo have?

Recommendation: 20 MB, and the app shrinks a larger photo to 4,096 px on its long side before uploading.

Reasons:
- High-quality photos from current phones often exceed 10 MB, so a 10 MB limit would often refuse the original.
- Shrinking in the app first means the upload goes through without a failure screen, and the server only checks the size.

What it loses: storage costs more than with a 10 MB limit, and an original longer than 4,096 px on its long side is not kept.

Relation to rules: specializes. Applies "validate at untrusted boundaries" from the code principles as the server's size check.
</example>

When the candidates are code structures, the explanation uses one concrete case and each candidate shows its shape:

<example>
[Current node-B.2-Where the renewal limit is judged]

```text
Loan renewal                              settled
├─ 2 settled decisions
├─ ▶ Where the renewal limit is judged    open    ← current question
└─ Renewal record table                   open
```

A member can renew a book up to two times. When someone who has already renewed twice presses renew again, some code has to refuse. This decides which code that is.

Which code should judge "up to two times"?

Candidates:
- (1) A condition inside the service method: `if (loan.getExtensionCount() >= 2) throw new ExtensionLimitExceededException(loanId);`
- (2) A renewal rule object: `ExtensionPolicy.of(loan.getExtensionCount()).ensureExtendable();`
- (3) A method on the loan object: `Loan.restore(loanId, extensionCount, dueDate).extend(today);`

Recommendation: (2) the renewal rule object.

Reasons:
- Two service methods use the same judgment: the query that decides whether to show the renew button, and the renewal itself. With (1) the same condition is written in two places.
- The judgment needs only the renewal count, so there is no reason yet to restore a whole loan as an object, as (3) does.

What it loses: when a rule arrives that also weighs the due date and the reservation queue, the judgment has to move to (3).
</example>
