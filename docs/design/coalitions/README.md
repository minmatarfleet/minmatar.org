# Coalitions, and every agreement in one place

Status: built ([#4278](https://github.com/minmatarfleet/minmatar.org/issues/4278)). The screens are the images in this folder: the site's own code with invented groups, regions, systems, pilots,
terms and numbers. Real agreements never go on GitHub. It builds on [Affiliations](../affiliations/README.md) and on
[agreements with terms for each side](../agreements/README.md). How Affiliations works now: [Affiliations](../../intel/affiliations.md).

Two things were asked for: a cleaner agreements page now that real agreements are saved, and a way to group many alliances under one coalition.

## Agreements

| Part | Live | Approved |
| --- | --- | --- |
| Where you read all of them | Nowhere: open each group | An Agreements tab on Affiliations, `/universe/affiliations/agreements/` |
| A group's tab | A table with a label column, and "No promise" in the gaps | We and They side by side, with pictures, and only what was promised |
| "No promise" | For each kind a side left out | Only when a side promised nothing at all |
| The list's tiles | Leave out "No warmongering" | Say every kind of promise we made |
| Structures | "XL structures and L structures" | "XL and L structures" |
| Dates | With the weekday | "1 Jul" |

**Affiliations has two tabs, Groups and Agreements.** Groups is today's list. Agreements has one row for each agreement the pilot may see:

- Logo and name, We, They, Until. The soonest end date is first, and no end date is last.
- A small lock follows the name when not everyone can see the agreement.
- The whole row opens the group's Agreements tab. There is no other link in it.
- The audience rules are the ones in [agreements](../agreements/README.md). An agreement the pilot can't see has no row, and nothing says it is missing.

**A group's Agreements tab** has We on the left and They on the right, each under its logo.

- What not to shoot is a picture of 88px with its name below. Regions are bold text.
- Until, agreed with, who can see it and Change share the last line.

## Coalitions

A coalition has a name, a standing and its alliances. Its first alliance's logo is its logo.

- **Made from Add group**, with "Make a coalition". Once one alliance is added, those it flies with are offered with their share, and "Add all".
- **One tile and one row.** The tile has the first logo, four small ones and a count. Its alliances leave the list, and search finds them with
  "In <coalition>".
- **One page**, with Overview (its alliances), Agreements, Structures and Notes. "12 alliances" stands where a group has its zKillboard link.
- **One standing and one set of agreements.** They count for every alliance in it. An agreement one of them already had moves to the coalition, and
  the form says so before it is saved.
- **An alliance in it keeps its own page.** It shows the coalition's standing, a link to the coalition, and the coalition's agreement with a link where
  Change would be. "Take out of" is at the bottom.
- **Edit coalition** is at the bottom of its page: name, standing, alliances, and Break up coalition.

Whoever can add a group and change its standing today can do the same for a coalition.

## On a phone

- An agreement's row is stacked: name and Until on one line, then We and They. When both promised the same, it is one line, "Both sides".
- On a group's tab We and They stay side by side. Pictures are 36px with the name beside them.
- A coalition's page shows six alliances, then "Show all 12".
- The form is the site's bottom drawer, with one alliance on each line.

## What it builds on

`StandingList`, `StandingGroup`, `StandingAgreementCard`, `StandingAddGroup`, `StandingFindResults` and `StandingRecordForm` in
`frontend/app/src/components/blocks/affiliations/`, and `backend/intel/standings/`. No shared Rust component or token changes.

New: the Agreements page and its table, the coalition form, and a coalition in the data. `IntelBloc` isn't one: a bloc is a guess from kills, and
a coalition is what a person decided. Blocs only supply the alliances to offer.

## Decided while building

The first four are the answers this design drew or suggested. Each is easy to change.

- **An alliance in a coalition has no standing or agreement of its own.** The coalition's always count.
- **An alliance that leaves has no standing**, until someone gives it one.
- **A pilot who can't see an agreement isn't told there is one.** That goes for the editor too: an agreement they can't see moves to the
  coalition without a word.
- **The "Blue in EVE" warning** names the alliances that differ.
- **Capitals and Recommendations** stay on each alliance's page.
- **Breaking up keeps the agreements**, with every alliance that was in the coalition.
- **A coalition has at least two alliances.** Below that it is broken up instead.
