# Moving groups to another tribe

A tribe group can move to another tribe without losing anything. It moves
as a row: memberships and their history, characters, ranks, invitations,
events, hosted fleets and posts, its external server binding and its own
auth group (its `Tribe Group - <Name>` Discord role) all stay on it. Its
`code` never changes, so reports (`tribes/reports/registry.py`), pilot
features, town hall bindings and saved Metabase questions keep working.
Group ids don't change either, so old links such as
`/alliance/tribes/1/1/` redirect to the group's new tribe
(`frontend/app/src/helpers/tribe_group_home.ts`).

Code that means "a capital pilot" keys on the capital group codes
(`tribes.helpers.group_code.CAPITAL_GROUP_CODES`), not on a tribe slug:
capitals voice (`voice/access.py`) and the capital line on a tribe's page
(`tribes/helpers/about.py`).

## The command

`manage.py move_tribe_groups` (`tribes/helpers/move_groups.py`) is a dry
run unless `--apply` is given, and prints every change it makes or would
make.

| Option | Does |
| --- | --- |
| `--to <slug>` | The target tribe. Refused if it is archived: restore it first. |
| `--create-name <Name>` | Create the target if it is missing, with a `Tribe - <Name>` auth group. The Discord signal makes its role. A name any auth group or Discord role already has is refused. |
| `--codes <code> ...` | The groups to move. |
| `--from <slug>` | A tribe the groups come from (repeat). Every group must be in a `--from` tribe or already in the target. |
| `--chief <username>` | Set the target's chief, if it has none. |
| `--channel-from <slug>` | The target takes that tribe's announcement channel (the source's is cleared). |
| `--archive-empty` | Archive a `--from` tribe left with no groups: its chief seat and pending tribe-chief offers close. Its auth group and Discord role stay. |

For each pilot with any membership in a moved group, the tribe roles of the
target and the `--from` tribes are set from their active memberships after
the move: they gain the target's role if active in a moved group, and lose
a source's role if they hold no active membership left there. Pilots in no
moved group are not touched. Roles change through `user.groups`, so Discord
sync runs; one pilot's Discord failure is reported and leaves that pilot as
they were. The command is idempotent: run the same command again to retry.
Chief volunteer offers for a moved group follow it to the target.

After a move:

- The hourly `ensure_tribe_chiefs_have_group_memberships` task makes the
  target's chief an active member of every group in it. The dry run notes
  which groups that adds.
- Discord channel permission overwrites are not managed by the site. Any
  channel opened to the old tribe role needs the new role, by hand.
- The tribe About pages rebuild on their hourly warm-up.
- Re-export the reference fixtures (`export_reference_fixtures`) so local
  data matches.

To undo, restore the old tribe on its page and run the command again with
`--to` the old tribe and `--from` the new one, once for each tribe the
groups came from.

## Combat (December 2026)

Combat took the capital groups from Capitals and the fleet groups from
Pulse; Capitals was archived:

```bash
python3 manage.py move_tribe_groups --to combat --create-name Combat \
  --from capitals --from pulse \
  --codes capitals.dreads capitals.carriers capitals.faxes \
    pulse.fleet-commanders pulse.readiness pulse.tournaments pulse.fishermen \
  --chief rat.sputin --channel-from capitals --archive-empty
```
