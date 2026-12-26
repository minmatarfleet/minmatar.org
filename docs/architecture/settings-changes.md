# Settings changes and Undo

Admin › Changes (`/admin/changes/`) lists what was changed on the settings screens: who, when, the old value and the new
one, with Undo. It reads the site's audit log. A settings save adds one `audit.AuditEntry` in the same transaction as the
save, so there is no change without its line and no line without its change.

## Recording a save

`backend/manage_hub/changes.py` has three calls for endpoints:

```python
with saving(request.user, settings, "Buyback settings: surplus"):
    settings.save()

added(request.user, item, "Buyback item added: Tritanium")    # after the create
removed(request.user, item, "Buyback item removed: Tritanium")  # before the delete, in the same transaction
```

`saving` reads the row before and after the block and records only the fields that moved; nothing moved, nothing is recorded.

`SETTINGS` in `backend/manage_hub/settings_list.py` has one row for each model (or `Model#kind` when two screens edit the
same one): its screen, its title in the list, the fields that count, and what Undo may do. **A new field on a settings screen
has to be added there**, or its change isn't recorded.

A save that Undo can't take back passes its screen to `audit.helpers.record_change(user, summary, screen="...")`. It is listed
with the summary only. A save that also calls Discord adds its line after Discord has answered, outside the save's transaction.

## Who sees a change

The people who can open its screen. A change to one corporation or tribe group is seen by the people who run it. Superusers
see all of them. Where a screen hides some of its rows from the people who open it, `visible_rows` hides the changes to those
rows too, and they can't be undone (delivery locations follow the structure browser's audiences). Someone who runs only the
campaign they created changes it on its own page: the list is for people who can open the campaigns screen. The API is `GET /api/manage/changes` and `POST /api/manage/changes/{id}/undo`.

A change made with an assistant names it, who asked and who approved (`AuditEntry.assistant` and `asked_by`):
[assistant-actions.md](assistant-actions.md).

## Undo

- It asks what the setting's own save endpoint asks (`SaveRights` in `changes.py`, `save_feature` in `screens.py`). Seeing
  a change isn't enough: a screen can open for people who may not save on it, such as LP desk staff.
- It writes back only the fields that change moved, and adds a line of its own, which can be undone too.
- It is refused when one of those fields changed again since, when the row is gone, and when it was undone already. The change
  and its row are locked, so two people pressing Undo at once undo it once.
- A row that was added or removed is taken away or put back only where the model's `Setting` allows it.
- What it writes keeps to the screen's rules: `problem` checks the result (an LP corp's prices), and `one_per` keeps a removed
  row out when the same thing was added again (what a hub keeps in stock).
- Side effects count: `kept_fields` are never undone from here (opening a survey pings people), `superuser_fields` only by a
  superuser, and `before_undo` / `after_undo` do what the screen does around its own save.

Not undoable yet, and listed with a summary only: chiefs, ranks and tribe group configuration, a corporation's Discord
(invite, roles, who may stay, followed fleets, forwarding rules), the media channels, corrected structure timers, affiliation rules,
certificates given to pilots, creators' accounts, who a mentor is and whether a class is shown, doctrines and fittings (they have their own history) and Reddit.
