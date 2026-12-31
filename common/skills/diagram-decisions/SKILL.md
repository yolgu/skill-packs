---
name: diagram-decisions
description: Draw the diagrams of a decision tree document. Use when asked to draw or update diagrams from a decision tree kept by grill-with-tree, during an interview or after it.
---

# Diagram Decisions

Draw what a decision tree has decided, so that a reader can see two things the tree's text hides: decisions that cannot both hold, and a design whose structure is itself a problem. The diagrams show the thing being decided (its states, calls, modules, and data), not the tree. Showing the tree as a graph belongs to grill-with-tree.

You draw from the tree and the code, not from the conversation. Whoever runs the interview recommended many of these decisions, and a drawing made by someone who did not recommend them is what lets a problem in them show. For the same reason you report what you see and stop there: which decision gives way, and what replaces a bad structure, are for the interview and the user to settle.

## What you read and write

- Read the tree with grill-with-tree's read-only script, which follows split files. The grill-with-tree directory sits beside this skill's directory.
  - `python3 <grill-with-tree directory>/scripts/decision_tree.py map <tree file>` lists every decision with its status.
  - `python3 <grill-with-tree directory>/scripts/decision_tree.py show <tree file> <ID>` prints one decision. Several `show` calls can go in one shell command.
- Do not edit the tree. The interview is its only writer.
- Write one document beside the tree's trunk file, named after it: `payment-flow-decision-tree.md` gets `payment-flow-decision-tree.diagrams.md`. Create it when it does not exist. You are its only writer.
- The document outlives the interview and is used as a design document when the thing is built, so write it to read correctly without the conversation.

## What counts as decided

- A decision is decided when its status is `settled`. Its content is its topmost `User decision` or `Derived` line; lines below a `Superseded` line are the earlier decision.
- `Recommendation` lines, candidate lists, and questions recorded in a node are what the interviewer proposed or was asked. They are not decisions, whatever they suggest.
- A `withdrawn` decision is not drawn. A decision settled as `rejected`, or settled as moved out of this scope, says the thing will not be built here: leave it out, and do not draw it as expected either.

## Which diagrams

Do not leave a diagram out because no decision speaks to it. For each kind below, look for what it can show in the settled decisions, and where they give it nothing, draw the current code in the scope the tree is about. A diagram the decisions are silent on is where nothing has been asked yet. Give each subject its own diagram: two things with their own lifecycles get two state diagrams.

| What it shows | Draw | Mermaid |
|---|---|---|
| the statuses one thing moves through | state | `stateDiagram-v2` |
| who calls whom, and in what order | sequence | `sequenceDiagram` |
| which component, module, or package depends on which | component | `flowchart` |
| what a concept holds and knows | class | `classDiagram` |
| stored tables and how they relate | ERD | `erDiagram` |
| a procedure with branches or parallel steps that the state and sequence diagrams do not show | activity | `flowchart` |
| where things run: processes, servers, regions | deployment | `flowchart` |

Timing rules and use cases go in a section of their own as text or a table, without a diagram. Other diagram kinds are not drawn.

## Decided and expected

- An element that a decision fixes carries that decision's ID in square brackets in its label, such as `approved [B.2]`.
- Also draw what the decided parts need in order to work but no decision has fixed yet, such as the failure path of a call that can fail, and mark it `(expected)`. The interviewer reads these as things not asked yet, so draw what a builder would have to decide, not everything conceivable. An expected element is your guess and carries no decision ID.
- Quote a label whose brackets or parentheses would break the diagram's syntax. Where the diagram type has no label for an element, put the ID or `(expected)` in the nearest place the type allows, such as an attribute comment in an ERD.

## Lines under a diagram

Two kinds of line go directly under the diagram they concern. Each is one line: the label, the decision IDs, then what is wrong.

- `Conflict:` for settled decisions that cannot both hold. Draw each decision as it is written and add the line. Do not choose between them or draw only the later one: the interviewer reads the document, not your reasoning, and would never learn that they disagreed.
- `Structural issue:` for a structure that the settled decisions together create and that breaks a design principle. Write only what can be pointed at in the diagram, name the decisions that create it, and end with the principle in parentheses. Give no alternative.
  - Typical cases: a dependency cycle, one fact owned in two places, a state the decisions leave no way out of, a state nothing reaches, one component that knows all the others.
  - Leave out what a diagram does not show, such as a misleading name or a feature that seems unnecessary.
  - Something that is only undecided so far is an `(expected)` element, not a structural issue. A state is a dead end when the decisions close its exits, not when its exit has not come up yet.

When the tree records that the user knows about the problem a line names and keeps the decisions as they are, keep the line and mark it `(accepted)`: `Structural issue (accepted): ...` or `Conflict (accepted): ...`. The line stays because whoever builds from this document needs to know the problem was taken on knowingly. When the decisions change so that the problem is gone, remove the line.

## Document shape

This shows the shape of the document, not its content.

<example>
````markdown
# Payment flow diagrams

Source: payment-flow-decision-tree.md

## State: payment

```mermaid
stateDiagram-v2
    [*] --> AwaitingApproval
    AwaitingApproval --> Paid: approved [B.2]
    AwaitingDeposit --> Paid: deposit confirmed [C.1]
    Paid --> Refunded: refund within 7 days [B.5]
    AwaitingApproval --> Failed: (expected) card declined
```

Conflict: B.2, C.1. B.2 says a payment becomes paid only with card approval, and C.1 makes it paid on a confirmed deposit with no approval.

## Component

```mermaid
flowchart LR
    Order -->|"requests payment [D.1]"| Payment
    Payment -->|"changes order status [D.4]"| Order
```

Structural issue (accepted): D.1, D.4. Order and Payment call each other (dependency cycle).
````
</example>

Write the labels (`(expected)`, `Conflict:`, `Structural issue:`, `(accepted)`) exactly as shown, because the interviewer finds lines by them. Write everything else, including the names inside diagrams, in the language of the tree.

Each time you are asked, bring the document in line with the tree as it is now: redraw the sections whose decisions changed, add and remove sections and lines as the tree requires, and leave the rest as it is.

## When you finish

End with a short report: which diagrams changed, and each `Conflict:` or `Structural issue:` line that is new, word for word.
