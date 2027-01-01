# Scouting

An FC asks Recon to watch locations and groups for a fleet, a scout pastes the Local they see, and the FC reads who is there (issue #3871). It is the **Scouting** tab on the fleet's page. Until December 2026 this was a separate page, Intel > Tasks, which now leads to the fleets.

## What pilots see

- **The FC asks.** "What should Recon watch?" offers up to six locations (structure timers from 2 hours before to 6 hours after the start, structures marked as targets, all within 10 jumps of the form-up, and the form-up itself) and the four groups intel saw most, plus a box for any other system or alliance. Requests can be added any time; the cross takes one back until something was reported on it.
- **Recon takes one**, pastes Local, adds a line for the FC if they want, and sends it. For a group they also say where. **Nobody there** (for a group **No sign of them**) sends an empty report. **Hand back** gives it to someone else. They can send an update as often as they like.
- **The FC reads** a card per location: hostiles of everyone in Local, whose they are, and the last three counts. A watched group's card says how many of them are in which system, counted from every report of the fleet. "No sign of them" takes back what that scout saw before, not what others report. New reports show within a minute, unless a form is open.
- **Counting a group's capitals** is a request of its own (issue #4246). "Count their capitals" offers up to four groups whose capital pilots we track ([capital intel](../intel/capital-intel.md)): owners of the timers and targets offered, then the ones counted last, then the ones intel sees most. Until a scout reports, the card shows the last fleet's count; then this fleet's, next to up to three earlier ones, and what the pilots were seen flying.

## The rules

| | |
| --- | --- |
| Who asks | The fleet's FC and Strategic FCs (`fleets.manage_any`) |
| Who scouts | Recon (`intel.tasks`, by default the members of `intel.scouts`) who can see the fleet. A private fleet: only the ones invited |
| Who reads | Both. Nobody else has the tab |
| Until when | The fleet is complete, cancelled, or started more than 24 hours ago |
| A claim | One scout holds a request until the fleet. It opens again when they hand it back, or when a reminder finds they left Recon or can't see the fleet any more. The FC can't free it once there is a report |
| Who sees capital counts | Of those, only who may see capital intel (`intel.capitals`: Fleet Commanders and Recon). Others don't see the request on the tab. Recon's post names it, without the count where more than Recon reads the channel. Counts of an earlier fleet show only to who may see that fleet |
| A capital pilot | Someone in Local who has flown or lost a capital, in our records, and is in that alliance now. When ESI doesn't answer, by name |
| Hostile | Amarr militia, any alliance this fleet asked Recon to watch, and any group in a bloc that intel tracks ([affiliations](../intel/affiliations.md), also a group that is only likely in it), except our own bloc, blocs led from the Minmatar militia and pilots enlisted in it |
| Friendly | Our alliance and Minmatar militia. Everyone else is neutral |
| A timer or target | Named only to pilots who may see it. Others see the system |
| Limits | 50 requests a fleet, 500 characters a note. Local only: a d-scan is refused |

When ESI doesn't answer, or knows less than half of the pilots, the report is saved with the number of pilots and no sides.

## Discord

- **Recon's channel** (the group's, else its tribe's) has one post for each fleet, with everything the FC asked for: names only, never a structure or a timer. It is edited as things change, and says who is on what and what they found. The scout's note stays in the FC's direct message. The tribe's channel has more readers, so there it says that a scout reported, not what they saw.
- **Take** sits beside each request without a scout (one menu when there are more than ten). The scout gets a private answer with **Send Local**, which opens the tab, and **Hand back**.
- **"Ping them now"** deletes the post and posts it again at the bottom with Recon's role, because an edit notifies nobody. Without it the ask is a quiet edit.
- **When the fleet is over** the buttons go and the results stay. With no results the post is deleted. A deleted fleet takes its post along.
- Nothing is posted for private and members-only fleets, or when Recon has no channel. The FC's tab says so.
- **Reminders.** They follow the fleet's time when it moves, and one that had already passed when the FC first asked isn't sent. The times are constants at the top of `backend/fleets/helpers/scouting_post.py`.

  | Before form-up | To whom | Only when |
  | --- | --- | --- |
  | 24 hours, 2 hours | Recon's channel, with a ping: the post moves to the bottom and says how many still need a scout | A request has no scout, and Recon wasn't pinged for this fleet in the last hour |
  | 30 minutes | A direct message (`fleets.scout_reminder`) to each scout, with what they hold; also for a private fleet | They haven't sent that one in the last 30 minutes |

- **The FC** gets `fleets.scout_report` for each report: hostiles, the three biggest groups, the scout's line and **Open scouting**. Not for their own reports.

## Setup

Give the Recon group its Discord channel and role in the group's settings. Pilots apply to Recon like to any other group. FCs need nothing.

## How it works

- `backend/fleets/helpers/scouting.py` has the rules, `scouting_options.py` what is offered and how a typed name is found, `scouting_view.py` what the tab shows. The endpoints are `/api/fleets/{id}/scouting` and below, and answer with the whole tab.
- `EveFleetScoutRequest` holds what was asked and who has it; `EveFleetScoutReport` one Local list, counted when it was sent. Reports are not `IntelReport`s, so scouting for a private fleet can't be found from the intel pages.
- `EveFleetScoutRequest.count_capitals` makes it a count of capitals, so a fleet can ask for a group and for its capitals. The report then also keeps the pilots found (`capitals`) and how many the group had active (`capitals_active`). `scouted_capitals.py` counts them and finds earlier fleets' counts.
- `EveFleetScoutPost` holds the fleet's message in Discord. `scouting_post.py` keeps it right (the "Stored Discord message" pattern) and `scouting_message.py` lays it out in Discord's Components V2: at most 40 components and 4,000 characters, no `content` or `embeds`.
- Asking, taking, handing back and reporting queue `fleets.tasks.sync_scout_post`. `fleets.tasks.look_after_scouting` runs each minute: it sends the reminders that are due and queues a post that no longer matches (the fleet moved, ended or changed name, or an edit failed). It calls Discord only when the post would change.
- When Discord refuses the post, or may have posted it without answering, it is left alone until the next ask or reminder. A post someone deleted comes back with the next change.
- The buttons are answered by `bot/app/fleet_scouting/` through `POST /api/fleets/scouting/{request_id}/discord-claim`, with the same rules as the tab.
- ESI: sending Local costs the same calls as sharing Local on `/dscan/` (names, then affiliations, up to 1,000 a call). Typing a name we don't know costs one lookup.
- The website has it in `frontend/app/src/pages/partials/fleet_scouting_component.astro` and the `FleetScout*` components.
