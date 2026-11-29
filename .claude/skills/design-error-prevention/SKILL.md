---
name: design-error-prevention
description: Design destructive, irreversible and high-stakes actions so users can't make costly errors, using Norman's slips-versus-mistakes model and the prevent, then undo, then confirm-with-specifics order. Use when building or reviewing delete, cancel, send, publish, pay, transfer, bulk-edit, permission or role changes, test and live modes, or any flow that moves money, removes access or affects many people.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "design/errors/prevent-undo-confirm, design/errors/slips-vs-mistakes, design/errors/specific-confirmations, design/errors/test-live-distinct, design/interaction/constraints-over-errors, design/interaction/show-consequence-before-commit, design/usability/size-targets-by-importance"
  updated: "2026-11-28"
---

# Error Prevention

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

It's not user error, it's design error. When people do the wrong thing, the screen either let their hands slip or let them build a wrong picture of what would happen.

## When to apply

- Any action that deletes, cancels, sends, publishes, pays, transfers, bulk-edits, or changes roles or access.
- Admin tools with test and live, or staging and production, modes.
- Post-incident reviews where "the user clicked the wrong thing".

## Principles

1. **Diagnose first: slip or mistake?** A *slip* is the right intention with the wrong action (a habitual tap, or a mode error). Fix it with layout, spacing, distinct looks and undo. A *mistake* is a wrong intention from a wrong mental model. Fix it with clearer models, feedback, and showing the consequence.
2. **Prevent, then undo, then confirm.** Remove the error-prone condition, or constrain the input. Otherwise make the action reversible (an undo toast, scheduled deletion, a grace period, archive instead of delete). Confirm only what truly can't be undone.
3. **Constraints beat error messages.** Make invalid choices impossible, and show why a disabled option is disabled.
4. **Show the consequence before commit.** Actions that move money, change access or affect many people display their concrete effect (amounts, counts, names) on the confirming screen. Reviews and approvals only work if the reviewer can see this.
5. **Confirmations name the specific consequence.** Never a bare "Are you sure?". Use the striking detail ("Delete *acme-prod* and its 1,204 documents?"), and for the gravest actions, type-to-confirm with a button that names the action.
6. **Place risk away from habit.** Destructive actions are smaller, and spatially separate from the frequent action (Fitts's law in reverse).
7. **Test and live look physically different.** A persistent colored bar or banner. Never put test and live one dropdown apart.

## Process

1. List every destructive or irreversible action in scope.
2. For each, ask in order: *Can it be prevented? Can it be undone? If not, what is the specific consequence?*
3. Pick the treatment, and write the consequence text with real variables (count, names, amount).
4. Check placement: is it away from the frequent action, and visually distinct?
5. Check for modes: does the same control behave differently in some state? Make the state visible, or remove the mode.
6. For money or access, design the review screen around the consequence, not the input fields.

## Checklist

- [ ] Every destructive action is prevented, undoable, or confirmed with specifics, in that order of preference.
- [ ] No generic "Are you sure?" dialogs remain.
- [ ] Consequences show real numbers or names before commit.
- [ ] Disabled options explain why.
- [ ] Destructive controls are separated from frequent ones.
- [ ] Test and live (or staging and production) are unmistakably different on screen.

## Examples

| Action | Treatment |
|---|---|
| Archive a message | Instant, with Undo |
| Delete a project | Scheduled deletion, recoverable for 30 days |
| Remove a member | Name them and their access, restorable for a day |
| Send to all subscribers | "Send *Spring sale* to 12,408 subscribers?" |
| Rotate an API key | List the integrations that will break, and keep the old key valid briefly |
