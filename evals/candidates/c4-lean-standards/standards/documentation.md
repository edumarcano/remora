# Documentation integrity

Judge documents by purpose, audience, and authority before editing. Specifications own intended behavior; code establishes current behavior; setup and reference docs explain usable contracts; decision records, evaluations, and changelogs preserve dated observations. A spec is not proof of implementation, and an old command in an accurate historical record is not drift.

Trace consequential claims to their canonical owner. A mismatch may reflect stale docs, a code defect, an unimplemented requirement, or a changed decision. Never edit a requirement to bless a bug or describe a configured command as executed.

## Coherence and the refactoring threshold

Maintain explanations alongside facts. Prefer one canonical owner with pointers over competing descriptions. Retain adequate material; editorial preferences are advisory.

Avoid **patch accumulation** (appending caveats onto stale prose). Apply the refactoring threshold:

- **Patch:** Use targeted edits for isolated factual changes (a path, default, or flag).
- **Rewrite:** When a section accumulates conditional caveats or its architecture shifts, perform a clean-room rewrite in the present tense describing how the software operates now.
- **Relocate history:** Move dated observations, rejected alternatives, and transition notes to `docs/decisions.md` or changelogs. Living docs are not patch logs.

## Anti-slop editorial standard

1. **No preambles:** Open directly with the technical subject; skip meta-announcements and throat-clearing.
2. **Punctuation hygiene:** Avoid decorative em-dashes as filler; use colons, parentheses, or separate sentences.
3. **No AI filler:** Skip hype, buzzwords, and conversational padding; use plain, concrete technical wording.
4. **Scannable hierarchy:** Use a Markdown table for three or more structured items (parameters, flags, options, states). Keep explanatory paragraphs to 3 to 4 sentences in active voice.

## Contract boundaries and history

Assess the stated contract rather than unpromised properties an alternative design could provide. Do not expand the contract to manufacture findings.

Preserve accurate history unless restructuring is explicitly requested; do not delete it merely because current behavior differs. Distinguish current behavior, approved intent, proposals, and observations after every edit.

No findings is valid. Inspection and file-link checks do not prove commands run, anchors resolve, external services match, or semantic claims hold; state actual coverage and remaining uncertainty.
