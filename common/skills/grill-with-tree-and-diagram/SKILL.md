---
name: grill-with-tree-and-diagram
description: A decision-tree interview that also keeps diagrams of what is being decided.
disable-model-invocation: true
---

Run a `grill-with-tree` interview and keep diagrams of what it decides, using the `diagram-decisions` skill.

Load both skills the way the harness loads skills. Invoking this skill is the user invoking grill-with-tree, which owns everything about the interview and the tree. diagram-decisions owns the diagrams document and what its marks mean. Neither knows about the other. This skill adds only where the two meet: when the diagrams are drawn, and when you read them.

## The drawing agent

A drawing agent keeps the diagrams document, and you only read it. The document is worth reading because someone who did not recommend the decisions drew it, so do not draw it or correct it yourself.

- The agent's whole task is the tree file's path and the instruction to load diagram-decisions and bring that tree's diagrams up to date. Leave the conversation out of the task: it draws from the tree and the code.
- Invoking this skill is the user's request for this agent. grill-with-tree otherwise spawns an agent during an interview only when the user asks.
- Use one agent for the whole interview and send it each new request. Start another only when the earlier one cannot be reached; it picks up from the tree and the existing document.
- Do not call it while it is still drawing, because two writers on one document overwrite each other. When it finishes and answers were recorded in the meantime, call it once. It reads the whole tree every time, so once is enough.
- The diagrams document is not one of grill-with-tree's record documents for an agent's result: add no `Parent check` section to it. What you take from it into the tree is still checked first and added as open, as grill-with-tree requires of any agent's result.
- Where the harness cannot run an agent, say so once and run the interview without diagrams. grill-with-tree's fallback of doing an agent's work yourself does not apply to drawing, because a document you drew yourself loses the reason for reading it.

## Each turn

These steps join grill-with-tree's turn order at the points they name.

1. After you record and propagate an answer, call the drawing agent.
2. Prepare the next question while it draws. If you are ready first, wait up to three minutes for it. After that, go on without its result and read the document at the start of the next turn: a late result is read one turn later, not lost.
3. Read the diagrams document before you choose the question.
   - A `Conflict:` or `Structural issue:` line without `(accepted)` comes before any other question. First check it against the decisions it names with `show`, since the agent can misread a decision, and skip a line that does not hold. Then put the decision it calls into doubt to the user, following grill-with-tree's rules for a decision that changes. The line offers no alternative; laying out the options and the recommendation is your work.
   - An `(expected)` element is something no decision has fixed. It is the agent's guess and never a decision. Add the ones that matter as open decisions under grill-with-tree's rules for creating a node, and ask them in the usual order.
   - While you build a recommendation, look at what the decision touches in the diagrams: the states, calls, dependencies, and data that each candidate would change.
4. When a question comes from the document, quote the line that led to it word for word and link the document, in the part of the reply that explains what is being decided. The user can then see why you are asking, and can say so when the agent got it wrong.

## Answers about the document

The agent learns the user's answers only from the tree, so an answer about a line or an expected element has to be recorded there.

- When the user knows about the problem a line names and keeps the decisions as they are, record that on a decision the line names, as a `User decision` line saying the problem is known and kept. The agent then marks the line `(accepted)`, and you do not ask it again.
- When the user says an expected element will not be handled here, record it the way grill-with-tree records a rejected or out-of-scope decision. The agent then stops drawing it.

## Finishing

Before the interview ends, wait for the last drawing without the three-minute limit, since no later turn would read a late result. Ask every remaining `Conflict:` or `Structural issue:` line that is not `(accepted)` before you end. `(expected)` elements may remain. When the user stops the interview instead, stop as grill-with-tree says.

When you resume an interview, read the diagrams document after grill-with-tree's own restore steps.
