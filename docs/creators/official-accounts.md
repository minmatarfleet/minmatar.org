# Minmatar Fleet's own creator accounts

The alliance's YouTube, Twitch and Reddit accounts aren't tied to one pilot. They belong to the `minmatar-fleet`
service user (`backend/creators/official.py`), which can't log in. The hyphen matters: site usernames come from
Discord, which allows only `[a-z0-9_.]`, so no pilot can hold the name, and `official_user()` refuses any active or
Discord-linked account that does. Its videos and posts go into the creator feed and
`/alliance/content` like any creator's, and the posts they're imported as show "Minmatar Fleet" as the author.

Once linked, a member can't move an official YouTube or Twitch account to their own profile by connecting it from
their account page: the OAuth callback refuses with `identity_taken`. Relinking Reddit to a different name drops the
old name's tracked posts.

## Linking them

Only superusers can link them, in the Django admin at **Creators → Creator accounts**. The "Minmatar Fleet accounts"
panel at the top lists each provider:

- **YouTube / Twitch**: press **Link** and sign in as the alliance's account (not your own) when Google or Twitch asks.
  The callback brings you back to the admin.
- **Reddit**: the username defaults to `MinmatarFleet`. Its public posts are polled with no OAuth.

Relinking replaces the account for that provider. If a member had linked the alliance's account as their own, linking it
here moves it to the service user. For Reddit it keeps its posts. For YouTube and Twitch the member's link is removed
and the next sync pulls the videos again.

Moderators (`creators.moderate`) see these accounts on the creator moderation page with "Minmatar Fleet" as the owner,
and can suspend them or hide and feature items like any other account.

## Posting to them

Linking here lets the site **read** the official channel. **Uploading** member videos to it, and posting screenshots
to the alliance Instagram, is a separate sign-in on `/media/setup/` with its own scopes and an encrypted token
([../media/README.md](../media/README.md)). Videos made public there are announced in the official YouTube account's
Discord channel set on this account (the setup page's Discord step writes the same field).

