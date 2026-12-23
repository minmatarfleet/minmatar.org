# Pilot achievements

Every pilot earns stamps for the deployments they fought in, the roles they flew in fleets, and the weeks they were our
top pilot. They show on `/account/` (the Achievements tab, and the three best in the header) and on the pilot's own page,
`/alliance/pilots/<main character id>/`. The approved design is in
[design/pilot-achievements/](design/pilot-achievements/README.md).

| Part | Where |
| --- | --- |
| What counts, milestones, ships per role | `backend/achievements/constants.py` |
| Deployments and their dates | `backend/achievements/helpers/deployments.py` |
| Snapshots, rebuilt every 3 hours | `achievements.tasks.refresh_achievements` |
| Weekly tops, once a day | `achievements.tasks.close_weekly_tops` |
| API | `/api/achievements/me`, `/pilots/{character_id}`, `/pilots/{character_id}/deployments/{code}` |
| Pictures and which stamp uses which | `frontend/app/public/images/achievements/`, `frontend/app/src/data/achievements/stamps.ts` |

## What counts

- **A deployment**: one day fought. A day counts when any of the pilot's characters, flying for the alliance or Associates,
  had a kill or a loss in the area or was in a fleet there. Days begin at 11:00 EVE. The ten pilots with the most days get
  gold paper with their rank. This is not a campaign's "active days", which only covers enlisted pilots.
- **A fleet is in a deployment** when it is linked to the campaign, or when at least a tenth of its pilots were last seen in
  the area.
- **A fleet role**: fleets flown in a ship of that role's guide (`frontend/app/src/data/fleet-roles/`). Damage is every other
  combat ship. Fleet Command is fleets led. The paper goes up at the milestones in `MILESTONES`.
- **Weekly tops**: solo, small gang, fleet, fleet commander, support and capital, across the whole alliance. A week begins on
  Thursday at 11:00 EVE and is decided a day after it ends, so late killmails are in. A tie goes to the pilot with more kills
  that week. A closed week doesn't change. Weeks go back to 18 April 2024, where our killmails start.
- **Campaign awards** (Top Scorer, Plexer, Ever Present) are given when a campaign ends (`campaigns.services.awards`), Ever
  Present a day later, when late killmails are in.
- **Positions held** (Strategic FC, tribe chief, group chief) are cards, not stamps: they are given, and go when the position
  does.

## Who sees what

You always see your own. Another pilot's page is for members who can see tribe rosters (feature `tribes.roster.view`), and
only by the pilot's main: an alt's id answers 404 like an unknown one, so a page never says whose alt a character is. A
campaign that isn't disclosed has no stamp. A login that never flew with us has no page; someone who left keeps theirs if
they fought in a deployment. In their own deployments they see their part, but not the names of the ten who fought most.

## Adding a deployment

1. Draw its stamp, plain and gold ([the stamp files](design/pilot-achievements/README.md#the-stamp-files)): a place, never a ship.
   Save them as `deployment-<code>.webp` and `deployment-<code>-gold.webp`.
2. Add the campaign's slug and the code to `CAMPAIGN_STAMPS`. A campaign without a line there has no stamp.
3. Add the page art to `DEPLOYMENT_COVERS` in `stamps.ts`, and the code to `testing/data/achievement_stamps.test.ts`, which
   checks that every picture exists.

A deployment from before campaigns were on the site goes in `WRITTEN_DEPLOYMENTS`, with its dates and area.
