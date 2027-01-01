# Dual citizens

A dual citizen also flies in another group. Being one is fine: we only ask for the character they fly there (#4232).
The word on the site is **dual citizen**, and the character is their **dual citizen character**.

The flag only asks. Nothing is locked, no role or tag changes, and their main stays their main. It lives in
`backend/dual_citizens/`: one `DualCitizenFlag` a time for each pilot, and the ended ones stay as history.

## Who gets flagged

- An applicant who answers Yes to "Are you a dual citizen?" on a corporation application (`dual_citizen` in
  `POST /api/applications/corporations/{id}`).
- A pilot a leader or recruiter flags, with a reason only leaders and recruiters read.

`helpers.flag_pilot` turns it on and sends one DM (`dual_citizens.flagged`). There are no reminders.

## The ask

While the flag is on and no character is linked, `/account/` shows `DualCitizenBlock` above the characters, counted as
one thing to fix. `GET /api/dual-citizens/me` is what it reads. It never includes who flagged them or why.

- **A character already on the account** in another group is offered first ("Is Ivo Marr your dual citizen character?").
  Characters in NPC corporations aren't. Nor is the main of someone with no character with us yet: an applicant's main
  is usually still in the corporation they are leaving.
- **Log in with EVE** goes through the ordinary add-character login with `dual_citizen=true`, which always asks for
  public scopes only. `login.py` checks with EVE where the character is before anything is saved, and answers in the
  address: `error=dual_citizen_ours`, `error=dual_citizen_not_checked`, or `dual_citizen=linked`.
- **I'm not a dual citizen** sends the pilot's words to their CEO (`dual_citizens.not_one`), once for each flag. The ask
  stays until a leader removes the flag.

The linked character keeps public scopes. A wider login that still works is kept, because the callback never swaps a
login for a narrower one. It doesn't count as needing more access, and can be changed but not removed while linked.

## When it ends

- A leader removes the flag.
- The linked character joins us (`end_if_joined`, called when affiliations are refreshed from EVE).

A linked character that moves to another account no longer counts, and the page asks again.
