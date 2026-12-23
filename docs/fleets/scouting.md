# Scouting

An FC asks Recon to watch locations and groups for a fleet, a scout pastes the Local they see, and the FC reads who is there (issue #3871). It is the **Scouting** tab on the fleet's page. Until December 2026 this was a separate page, Intel > Tasks, which now leads to the fleets.

## What pilots see

- **The FC asks.** "What should Recon watch?" offers up to six locations (structure timers from 2 hours before to 6 hours after the start, structures marked as targets, all within 10 jumps of the form-up, and the form-up itself) and the four groups intel saw most, plus a box for any other system or alliance. Requests can be added any time; the cross takes one back until something was reported on it.
- **Recon takes one**, pastes Local, adds a line for the FC if they want, and sends it. For a group they also say where. **Nobody there** (for a group **No sign of them**) sends an empty report. **Hand back** gives it to someone else. They can send an update as often as they like.
- **The FC reads** a card per location: hostiles of everyone in Local, whose they are, and the last three counts. A watched group's card says how many of them are in which system, counted from every report of the fleet. "No sign of them" takes back what that scout saw before, not what others report. New reports show within a minute, unless a form is open.

## The rules

| | |
| --- | --- |
| Who asks | The fleet's FC and Strategic FCs (`fleets.manage_any`) |
| Who scouts | Recon (`intel.tasks`, by default the members of `intel.scouts`) who can see the fleet. A private fleet: only the ones invited |
| Who reads | Both. Nobody else has the tab |
| Until when | The fleet is complete, cancelled, or started more than 24 hours ago |
| A claim | One scout holds a request. It lapses 24 hours after they took it or last reported |
| Hostile | Amarr militia, any alliance this fleet asked Recon to watch, and any group in a bloc that intel tracks ([affiliations](../intel/affiliations.md), also a group that is only likely in it), except our own bloc, blocs led from the Minmatar militia and pilots enlisted in it |
| Friendly | Our alliance and Minmatar militia. Everyone else is neutral |
| A timer or target | Named only to pilots who may see it. Others see the system |
| Limits | 50 requests a fleet, 500 characters a note. Local only: a d-scan is refused |

When ESI doesn't answer, or knows less than half of the pilots, the report is saved with the number of pilots and no sides.

## Discord

- **Recon's channel** (the group's, else its tribe's) gets one post for each time the FC asks, with the names of what to watch, never a structure or a timer, and a **Take one** button. It pings Recon's role when the FC ticked "Ping them now". It is never edited: the tab shows what is taken.
- Nothing is posted for private and members-only fleets, or when Recon has no channel. The FC's tab says so.
- **The FC** gets `fleets.scout_report` for each report: hostiles, the three biggest groups, the scout's line and **Open scouting**. Not for their own reports.

## Setup

Give the Recon group its Discord channel and role in the group's settings. Pilots apply to Recon like to any other group. FCs need nothing.

## How it works

- `backend/fleets/helpers/scouting.py` has the rules, `scouting_options.py` what is offered and how a typed name is found, `scouting_view.py` what the tab shows. The endpoints are `/api/fleets/{id}/scouting` and below, and answer with the whole tab.
- `EveFleetScoutRequest` holds what was asked and who has it; `EveFleetScoutReport` one Local list, counted when it was sent. Reports are not `IntelReport`s, so scouting for a private fleet can't be found from the intel pages.
- Nothing runs on a schedule: a lapsed claim and an ended fleet are worked out when someone looks.
- ESI: sending Local costs the same calls as sharing Local on `/dscan/` (names, then affiliations, up to 1,000 a call). Typing a name we don't know costs one lookup.
- The website has it in `frontend/app/src/pages/partials/fleet_scouting_component.astro` and the `FleetScout*` components.
