# EVE mail

An EVE mail reaches any character, also one whose owner has never used the site or Discord. Use it to invite people and
to tell them something they would otherwise miss. Mails come from the notifications mail character
(`NOTIFICATIONS_EVE_MAIL_CHARACTER_ID`).

## Which call

| Who it is for | Call | What they get |
| --- | --- | --- |
| Someone on the site | `notify_user(user, KEY, context)` | Every channel they left on for that type, EVE mail among them, at their main |
| A character nobody on the site owns | `mail_character(character_id, KEY, context, key=...)` in `backend/notifications/eve_mail.py` | One EVE mail at that character |

Both send the same registered type ([adding a notification](adding-a-notification.md)), so the mail is written once.
When you can't tell which it is, look for the character's owner first, as
`backend/campaigns/services/roles.py` (`notify`) does.

## Adding a mail

1. **Register the type** and return `subject` and `eve_mail_body` from `render`. Build the body with the helpers, which escape what
   people typed, because the EVE client renders HTML:

   ```python
   from notifications import eve_mail

   "eve_mail_body": eve_mail.body([
       f"o7 {eve_mail.text(ctx['character_name'])},",
       f"{eve_mail.text(ctx['inviter'])} added you to {eve_mail.text(ctx['name'])}.",
       eve_mail.link(eve_mail.sign_in_url("/fleets/12/"), "Sign in to see it"),
   ])
   ```

   List `NotificationChannel.EVE_MAIL` in `channels` only when people on the site should be able to get it too. An
   invite leaves it out: someone on the site gets Discord and web push, and only someone who isn't gets mailed. Such a
   type needs a `mail_context` (step 3).

   Say who added them, to what, what they can do there, and where to go. `sign_in_url(path)` takes someone new through
   the Discord sign-in and EVE's login, which adds their character, and ends on `path`.

2. **Send it** after the change is saved:

   ```python
   eve_mail.mail_character(character_id, KEY, {"fleet_id": 12}, key=f"{KEY}:12:{character_id}")
   ```

   `key` names the mail. It goes out once however often you ask, or at most once an hour with `again=True` (a "Mail
   again" button). Returns False when nothing was queued. It never raises because the queue is down.

3. **Look up what it says when it is sent**, when the facts can change or cost a Discord or ESI call: give the type
   `mail_context=fn`. It gets `(character_id, context)` in the worker and returns what `render` needs, or None when the
   mail is no longer wanted (the invite was taken back).

4. **Show it on the page** with `eve_mail.states(keys)`: `sending`, `mailed_at` and `error` (a sentence to show as it
   is). Settings → Coordinators of a campaign is the example.

5. **Give the person inviting a switch**, on by default, when they are the one causing the mail (`send_mail` on
   `POST /api/campaigns/{slug}/roles/{kind}/members`).

## What happens to a mail

`CharacterMail` holds one row per `key`; `notifications.tasks.deliver_character_mail` sends it through the same rate
bucket as every other EVE mail. A failure worth retrying is tried six more times over half an hour. EVE refuses a mail to
someone who charges strangers for it (CSPA); that is never retried, and the row says so. If the character's owner has
signed in by then, nothing is sent.

Example: campaign invites, `backend/campaigns/services/invite_mail.py` and
`backend/notifications/types/campaigns.py`.
