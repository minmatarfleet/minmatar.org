---
name: meta-adapting-skills
description: Tailor installed base skills to the current repository by writing PROJECT.md overlays with its own conventions, stack details and lessons learned. Use when skills have just been installed into a repo, when a base skill's advice doesn't fit this codebase, or when the user says "remember this for this project" about a topic an installed skill covers.
license: MIT
metadata:
  version: "0.2.0"
  learnings: "meta/skills/overlay-not-edit"
  updated: "2026-11-28"
---

# Adapting Skills

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

Base skills come from a shared library and stay generic. Each consuming repo adds its specifics in a `PROJECT.md` file next to the skill's `SKILL.md`. Every base skill tells the agent to read that file first, and the installer never overwrites it. So the base can be updated freely, and the local learnings are kept.

```
.agents/skills/error-handling/
├── SKILL.md        ← base (managed by the installer, don't edit)
├── references/     ← base, including bundled learnings
└── PROJECT.md      ← this repo's overlay (yours, committed here)
```

## When to apply

- Right after skills are installed into a repo: create overlays for the skills that need local context.
- A base rule conflicts with how this codebase deliberately works.
- The user teaches a lesson specific to this repo that fits an installed skill's topic.

## Principles

1. **Never edit base files in place.** Change behavior through `PROJECT.md`. Base edits block future updates (the installer refuses to overwrite modified base files without `--force`).
2. **Ground overlays in evidence.** Before writing one, look at the codebase: frameworks, directory layout, lint and format config, existing patterns, CI. Cite real paths and examples.
3. **Only write the deltas.** An overlay states what is *different* or *more specific* here, not a restatement of the base rules.
4. **Be explicit about overrides.** When a local rule contradicts a base rule, name the base rule and say why it is overridden here.
5. **Repo-wide facts go in `AGENTS.md`.** Build commands and setup that aren't specific to one skill's topic belong in the repo's `AGENTS.md`, not in an overlay.
6. **Promote what generalizes, but de-identify it first.** If a lesson would help every project, offer to add it to the public skills library. Use the `meta-generalizing-learnings` skill: it strips everything that identifies this project or organization. Never copy overlay text into the library as-is.

## Process

1. List the installed skills: the folders under `.agents/skills/` (or `.claude/skills/`), plus `skills-lock.json`.
2. For each skill relevant to this repo, read its `SKILL.md`, then survey the codebase for the conventions it touches.
3. Copy [the overlay template](assets/PROJECT.template.md) to `<skill>/PROJECT.md` and fill it in. Leave out skills where the base already fits.
4. Show the user the overlays, and point out any overrides of base rules for confirmation.
5. Commit the overlays with the repo.

## Checklist

- [ ] No base `SKILL.md` or `references/` files were modified.
- [ ] Each overlay cites real paths or examples from this repo.
- [ ] Overrides name the base rule they replace and why.
- [ ] Lessons that generalize were offered for the library, via `meta-generalizing-learnings` only.
