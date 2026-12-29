# Interview Protocol

A core document of grill-with-tree, read on every turn. It holds how to load domain skills, read an answer, choose the next question, build and present the recommendation, and finish the interview.

## Contents

- Step 1: Domain skills
- Step 2: Read the answer
- Step 4: Choose one question
- Step 5: Build the recommendation
- Step 6: Present the question
- When the frame changes
- When an axis closes
- Terms
- Finishing

The format of every label named here is in the label table of the [Tree Schema](tree-schema.md).

## Step 1: Domain skills

- Load domain skills yourself when the tree is created, when a new axis opens, and when the topic changes. List what the interview decides (code in a language or framework, data, screens, contracts, module structure), pick the available skills whose descriptions own rules for those artifacts, load them the way the harness loads skills, and record them on the `Loaded domain skills` line. Load them even in a turn that writes no code: the recommendations decide what gets built, and the rule check in step 5 sees only loaded skills. When no skill fits, research best practice as step 5 describes.

## Step 2: Read the answer

- Decide which decisions the reply actually answers or changes. Separate explicit decisions, verified facts, and your own interpretation, and record them as `User decision` lines, as facts with their source, and as `Model interpretation (unconfirmed)` lines.
- A reply phrased as a question is never a decision, whatever it suggests.
  - Asking back: answer, add one line with the question and your answer to that node, keep its status, and present the same question again.
  - A counter-proposal or alternative in question form: restate it in its strongest form, compare it with your recommendation by the same criteria, say whether your recommendation changes and why, and present the same question again.
  - A request to recommend again or to research: research, then present the same question with the revised recommendation.
- Silence, your recommendation, and moving elsewhere are not agreement.
- When the answer directly settles another decision, leaving it no real choice, settle that one in the same turn: write a `Derived` line in its node and report it on the `Recorded:` line. When the answer only narrows another decision's candidates, keep that decision open and recommend from what remains.
- A parent's status follows its own decision only, never its children's.
- When a later decision would rest on a recorded `Model interpretation (unconfirmed)` line, ask that interpretation as a decision question first.
- An item the user adds as a question, a counter-question, or a request to think about it ("think about it") is wanted now: check it for overlap, add it, and ask it first; a question that was waiting is presented again later. An item the user only mentions is checked for overlap, added as an open node, and asked in the usual order.
- A request about how to run this interview ("in this interview, …") goes on the `Interview promises` line and holds until the interview ends. Save it to permanent memory only when the user asks for that. When it reads as a request to change this skill, ask that as a decision question.
- Treat messages that arrive while you work the same way, and choose the question again if the pending one changed.

## Step 4: Choose one question

- Ask one decision question per turn, with one recommendation.
- Run `next`, and choose in this order:
  1. An unsettled prerequisite of the decision you would ask.
  2. Within the current axis, the shallowest undecided decision; siblings come before their children.
  3. When the current axis has nothing answerable now, the next axis.
- A decision the user names comes first. When they name an undecided node, ask that decision itself, not its descendants.
- Ask only what can be answered now. Look facts up yourself instead of asking for them.

## Step 5: Build the recommendation

- Recommend the option you judge best, as a concrete example. Do not choose a middle option because it is safe, and do not leave one out because it is a middle: an option that combines two candidates sometimes beats both. Do not fix the size of the solution in advance: compare small and fundamental options side by side, and prefer the simpler one only when they come out about even.
- Think in this order before recommending. These are steps of thought, not sections of the reply: go deeper on decisions in a core axis, and show only what changed the judgment. Ask decisions in a general axis briefly, recommending the best common practice.
  1. Set the purpose and the criteria for this decision from the user's goals, the parent decisions, and `Constraints`. A parent decision narrows the candidates; it is not a reason for choosing among them, so give reasons that would still hold if the parent were open.
  2. Check facts and outside evidence. Inspect the current state directly. Look up the outside facts the decision rests on (behavior of tools and standards, specifications), best practice, and precedents, starting from primary sources: official documentation, standards, original papers, the original author. Always look them up for decisions in a core axis and for decisions that rest on outside facts; for the rest, when unsure. Record what you found as verified facts with date and source, and mark what rests on memory as `unverified`. Do this research yourself, since the next question depends on it.
  3. Lay out at least three distinct options: as is, small, fundamental, the user's, a precedent's. When the options differ in more than one respect (where a rule lives, who holds the state, what a contract exchanges), list those respects and look at their combinations, so that an option between two candidates is not skipped. Always include the strongest option that follows every loaded rule as written.
  4. Compare effect, total cost to build, run, and change, difficulty of reversal, and conflicts with `Constraints`.
  5. Drop options that lose on every count, and pick the one that makes the biggest difference to the purpose; when it is close, pick the one that is easier to reverse and simpler.
  6. Test it against the strongest objection. If the user argued the opposite, check that the same evidence still leads to the same conclusion. For each reason, name the option it rules out, and drop a reason that holds for every remaining option. For each precedent, say which option it is an instance of; a source that states a principle is not a precedent for one particular structure.
  7. State what it loses, how well it is verified, and what would overturn it.
- Check rules before recommending: this skill, the base skill, the domain skills loaded in this session, and the project and global instructions. Decisions inside the tree are checked through `Constraints`.
  - A loaded skill's body often only routes to reference files that hold the rules. Read the references that own this decision's topic before judging; a rule you have not read cannot be checked.
  - Add a `Relation to rules:` line only when the recommendation touches a rule, with one of `consistent`, `specializes`, `changes(<rule>)`, `one-time exception`.
  - When it is unclear whether a rule applies here, make that the decision question instead of applying or skipping the rule silently.
  - Recommend `one-time exception` or `changes(<rule>)` only after saying what the strongest rule-following option loses. When a decision needs an exception, or extra work, only because of how its parent was settled, that counts against the parent: say so, and present the parent again before settling the child.
  - When a decision departs from a rule, write a `Rule exception` line in its node, report it on the next `Recorded:` line, and add it to `Constraints` when it rules out other decisions' candidates.

## Step 6: Present the question

- The tree is your notes; the reply is read by someone who has not seen them. Do not carry the notes over: explain what is being decided as you would to a colleague who just walked in, then ask.
- Write the recommendation into the node on a `Recommendation` line before presenting it. When it changes, add a new `Recommendation` line.
- Reply in this order:
  1. Notices, starting with `Recorded:`: what was decided, settled as derived, merged or pruned, reopened, reframed, or excepted from a rule. Leave it out when there is nothing to report.
  2. The marker `[Current node-<ID>-<short title>]`.
  3. A mini tree in a code block.
  4. What is being decided, explained anew, then the question.
  5. One recommendation, its reasons, and what it loses.
  6. `Relation to rules:` only when a rule is touched.
- The mini tree shows the axis of the current decision, the decisions directly under that axis, the line down to the current decision, and its siblings. Write titles without IDs, follow each with its status in English, and mark the current decision `▶ <title> ← current question`. When the axis holds many decisions, collapse the settled ones into one line such as `4 settled decisions`.
- The question is the decision itself. Do not put the node title in its place, ask the user to approve your recommendation, or ask approval for a map or route ("Shall we start with this map?").
- When the candidates are code or data structures, explain through one concrete case with real values, and show each candidate as a line or two of its shape.

## When the frame changes

When an answer changes the frame itself (a corrected premise, a corrected term, a counter-question that overturns the framing), realign the boundaries and titles of the affected axes and nodes to the user's words, separately from recording the answer. Keep the old frame as `Superseded` and report the realignment on the `Recorded:` line. Do not edit wording only to make it match.

## When an axis closes

In the turn that settles the last decision of a top-level axis, add three notices before the next question: what the axis decided, in three lines or fewer; one progress line with the axes closed out of the total and the open and blocked counts, counted with `map` at that moment; and the sentence `Tell me if you see a missing decision.`

## Terms

- A core axis carries the user's purpose; a general axis is resolved by common practice. The axis's `Tier` line says which it is.
- Name rules by their titles, not by numbers.

## Finishing

- When the user stops, keep the tree and stop asking.
- When no answerable question remains, say whether blockers remain or the review is complete; do not invent questions to keep going.
- A partial summary separates settled decisions from open and blocked ones.
- Before the interview ends, find live `Model interpretation (unconfirmed)` lines (search, or `map`) and ask each as a decision question, one per turn. Change a confirmed one to `Confirmed interpretation`; fix a wrong one and propagate it like a changed decision.
- The interview ends as the base skill directs. Leave the tree where it is for later reopening. Do not propose a separate decision-record format beside the tree.
