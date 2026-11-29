---
id: design/interaction/show-consequence-before-commit
title: Show the consequence before commit
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-error-prevention]
hooks: []
updated: 2026-11-28
---

# Show the consequence before commit

> **Rule:** Before any action that moves money, changes access or affects many people, show its concrete effect (amounts, counts, names) on the screen where it's confirmed.

People act on their **conceptual model**: their simplified story of how the system works, built from what the interface shows them. When that model is wrong, the only safeguard is a screen that shows the actual outcome before it happens. Norman calls the distance between what a system did and what the user can perceive the *gulf of evaluation*.

The Citibank/Revlon payment error (2020) is the textbook case. Several trained reviewers approved a screen of cryptically named checkboxes, believing they were sending a small interest payment, and about $894 million went out instead. The screen never showed the amount about to leave.

## Why it works

Reviews, approvals and "four-eyes" controls only work if the reviewers can see the consequence. People perceive what they expect, so without concrete numbers their eyes confirm their assumptions.

## When it doesn't apply

Routine, low-stakes, reversible actions don't need a consequence summary. Use it where mistakes are expensive or hard to undo.

## Example

A bulk email tool's Send screen: "Send *Spring sale* to **12,408 subscribers** in *All customers*? 3 segments excluded." A team admin's role change: "Remove *Ana Ruiz* from **4 projects** and revoke access to *Billing*."

## Go deeper

- Original idea: Don Norman, *The Design of Everyday Things* (conceptual models, gulf of evaluation); Jeff Johnson, *Designing with the Mind in Mind*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapters 7 and 8.

## Related

- [Confirmations name the specific consequence](../errors/specific-confirmations.md)
- [Slips and mistakes need different fixes](../errors/slips-vs-mistakes.md)
