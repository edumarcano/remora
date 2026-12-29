---
name: remora-prepare-release
description: Prepare a verified software release, updating CHANGELOG.md, proposing a semantic tag, and drafting concise GitHub release notes without filler.
---

# Prepare a release

Establish the target root and project instructions. Read
`.remora/standards/engineering.md` if it is not already in context. Use native host
tools without a separate service or runtime.

## Pre-flight checks

Inspect the release branch (defaulting to `main`):

1. **Working tree:** Check `git status`. Note unrelated local or untracked files
   and confirm they are not part of the release commit/tag.
2. **Path and secret hygiene:** For shared or public repositories, confirm no
   `.env` files, secrets, or absolute workstation paths are committed.
3. **License:** For public or open-source repositories, confirm a `LICENSE` file
   exists in the root.
4. **Verification:** Confirm relevant test and content checks pass (or report
   what could not be run).

## Determine the version

Find the latest tag with `git describe --tags --abbrev=0` (or treat as an initial
release if none exist) and inspect commits with
`git log <last_tag>..HEAD --no-merges`. Recommend a SemVer bump:
- **Patch (`0.0.x`):** Backwards-compatible fixes and documentation updates.
- **Minor (`0.x.0`):** Backwards-compatible capabilities or skills.
- **Major (`x.0.0`):** Breaking changes to public interfaces or workflows.

## Deliverables

Keep prose direct, active, and free of celebratory fluff, marketing jargon, or
decorative em-dashes:

1. **`CHANGELOG.md`:** Update it in the working tree using the repository's
   existing convention (defaulting to *Keep a Changelog* categories when none
   exists). Exclude merge commits and internal churn.
2. **Semantic tag:** Propose the Git tag (for example, `v0.3.0`) and rationale.
3. **GitHub release notes:** Keep them punchier than the changelog: a brief
   summary, highlights scaled to the release, and a quick-start or install command
   when the repository has one.

## Boundary

Do not create or push a release tag (`git tag`) or publish a release
(`gh release create`) without explicit confirmation.
