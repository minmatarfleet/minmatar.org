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
| `--overwrites-from <slug>` | Before anyone's role changes, copy every Discord channel permission overwrite that names that `--from` tribe's role onto the target's role (same allow and deny bits). The old overwrite stays. If the channel list can't be read or any copy fails, the command stops before moving anyone; fix it (or copy it by hand) and run the same command again. |
| `--restore-target` | Restore the target if it is archived: used to move groups back. |
| `--archive-empty` | Archive a `--from` tribe left with no groups: its chief seat and pending tribe-chief offers close. Its auth group and Discord role stay. |

For each pilot with any membership in a moved group, the tribe roles of the
target and the `--from` tribes are set from their active memberships after
the move: they gain the target's role if active in a moved group, and lose
a source's role if they hold no active membership left there. Pilots in no
moved group are not touched. Roles change through `user.groups`, so Discord
sync runs; one pilot's Discord failure is reported and leaves that pilot as
they were. Discord calls go through `DiscordClient`, one at a time: at most
5 a second, waiting out Discord's `Retry-After` on a 429 (up to 8 tries per
call). The command prints each change as it happens and ends with a count of
role adds, removes and failures. It is idempotent: run the same command
again to retry what failed.
Chief volunteer offers for a moved group follow it to the target.

After a move:

- The hourly `ensure_tribe_chiefs_have_group_memberships` task makes the
  target's chief an active member of every group in it. The dry run notes
  which groups that adds.
- Channel permissions: with `--overwrites-from`, the target's role already
  has every channel the old role had. Other Discord settings that name the
  old role (AutoMod, onboarding, bots outside this site) are not touched.
- The tribe About pages rebuild on their hourly warm-up.
- Re-export the reference fixtures (`export_reference_fixtures`) so local
  data matches.

To undo, run the command with `--to` the old tribe, `--from` the new one
and `--restore-target`, once for each tribe the groups came from. The old
role's channel overwrites were never removed, so access comes back with the
roles.

## Combat (December 2026)

Combat took the capital groups from Capitals and the fleet groups from
Pulse; Capitals was archived:

```bash
python3 manage.py move_tribe_groups --to combat --create-name Combat \
  --from capitals --from pulse \
  --codes capitals.dreads capitals.carriers capitals.faxes \
    pulse.fleet-commanders pulse.readiness pulse.tournaments pulse.fishermen \
  --chief rat.sputin --channel-from capitals --overwrites-from capitals \
  --archive-empty
```

Undo:

```bash
python3 manage.py move_tribe_groups --to capitals --from combat \
  --codes capitals.dreads capitals.carriers capitals.faxes \
  --chief rat.sputin --channel-from combat --restore-target --apply
python3 manage.py move_tribe_groups --to pulse --from combat \
  --codes pulse.fleet-commanders pulse.readiness pulse.tournaments \
    pulse.fishermen --archive-empty --apply
```

## Support (December 2026)

Support took Intel's Scouts group (renamed Recon) and Readiness from Combat,
Intel was archived, and Tournaments went back to Pulse:

```bash
python3 manage.py move_tribe_groups --to pulse --from combat \
  --codes pulse.tournaments --apply
python3 manage.py move_tribe_groups --to support --create-name Support \
  --from intel --from combat --codes intel.scouts pulse.readiness \
  --archive-empty --apply
```

Then Scouts was renamed Recon, and Diplomacy and Structures were created in
Support, with the site's tribe tools (`tribes.helpers.structure`, the same
calls the tribe admin pages make). Migration `tribes.0063_support_tribe`
makes fresh databases match and fills in descriptions that are blank; it
makes no auth groups or Discord roles.

Undo:

```bash
python3 manage.py move_tribe_groups --to combat --from pulse \
  --codes pulse.tournaments --apply
python3 manage.py move_tribe_groups --to intel --from support \
  --codes intel.scouts --restore-target --apply
python3 manage.py move_tribe_groups --to combat --from support \
  --codes pulse.readiness --archive-empty --apply
```
