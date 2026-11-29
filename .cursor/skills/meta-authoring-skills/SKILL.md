---
name: meta-authoring-skills
description: Write or revise an Agent Skill (a SKILL.md folder) that works across Claude Code, Cursor, OpenAI Codex and Gemini CLI, composed from the library's atomic learnings. Use when creating a new skill, folding new learnings into an existing skill, splitting or merging skills, tightening a description so it triggers reliably, or reviewing a skill before it is committed.
license: MIT
metadata:
  version: "0.2.0"
  learnings: "meta/skills/description-is-the-trigger, meta/skills/progressive-disclosure, meta/skills/flat-skill-folders, meta/skills/learnings-are-not-skills, meta/hooks/hook-skill-or-check"
  updated: "2026-11-28"
---

# Authoring Skills

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

## When to apply

- Creating a skill, or folding new learnings into one.
- A skill isn't being picked up when it should be, or is picked up when it shouldn't be.
- **Not** for capturing a single idea. That's a learning (`meta-digesting-sources`).
- **Not** for repo-specific instructions. Those go in that repo's `AGENTS.md` or a `PROJECT.md` overlay.

## Principles

1. **Skills are task-sized syntheses of learnings.** A skill covers one coherent job ("error handling", "writing dialogue", "prompting for product shots") and cites the learnings it is built from in `metadata.learnings`. Aim for roughly 3–15 learnings per skill. One learning is usually too thin; if you have 30, split the skill.
2. **Synthesize; don't concatenate.** Order the rules, merge overlaps, resolve conflicts, and add the process and checklist that turn them into a workflow. The learnings hold the evidence. The skill holds the judgment.
3. **The description is the trigger.** Say what the skill does, plus "Use when ..." with concrete tasks, file types and phrases. Max 1024 characters.
4. **Flat folders, domain prefix.** `skills/<domain>-<topic>/`. The domain must be listed in `domains.json`. Never nest skill folders.
5. **Progressive disclosure.** Keep the body under ~500 lines. Put detail in `references/`, and link each file with the situation in which to open it. At install, the cited learnings are bundled into `references/learnings/` automatically. Don't create that folder yourself.
6. **Generic in the base.** No project, company, team or person names, internal paths, or stack assumptions unless the skill is about that technology. The repo is public. If content came from private work, run it through `meta-generalizing-learnings` first.
7. **Platform-neutral.** Don't depend on one vendor's tool names. If a rule must run every time, it is a hook, not a skill rule (see `hooks/README.md`).

## Process

1. Gather the learnings for the topic: `python3 scripts/skills.py list --domain <domain>`.
2. Scaffold the skill if it's new: `python3 scripts/skills.py new skill <domain>-<topic>`.
3. Write the description first. Test it: would an agent pick this skill for three realistic prompts, and skip it for two near misses?
4. Write *Principles* as a synthesis of the learnings, then *Process*, *Checklist* and one short example. Delete sections that add nothing.
5. List every learning used in `metadata.learnings`, and add this skill to each learning's `skills:`.
6. Keep both blockquote notes at the top (the overlay and background notes). The validator requires the overlay note.
7. Bump `metadata.version` (patch: wording; minor: new rule; major: changed or removed rule), and update `metadata.updated`.
8. Run `python3 scripts/skills.py validate`.

## Checklist

- [ ] The name is `<domain>-<topic>` and matches the folder. The domain is in `domains.json`.
- [ ] The description says what the skill does and "Use when ...", in under 1024 characters.
- [ ] Principles are a coherent synthesis, not a list of pasted learnings.
- [ ] `metadata.learnings` and the learnings' `skills:` fields point to each other.
- [ ] Nothing project-specific or identifying.
- [ ] Version bumped. `validate` passes (including the privacy scan).

## References

- [Frontmatter fields and platform notes](references/frontmatter.md): open it when unsure which fields are allowed or how a platform treats them.
