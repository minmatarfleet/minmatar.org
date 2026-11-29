---
name: meta-digesting-sources
description: Turn a book, article, talk or published standard into a source digest plus atomic learnings, and fold those learnings into skills or hooks. Use when the user shares notes, highlights or chapter summaries from something they read (on coding, creative writing, image generation or any other domain), asks to capture a source's lessons, or asks to update skills from new reading.
license: MIT
metadata:
  version: "0.3.0"
  learnings: "meta/skills/learnings-are-not-skills, meta/hooks/hook-skill-or-check"
  updated: "2026-11-28"
---

# Digesting Sources

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

The pipeline:

```
source  ──digest──>  sources/<slug>.md           map of the source, your view of it
        ──extract──> learnings/<domain>/<topic>/<slug>.md   one atomic rule each
        ──compose──> skills/<domain>-<topic>/      task-sized synthesis (judgment)
                     hooks/<domain>/<name>/        mechanical enforcement (always)
```

## When to apply

- The user pastes or uploads notes, highlights or summaries from a source.
- The user asks to add a source's ideas to the library, or to update skills from new reading.
- **Not** for lessons from the user's own projects or job. Use `meta-generalizing-learnings` for those.

## Principles

1. **Paraphrase; don't reproduce.** Write in the user's own words, with chapter or page pointers. At most one short quote, and only when the exact wording matters. Never paste long passages: the repo is public.
2. **One learning = one rule, written to teach.** Learnings are read by people as well as agents, like a short lesson. Each has a title, a one-sentence **Rule**, a plain-language explanation, then *Why it works*, *When it doesn't apply*, *Example*, *Go deeper* (the original author and where to find it) and *Related* links to neighboring learnings. If a rule contains "and", consider splitting it. If two learnings say the same thing, merge them and cite both sources.
3. **Write fresh examples.** Make up small neutral examples instead of copying the book's. Secondary sources (courses, summaries) are fine to digest, but credit the original author in each learning's *Go deeper*, so digests of the primary works can be added later.
4. **Keep the user's judgment.** Record where the user disagrees with the source or thinks it is dated, in the digest's *Disagreements* section and in the learning's *When not*. The user's view wins.
5. **Pick an enforcement for each learning.** `hook` (always, at an agent event, mechanically checkable), `check` (lint/CI), `skill` (needs judgment), or `none` (background knowledge). Creative domains are almost always `skill`.
6. **Compose; don't append.** Learnings feed skills, but a skill is a synthesis. Update the skill's principles so the new rule fits in, resolve any conflicts, and add the learning id to its `metadata.learnings`. Never create one skill per learning.
7. **Keep links in both directions.** Digest `learnings:` ↔ learning `sources:`. Learning `skills:` / `hooks:` ↔ skill `metadata.learnings` / hook `learnings:`.

## Process

1. Create the digest: `python3 scripts/skills.py new source <author-short-title>`. Fill in *Why*, *Overview* and *Disagreements*. Ask the user about anything ambiguous.
2. For each key idea, check `learnings/<domain>/` for an existing learning (`python3 scripts/skills.py list --domain <d>`). Extend it, or create one: `python3 scripts/skills.py new learning <domain>/<topic>/<slug>`.
3. Set each learning's `enforce`, then route it:
   - `skill`: find the matching `<domain>-<topic>` skill, or create one with the `meta-authoring-skills` skill. Integrate the rule into its principles.
   - `hook`: create or extend a hook (`python3 scripts/skills.py new hook <domain>-<name>`). See `hooks/README.md`.
   - `check` / `none`: no skill change needed. Note the linter or CI rule in the learning if there is one.
4. Bump `metadata.version` on every skill you change (minor for new rules, major for changed or removed rules).
5. Fill in the digest's *Learnings extracted* table and `learnings:` list, and set `status: digested` once done.
6. Run `python3 scripts/skills.py index` to refresh `learnings/INDEX.md`, then `python3 scripts/skills.py validate`, and fix all errors and privacy findings.
7. Report back: the learnings created or merged, and the skills and hooks changed.

## Checklist

- [ ] No long verbatim passages, and the examples are newly written.
- [ ] Each learning has exactly one Rule, reads as a standalone lesson, and links to related learnings.
- [ ] Each learning has an `enforce` value and is linked to a skill or hook (or deliberately to neither).
- [ ] Changed skills read as one coherent whole, and their versions are bumped.
- [ ] Links are bidirectional. `validate` passes.
