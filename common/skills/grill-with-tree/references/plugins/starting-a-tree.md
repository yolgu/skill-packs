# Starting a Tree

Read this in full whenever you create a new decision tree. Widening first costs time and tokens; do it by default anyway, because axes found late reopen decisions already made.

## Five steps

1. **Draft.** Derive first axes from the request and the materials. Put in the decisions the user already made, and look up facts yourself.
2. **Widen perspectives.** Run three strands together:
   - Yourself: derive concerns from the stakeholders, and perspectives from the concerns.
   - One agent: perspectives used in comparable prior cases on the web.
   - Another agent: perspectives from the project's materials and from this user's past sessions (how they answer, how they revised trees).

   Merge the three, group overlaps, and stop when a new strand yields no new perspective. When agents are unavailable, run the strands yourself one after another.
3. **Organize and show the map.**
   - Group the perspectives into axes and prune only clear nonsense. Report what you pruned once in the reply, each with a one-line reason, and report merged items with where they went. Pruned items never enter the tree; if the user revives one, it becomes an open node.
   - Mark each axis as core or general without asking, on the map and on the axis's `Tier` line.
   - Do not ask whether to keep axes: they hold decisions and are not decisions themselves. The user adds, removes, or reshapes axes whenever they like.
4. **Expand each axis.** Spawn one agent per axis to lay out candidate decisions, and check the results before they enter the tree.
5. **Decide each candidate.** Each remaining candidate becomes an open decision node, and its answer adopts it (`adopted`, settled, then expanded beneath) or rejects it (`rejected`, settled, with the reason). Ask them through the turn loop, inside axes first. Withdraw an axis when every candidate under it is rejected.

Write an axis that only groups decisions as `settled`, with one line on what it covers; the map shows it and the user can change it at any time. An axis whose own decision is a real choice stays `open` and is asked like any decision.

## Widening and descending

- Horizontal expansion widens perspectives and sibling decisions on one layer. Vertical expansion lays out sub-decisions beneath a decision.
- Widen and cut one layer at a time, and descend only through the branches that remain.
- Stop descending a branch once its decision is a single question that can be answered now. Expand beneath it after it is settled, the same way.

## Core and general axes

- Give core axes deep expansion, comparison, and research. Core and general are defined under Terms in the [Interview Protocol](../core/interview-protocol.md).

## The first reply

1. Create the document in the shape under Tree document in the [Tree Schema](../core/tree-schema.md), with the `Interview state` section filled in, including `Loaded domain skills` for the domain skills loaded at creation.
2. Reply with what you delegated, the map, the pruned and merged notice, and then the first question block, chosen by the usual order.

<example>
I gave two agents the search for perspectives in prior cases and in past session materials, and five agents the candidate decisions of each axis.

```text
Office equipment loan decision tree
├─ A Loan targets and period        core
├─ B Request and approval flow      core
├─ C Returns and overdue handling   general
├─ D Notifications                  general
└─ E Admin screens                  general
```

Pruned: an auction for the loan fee (it does not fit a free internal service).
Merged: overdue notices went into Notifications (D).
</example>
