# Scouting posts in Discord

Status: built ([#4188](https://github.com/minmatarfleet/minmatar.org/issues/4188)), without the alliance logos in the text. How it works now: [docs/fleets/scouting.md](../../fleets/scouting.md). It replaces the Discord part of [the Scouting tab's design](../fleet-scouting/README.md). The
rules of scouting itself are in [docs/fleets/scouting.md](../../fleets/scouting.md). Every fleet, pilot, system and count on the screens
is made up. The alliances are real.

A fleet has one post in Recon's channel. It holds every ask, scouts take them there, and it stays up to date until the fleet ends.

![Today's posts, the one post for a fleet, and what a scout sees after Take](post.webp)

![Reports coming in, an ask added with a ping, and the fleet over](updates.webp)

![The reminders a day, two hours and half an hour before](reminders.webp)

![More than ten asks, and the two refusals](cases.webp)

![The same on a phone](phone.webp)

## How it behaves

| When | What happens |
| --- | --- |
| The FC asks for the first time | The post goes up. It pings Recon when "Ping them now" is ticked |
| The FC asks for more | The same post is edited. With "Ping them now" it is deleted and posted again at the bottom, because an edit notifies nobody |
| A scout presses Take | The post says who is on it. The scout gets a private reply with **Send Local** (the fleet's Scouting tab) and **Hand back** |
| Someone else had it, or the presser isn't Recon | A private line says so |
| A report comes in | The row shows the hostile count, who sent it and how long ago. The note stays in the FC's direct message |
| An ask is handed back or taken back | The post is edited. A claim lasts until the fleet |
| The fleet's name, FC, time or doctrine changes | The post is edited, and reminders follow the new time |
| The fleet ends or is cancelled | The buttons go, asks nobody reported on go, and the results stay. With no results the post is deleted |

Private and members-only fleets still post nothing.

## Reminders

| Before form-up | To whom | Only when |
| --- | --- | --- |
| 24 hours | Recon's channel, with a ping: the post moves to the bottom and says how many still need a scout | An ask has no scout |
| 2 hours | The same | An ask still has no scout |
| 30 minutes | A direct message to each scout, with what they hold | They haven't sent that one in the last 30 minutes |

- A channel reminder is skipped when Recon was pinged for the fleet in the hour before it.
- A fleet posted late gets only the reminders still ahead of it.
- Reminders ping even when the FC left "Ping them now" unticked: that box is about the moment of asking.

## What a row says

| State | Bold | Then | Under it | Right |
| --- | --- | --- | --- | --- |
| Nobody on it | System, or alliance and its logo | | Region, or "Where are they?" | Take |
| Taken | The same | | "@scout is on it" | |
| Reported, a system | System | "212 hostile" or "nobody there" | "@scout, 12 minutes ago" | |
| Reported, an alliance | Alliance | "41 in Vard" or "no sign of them" | The same | |

Asks without a scout are on top, the rest under a line. The picture is the first ship of the fleet's doctrine, or the FC's portrait
when there is no doctrine. Names mention the scouts without notifying them.

## What it builds on, and what is new

- **Editing a stored post** is the "Stored Discord message" pattern (`backend/fleets/helpers/aar_post.py`): store the channel and
  message id for the fleet, with one sender at a time. The bot's outbox sends and forgets, so it isn't enough.
- **Buttons the bot answers:** `bot/app/fleet_coming/` signs a pilot up from a fleet's ping in the same way.
- **The direct message** is a notification type beside `fleets.scout_report`, so pilots can turn it off.
- **New: Discord's Components V2.** A button beside each row needs it, and an ordinary embed can't do it. It is built in `backend/fleets/helpers/scouting_message.py`. Such a
  message can't also have `content` or `embeds`, can't be changed back, and holds
  [40 components and 4,000 characters](https://docs.discord.com/developers/components/reference). A row with a button is three
  components, so more than ten open asks become names and one menu, which holds 25.
- **New: logos in the text** have to be uploaded as the bot's own emoji. Without them the row is the alliance's name.
- **New: something on a schedule.** The reminders need it.
- **Relative times** ("in 3 days", "12 minutes ago") are Discord's own timestamps, and count without an edit.
- **Who reads the counts:** Recon's own channel is private. When the group has no channel, posts go to its tribe's, which more people
  can read: leave the counts out there.
