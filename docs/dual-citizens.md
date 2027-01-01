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

When someone flags a member who has a character in another alliance on their account, that character is
linked right away (`helpers.known_character`) and the DM says which, so there is nothing left to ask. The pilot can change
it. A character in a corporation without an alliance is only suggested, because it is often their own small corporation.
With characters in several alliances, the first by name is linked. An applicant's character is never linked for them,
whoever flags them: it may be about to move.

## The ask

While the flag is on and no character is linked, `/account/` shows `DualCitizenBlock` above the characters, counted as
one thing to fix. `GET /api/dual-citizens/me` is what it reads. It never includes who flagged them or why.

- **A character already on the account** in another group is offered first ("Is Ivo Marr your dual citizen character?").
  Characters in NPC corporations aren't, but can be linked: leaders see where the character is. Nor is the main of someone with no character with us yet: an applicant's main
  is usually still in the corporation they are leaving.
- **Log in with EVE** goes through the ordinary add-character login with `dual_citizen=true`, which always asks for
  public scopes only. `login.py` checks with EVE where the character is before anything is saved, and answers in the
  address: `error=dual_citizen_ours`, `error=dual_citizen_main` (the main of someone with nobody else with us), `error=dual_citizen_not_checked`, or `dual_citizen=linked`.
- **I'm not a dual citizen** sends the pilot's words to their CEO (`dual_citizens.not_one`), once for each flag; a CEO's own go to whoever flagged
  them. The ask
  stays until a leader removes the flag. Under the characters, a linked pilot can say it too (`DualCitizenLinked`), for
  when we linked the wrong character. Linking a character after answering settles the answer.

The linked character keeps public scopes. A wider login that still works is kept, because the callback never swaps a
login for a narrower one, and a main still needs its full login. The character doesn't
count as needing more access, asks for public scopes again when its login stops working, and can be changed but not
removed while linked.

## What leaders and recruiters see

`leaders.py` holds who sees what, and both ways to change the flag. Whoever flags has to say how they know.

| Where | Who | What |
| --- | --- | --- |
| A corporation's Members tab | Whoever may open it: leaders, recruiters, the People and Tech teams | A line under the name, the "Dual citizens not linked" group in Needs attention, and, once opened, the character, when and why they were flagged, by whom, and the pilot's answer |
| An application | Whoever reviews it | The character above the applicant's own ones, or that it isn't linked yet, and the pilot's answer |

- Who can't see which characters belong to a member (the People and Tech teams) only sees that one is linked, not the
  reason or the pilot's answer.
- An old application of a pilot who now flies with another of our corporations no longer shows or changes the flag.
- Nobody flags themselves or removes their own flag, superusers aside. A flagged leader doesn't see who did it, or why.
- A denied applicant can't be flagged any more, but a flag they have can be removed.

## With an assistant

For CEOs and directors, about their own members. Applicants are flagged on the site.

- `corp_likely_dual_citizens` lists who probably is one and why (`likely.py`): a character on their account in another
  group, or a yes to the old application question, "Member of another alliance". It leaves out whoever is flagged,
  whoever a leader said isn't one, and the leader asking.
- `flag_dual_citizen` flags one member, or removes the flag, with the website's own endpoints. The leader says yes to
  each member first, and the preview says which character gets linked. The flag keeps the assistant's name.
- `apply_to_corporation` takes `dual_citizen`, the pilot's own answer.

## When it ends

- A leader removes the flag.
- The linked character joins us (`end_if_joined`, called when affiliations are refreshed from EVE).

A linked character that moves to another account no longer counts, and the page asks again.
