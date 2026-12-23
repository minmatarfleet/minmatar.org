---
paths:
  - "backend/agent_access/**/*.py"
  - "backend/manage_hub/**/*.py"
  - "backend/**/endpoints/manage/*.py"
  - "frontend/app/src/data/mcp/**"
---
# What an assistant may change

`docs/architecture/assistant-actions.md` is the rule for every pilot tool that writes. Read it before adding one. It is decided
and not built yet (#3844): the first write tool for a setting builds the request and its approval page, not a way around them.

- **No action for what needs someone to act in game**, such as approving SRP or accepting a corporation applicant.
- **Every action has a mode:** right away, or needs approval. It needs approval when it changes a price, reaches many pilots, gives
  access, can't be undone (`docs/operations/reversibility.md`), keeps no old value, or isn't listed.
- **Approvers are the area's chiefs**, not everyone with the area's feature. With no chief, superusers.
- **Batch:** one request for each area, holding every change that was asked for.
- **No tool approves what an assistant filed**, changes a mode, or changes what assistants may do.
- **Save through the website's own function.** Never a second way to save a setting.

A settings save writes who, the old value and the new one, in the same transaction. A new settings screen goes in
`backend/manage_hub/screens.py` and `frontend/app/src/json/manage_screens.json`.
