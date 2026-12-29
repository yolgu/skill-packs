# Splitting and Graph View

Read this in full when a split signal appears or the user asks to see the tree as a graph.

## When to split

- Size is not a reason to split. Keep reading cheap with the `Interview state` section, searches by decision, and partial reads. File boundaries follow independent groups of decisions.
- Start with one document, and split when a group becomes clear. The signals:
  1. Independence: the branch refers mostly to itself and is rarely referred to from outside. An axis boundary is the first candidate.
  2. A separate life cycle: the branch alone is all settled, or the content plays another role, such as facts or the session record.
  3. Different people decide it, or different sessions will work on it.
  4. An outside document needs to point to that branch on its own.
  5. The user asks to see the tree as a graph; then split down to one decision per file.
- Do not split a branch that is still being expanded or decided for adoption, or one that is referred to a lot from outside.
- Apply the same signals to split files. Merge a file back when it loses its independence or most of it is withdrawn.
- When a signal appears, show the signal, the evidence, and one candidate split, and ask once for each split.

The format of a split file (its folder and file name, its front matter, and the link line left in the parent file) is under Split files in the [Tree Schema](../core/tree-schema.md).

## Promoting a branch

1. Split one branch that shows a signal at a time; do not move everything at once. A tree meant for graph view is split down to one decision per file. Show the signal and the evidence, and ask once for each split.
2. Keep every ID.
3. The original document stays as the trunk and keeps the `Constraints` and `Interview state` sections. Move the node block to the new file without leaving a copy, and put the link line where it was.
4. Move facts and the session record out only when they show a life-cycle signal; otherwise they stay in the trunk.
5. Compare `map` before and after the move (IDs, statuses, prerequisites), and run `check`.

## Graph view

- A graph shows one tree's decision structure: parents, children, and `Prerequisite` relations. Links between trees, design documents, or projects are out of scope.
- Split the tree down to one decision per file. The parent link lives in the `parent` field, and prerequisites are wikilinks on `Prerequisite` lines, such as `Prerequisite: [[payment-flow-decision-tree.B.1]] Who approves a refund`.
- Keep the tree where it is. To view it, open the tree's folder (the folder beside the trunk, or `outputs/`) in Obsidian as a vault of its own. Do not move it into another vault or link it in with a symbolic link: Obsidian does not watch changes made outside it behind a symbolic link, and the tree is edited from outside.
- Whether the tree goes into git is the project's call.
