# Fleet scouting: what changed, and how it is built up

Status: built ([#3871](https://github.com/minmatarfleet/minmatar.org/issues/3871)). The posts in Discord have a newer design: [scouting posts](../scouting-posts/README.md). The screens are the images in this folder. Sizes are measured on the boards,
in pixels: use the nearest token, not the number. The alliances are real. Every pilot, fleet, timer and count is made up.

Scouting is something a fleet asks for. It moves from **Intel > Tasks** to a **Scouting** tab on the fleet page: the FC asks, a
Recon pilot takes it, and what they found shows on the same tab.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| What can be asked for | Systems and structures | Locations or groups | An FC often wants to know where an alliance is, not only who is in a system |
| What a scout sends | Local, d-scan, hulls, structure state and timer | Local, and a note if they want | Ship scans are done live during the fleet |
| Where Recon sees requests | A "Scouting needed" list on the Fleets page too | Only the fleet's own page | One place |
| How Recon hears about it | The list, and a Discord post | The Discord post, in the channel the Recon group already has in its settings | The group owns its channel, so there is nothing new to set |
| Tabs | "Form up" on Checklist, a count on Scouting, a dot on More | No badges | They weren't liked, including the one that is live today |
| Alliances | Made-up ones | Real ones with their logos | Made-up logos made the screens hard to judge |

## Structure

**Who sees the tab.** The fleet's FC, Strategic FCs and Recon. Nobody else.

**The FC, nothing asked yet.** "What should Recon watch?": three location cards (the timer or target near the fleet, and where it
forms up), four alliance cards, one box for another location or group, then Ask Recon and "Ping them now".

**The FC, waiting.** One row for each request, with the scout's portrait once someone takes it and a cross to take it back. "Ask for
more" opens the form again. Twelve requests go in two columns without second lines.

**Recon.** The same rows with Take. The request they hold is a form on top: Paste Local, a note, Send to the FC, "Nobody there" (or
"No sign of them" for a group) and Hand back. A group also asks "Where are they?".

**What was found.** One card for each location: hostile pilots of everyone in Local, a bar of friendly, neutral and hostile, the
note, the hostile count over time, the alliances with their logos, and a link to every pilot. A watched group has its own card with
the pilots seen in each system.

**Phone.** The same parts in a different structure:

| Desktop | Phone |
| --- | --- |
| Location and alliance cards side by side | One column of rows, with the tick box on the right |
| Alliances in five columns | One row each, the count on the right |
| Hostile count over time beside the bar | Under it, at full width |
| Scout's name and portrait | Portrait and time only |
| Buttons side by side | Full width, one under the other |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Inside a card | 24 | 16 |
| Row height | 76 | 72 |
| Pictures and logos in a row | 56 | 56, and 40 in a result |
| Between cards | 16 | 16 |

- Hostile is `--fleet-red`, friendly is `--alliance-blue` and neutral is a grey.
- Pictures sit inside the row's padding and never touch the edge of the card or each other.
- Ask Recon and Send to the FC are the only red buttons on their screens.

## Discord

- **To Recon** (since replaced by [one post for each fleet](../scouting-posts/README.md)): one post for each time an FC asks. It has the fleet, what to watch, the FC and the form-up time, and one button. It
  never names a structure. "Ping them now" mentions Recon's role.
- **To the FC:** a direct message for each report, with the hostile count, the largest alliances and the note.

## What the site has to build on, and what it lacks

- **Channel and role:** `TribeGroup.effective_discord_channel_id` for `intel.scouts` (its own channel, or its tribe's when it has
  none) and `group_role_mention`. The old task posts already went there.
- **Requests:** the old `IntelTask` (since removed) had claims, hand back and the 24-hour lapse, but no link to a fleet and no group to watch.
- **Reading Local:** `intel/services/local.py` counts friendly, neutral and hostile pilots by alliance.
- **Groups to pick from:** `IntelBloc` and its affiliations.
- **The tab:** `SectionTabs` in `FleetDetails.astro`.
- **Counts over time:** the reports are saved, but nothing puts those of one system together.
