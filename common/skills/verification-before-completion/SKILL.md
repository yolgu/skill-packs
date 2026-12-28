---
name: verification-before-completion
description: Use only for programming-related work involving code, databases, scripts, build logic, executable configuration, or similar technical artifacts when about to report the work as complete, fixed, or passing, mark a task or plan item complete, commit, push, or create a PR. Do not use or run this skill for non-programming work. Requires every such claim to rest on command output that was actually checked, and allows a result to be reused while nothing it depends on has changed.
---

# Verification Before Completion

Claim only what checked evidence shows. A false "done" breaks trust and causes rework, while
repeating a check that is still valid only costs time.

## When to Apply

Apply this before marking a task or plan item complete, reporting work as complete, fixed, or
passing, committing, pushing, or creating a PR.

## Rules

1. **Use only results you have checked.** A run counts as evidence once you have read its scope, exit
   code, and failure count yourself. Check another agent's success report against the diff and the
   run results.
2. **Reuse a result while it is still valid.** It stays valid as long as the related code,
   configuration, dependencies, environment, and inputs have not changed since the run. Committing
   alone is not a change. A rebase, merge, branch switch, or commit hook that altered file contents
   is. When a project rule requires a run at a specific point or on a specific commit, follow that
   rule.
3. **Run what the claim needs.** Without a valid result, run the command the project rule specifies.
   If there is no such rule, run the narrowest command that covers everything you are about to claim.
   Let it run to the end.
4. **Claim only the scope you checked.** Name any required check that has not been run as remaining
   work, and do not call the work complete until it has.
5. **Prove that a regression test catches its bug.** If you saw the test fail because of that bug
   before the fix and have not changed the test since, confirm only that it passes after the fix.
   Otherwise, revert the fix temporarily, confirm that the test fails because of that bug, and then
   restore the fix and confirm that it passes.

## What Each Claim Needs

| Claim | Evidence | Not enough |
|-------|----------|------------|
| Tests pass | A valid run of the tests you name, with 0 failures | A run from before a related change, "should pass" |
| Linter is clean | Linter output with 0 errors for the scope you name | Extrapolating from part of that scope |
| Build succeeds | The build command with exit code 0 | A passing linter, logs that look good |
| Bug is fixed | The original symptom no longer occurs | The code changed |
| Regression test works | It failed because of the bug and passes with the fix | It passes |
| Another agent finished | The diff and run results you checked | Its success report |
| Requirements are met | Each requirement checked | Passing tests |
