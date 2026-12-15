---
last_verified: 2026-12-09
target_version: notes for Claude Fable 5.2, Claude Sonnet 5.5, and the Claude Opus 5 generation
---

# Model notes

The default limits (nesting depth, concurrent delegates, fix rounds) are in SKILL.md under "Before you start". This file holds only notes that the vendor measured or this skill's evaluations confirmed; so far none comes from this skill's own evaluations. A model family without a note gets the skill as written; do not add corrections by guesswork. When the main model changes, re-measure and delete or rewrite the notes that no longer hold.

- **Claude Fable 5.2.** When this model delegates too much, the vendor's guidance is to check system prompts, skills, and agent files for standing delegation instructions first, before adding more restraint.
- **Claude Sonnet 5.5.** In the vendor's measurement, telling it not to launch review delegates lowered session cost with no change in quality. The skill's rule that review delegates are off by default covers this; keep it.
- **Claude Opus 5 generation.** In the vendor's measurement, removing explicit "verify your work" instructions cut wasted tokens with no loss of quality, so do not add one to briefs by habit. The vendor also notes that delegation pays on large independent work and multiplies cost and time on small work, which is what the gate already assumes.
- **Models running in Codex.** No measured note yet.
