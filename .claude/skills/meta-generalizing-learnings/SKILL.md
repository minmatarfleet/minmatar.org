---
name: meta-generalizing-learnings
description: Turn a lesson from a job, client or private project into a general, de-identified learning that is safe to publish in a public skills library. Use when the user wants to bring something learned in another repository or at work into the library, says "add this to my skills library" or "make this generic", or when reviewing library content for leaked names, paths or internal details.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "meta/privacy/generalize-before-publishing, meta/privacy/private-terms-stay-local"
  updated: "2026-11-28"
---

# Generalizing Learnings

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

The skills library is **public**. Lessons often come from private work: an employer's codebase, a client project, an incident. This skill keeps the lesson and drops the context.

## When to apply

- The user is in another project and wants a lesson added to the library.
- The user pastes notes, a postmortem, a review comment or code from private work.
- Reviewing library changes before they are committed.
- **Not** for lessons that only make sense inside that project. Those belong in its `PROJECT.md` overlays or `AGENTS.md`, and stay there.

## Principles

1. **Test that it generalizes first.** State the lesson in one sentence with no context. Would it hold in an unrelated codebase, team or industry? If not, stop. It's a project overlay, not a library learning.
2. **Keep the principle, drop the story.** Remove who, where, when and which system. Keep what to do and why.
3. **Write a fresh example. Never copy.** Never paste code, prompts, text or images from the private source, even edited. Write a new minimal example in a neutral domain (orders, users, widgets, a lighthouse keeper).
4. **Remove everything identifying.** See the checklist below. When in doubt, abstract it one more level ("a payments provider", then "an external API").
5. **Mind the narrow domain.** A niche industry or a unique architecture can identify a company on its own. Generalize the domain too, if it isn't essential to the lesson.
6. **Say "experience", never where.** Set `origin: experience` and leave `sources` empty. Never record which project, employer or client the lesson came from, not even in a comment or commit message.
7. **Don't publish confidential know-how.** If the lesson is itself proprietary (a trade secret, unreleased product behavior, a security weakness), don't publish it, even generalized. Ask the user.
8. **The user approves before anything is written.** Show the generalized text and get a yes before writing it to the library.

## Process

1. **Draft in chat, not in files.** If you're working inside the other project, don't copy its files into the library. Compose the learning from your own understanding.
2. Apply principles 1–5, then draft with `python3 scripts/skills.py new learning <domain>/<topic>/<slug>`.
3. Go through the checklist below line by line.
4. Run `python3 scripts/skills.py validate`. It scans for emails, private IPs, internal hostnames, personal paths, tokens, ticket references, and every term in the user's local private-terms list. Fix each finding by generalizing further. Add `privacy:allow` only for a match that is genuinely public (e.g. a public standard).
5. If the user has no private-terms file yet, suggest creating `~/.config/skills-library/private-terms`, with one term per line: employer, clients, products, codenames, colleagues, internal domains. Never write those terms anywhere in the repo.
6. Show the user the final text and the validation result. Commit only after they approve.
7. If something private was already committed, say so plainly: deleting it in a new commit leaves it in git history. Removing it fully means rewriting history and force-pushing, and copies may already exist. Let the user decide.

## Checklist: remove or abstract

- [ ] Company, client, partner, product, feature and team names, and internal codenames.
- [ ] People's names, handles, emails and roles that identify an individual.
- [ ] Repository names, service names, internal URLs and hostnames, file paths, database and table names.
- [ ] Ticket, issue, incident and PR numbers. Chat channels and meeting names.
- [ ] Business numbers: revenue, user counts, prices, SLAs, dates and timelines of incidents.
- [ ] Code, prompts, configs, schemas, screenshots or text copied from the private source.
- [ ] Security details: vulnerabilities, infrastructure layout, credentials (even expired ones).
- [ ] Unique combinations (niche industry + specific stack + a specific event) that point to one organization.
- [ ] `origin: experience`, with no "where" anywhere: not in comments, notes or the commit message.

## Example

**Raw (private):** "In the billing-svc migration at <employer>, ops on-call got paged nightly because the cron in `infra/jobs/reconcile.yaml` retried failed rows forever, until PROJ-4821 added a cap." <!-- privacy:allow (illustrative) -->

**Generalized learning:** *Bound every automatic retry.* Give every retry loop a maximum attempt count and backoff, and route exhausted items to a visible dead-letter queue instead of retrying forever. Otherwise one bad record turns into permanent load and alert noise.
