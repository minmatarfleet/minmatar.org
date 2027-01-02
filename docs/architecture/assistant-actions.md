# What an assistant may change, and who approves it

**Status:** decided on Dec 23, 2026. The rule check and the pilot's own actions, all right away, are built
([agent-pilot-sign-in.md](../auth/agent-pilot-sign-in.md#tools-that-change-something)). So are the approval and its screens
([#3844](https://github.com/minmatarfleet/minmatar.org/issues/3844)), and the tools that use it: freight, buyback and LP prices, SRP amounts, what buyback takes and how a product is sourced ([#3850](https://github.com/minmatarfleet/minmatar.org/issues/3850)).
Today the writes an assistant has as a pilot are those actions, their own characters (`change_my_characters`) and Readiness's skillsets (`change_skillset`), both **right away**, an SRP request the pilot approves (`claim_srp`), Affiliations for whoever may change them on the site (**right away**: #3850
lists them so, the old value is kept, and what can't be put back has no action), a tribe group's Discord channel for superusers (`set_group_channel`, **right away**), the other tribe tools and the corporation tools of #3850 (who approves each is in its row of
[agent-pilot-sign-in.md](../auth/agent-pilot-sign-in.md#tools-that-change-something)),
structure timers, reports and the list of places to dock (`add_timer`, `report_structure`, `suggest_location`, `decide_location`, `change_location`, **right away**), shared scans, scouting and the intel team's records (`share_intel`, `work_intel_task`, `change_intel_records`, **right away**), a pilot's own fleets, their fights and battle reports (`schedule_fleet` and the tools beside it, **right away**: none pings, cancels or starts a fleet), a pilot's own part in a campaign and what its managers run (`report_campaign_system`, `change_campaign_details`, `change_campaign_plan`, `write_commander_order`, **right away**), the fits a market hub tracks for the Market group (`change_market_tracking`, **right away** in
#3850 too, and Admin, Changes can undo each), the pilot's own industry work, build plans and fitting buy orders (**right away**), where industry orders deliver for order managers (`change_delivery_location`, **right away**), orders the pilot approves (`order_from_buyback`, `order_lp`, `ask_a_refiner`, `place_industry_order`, `cancel_industry_order`), doctrine and fitting proposals, a fit's tags (`set_fitting_tags`, **right
away**: the old tags are kept, and @bearthatcares decided "updating categories shouldn't require a approval flow") and the Readiness chief's review
([agent-pilot-sign-in.md](../auth/agent-pilot-sign-in.md#doctrine-and-fitting-proposals)). Any new pilot tool that writes follows
this page. The screens are in [design/admin](../design/admin/README.md).

A superuser's own admin sign-in is outside this page. BearThatCares decided on Dec 24, 2026 that it may create and edit the main
Discord server's channels, permissions included, and that "deleting channels and stuff needs a human"
([agent-discord-access.md](../auth/agent-discord-access.md#channels-and-roles)).

A pilot's assistant gets things wrong, and it reads text that strangers wrote. So a change that affects many pilots waits for the
person who runs that area. A decision that is the pilot's own to make goes straight through.

@bearthatcares decided both halves: "I think there should just be a human approval phase for the AI flows- they ask the chief or
something and the chief approves. Ideally actions are batched", then "not everything needs a review, but some things kind of do need
a review, like the freight route changes" and "have a permission mode that needs approval from a certain party or doesn't".

## Two modes

Every action has one mode. The mode belongs to the action, not to the area, the tool or the pilot.

| Mode | What happens | Which actions start here |
| --- | --- | --- |
| **Right away** | It is done when the pilot asks, and the change log says it was done with an assistant | The pilot's own decision about one person or one item, which can be put back: accepting a tribe member, a page's text, a guide |
| **Needs approval** | Nothing changes until the right person approves it on the site | It changes a price, reaches many pilots, or gives someone access |

To choose where a new action starts, look it up in [reversibility.md](../operations/reversibility.md). Tier 4 (can't be undone) starts
as **Needs approval**. So does anything the page doesn't list, and an action whose old value isn't kept, because Undo needs it.
Judge the change itself, not the message that tells the one pilot it is about: accepting a tribe member sends a DM, and is still right away.

- Superusers change a mode on the site, under Admin, Site, Assistants. No tool changes one.
- The code holds each action's starting mode, and the site stores only what a superuser changed. An action the settings don't know
  counts as Needs approval.
- Two [safety rules](#when-it-goes-wrong) make a right-away action wait too.
- A new mode applies to new requests. A request that is already waiting still waits.

## Who may ask, and who approves

- **Right away** needs the same right as the button on the website, checked by the same function. An assistant never lets a pilot do
  more than the site does.
- **Needs approval** goes to the chiefs of the group that runs the area: every pilot in one of its timezone seats. For a corporation,
  the CEO and directors act as the chiefs.
- **With no chief in any seat, it goes to superusers.** The site's stand-in rule, where the executor acts for a missing chief
  ([interim-chiefs.md](../tribes/interim-chiefs.md)), doesn't apply to approvals.
- The tools that ask are only for pilots who may change the setting on the site: `freight.manage`, `srp.programs.manage`,
  `buyback.manage`, `industry.loyalty.settings` and `industry.order.manage`. The price rules say how far a price may move, which would tell anyone else what it is now.
- A request can come from a pilot who can't open its screen, such as one who lost the right since. Asking doesn't open a
  screen: they see only what they asked for on their request, not the values now (`sees_values`), and a tool doesn't repeat those
  to them either.
- A chief approves their own request, on the same page as any other.
- **The approver isn't everyone who holds the area's feature.** Several, such as `buyback.manage` and `market.manage`, belong to every
  member of the group ([feature-catalog.md](../auth/feature-catalog.md)). Look up the chiefs; don't reuse the feature check.

What an assistant filled in for the pilot, such as a ping, an invite or an order, the pilot approves on the same page
([one-off actions](#one-off-actions)). Not decided yet: whether actions that spend ISK or message people are locked on Needs approval
([#3850](https://github.com/minmatarfleet/minmatar.org/issues/3850)).

## A request

One ask makes one request for each area, with all its changes in it. Seven freight rates are one request. Freight rates and a buyback
share are two, because different chiefs decide.

1. The assistant collects the changes on a draft and reads them back. Nothing is sent until the pilot agrees (`send_request`).
2. Each approver gets one Discord message through `notify_user`, and the request waits under To approve.
3. The page lists every change, from and to, with who asked. The approver can leave some out.
4. The ticked changes are saved together, or none are. The pilot is told what was approved and what was left out.
5. After seven days with no answer, the request expires and the pilot is told.

The code is in `backend/manage_hub/`: `assistant_actions.py` lists the actions (`ACTIONS`), `assistant_requests.py` files, approves and
ends requests, and `assistants_router.py` is the website's API. A tool hands over everything the pilot agreed to in one call:

```python
asked = change_settings(user, "Claude", [Ask("freight.route", route_id, {"isk_per_m3": 350}), ...])
asked.saved      # done right away, by the pilot's own right
asked.requests   # one for each area that needs approval
```

It raises `ActionRefused` with a reason, and changes nothing, when one of them can't be done. Before it files a change, it
saves it once as an approver, by the site's own rules, and takes that back, so an LP price below what we pay is refused while the
pilot is still there and no approver gets a request they can't approve. Numbers sent as text are kept as numbers. An automatic
task nobody has changed has no row yet: a tool makes one first, with `TaskRuleSetting.objects.get_or_create(rule=...)`. A request that waits is also a task
(`approve_assistant_requests` in [tasks](../tasks/README.md)), and the hourly `expire_assistant_requests` ends the old ones.

Rules for the code:

- **Save through the website's own function**, with its checks, its transaction and its log. Don't write a second way to save the same
  setting.
- **Check everything again when it is approved:** that the request still waits (under a row lock, so two clicks apply it once), that
  this person may still approve it, and that each value is still the one the page showed. If a value has moved, refuse and show
  the new one.
- **No tool can approve what an assistant filed.** The approval endpoint takes the website's sign-in, and refuses a call that
  `agent_access/site_calls.py` makes for a tool (`from_assistant`), as the switches do.
  `review_change_request` already refuses doctrine and fitting changes that an assistant proposed.
- **Name both people** in the change log (Admin › Changes): who asked, and who approved. Say that an assistant was used. Freight's
  own log and the LP price history name the approver, who made the save.
- **Don't claim to know what the pilot said.** The server sees tool calls, not the chat. It can't check that the pilot agreed, only that
  their sign-in made the call.

## One-off actions

Built so far: `start_gang`, `publish_commander_order` and adding a product with `change_product_strategy` (the pilot: only industry chiefs and superusers have that tool), `change_timer` (Fleet Commanders chiefs), `set_main_alliance` and `change_coalition` (Diplomacy
chiefs), `change_campaign_people` and `change_campaign_status` (superusers).

Cancelling an event, inviting pilots or sending an application isn't a field on a row, so it isn't in `ACTIONS`. It is an ordinary
`ChangeTool` action that names who approves (`agent_access/one_offs.py`):

```python
Action(("Did the pilot agree to the text?",), approver=THE_PILOT)
```

| `approver` | Who approves, and is the one it is saved as |
| --- | --- |
| `THE_PILOT` | Whoever asked, on the approval page. #3850 calls this "Approved by the pilot". Nobody else sees the request |
| a tribe group's code | Its chiefs |
| `SUPERUSERS` | Superusers |
| `PLAN_SAYS` | `Plan.approver` says: `group_chiefs(group.pk)`, `corporation_leaders(corporation_id)`, or any of the above |

- Confirming the preview files one request at once, with no draft, and answers with its page. A pilot gets no message about their own.
- **The plan is worked out again as the person who approves**, so it must read only its arguments and what is saved. `before` and
  `after` are what they see: put the whole text in `after`, and make both the same each time while nothing has changed.
  `target` names one item, because one request waits for each. It is compared too: when the words
  the assistant typed fit someone else by then, the approval is refused.
- **Nothing is tried out by saving it.** A Discord message can't be taken back, so put the checks the pilot should hear about in the plan.
- The request is closed before `plan.save` runs, so it is done once. If the site refuses, the request waits again. If the save breaks,
  the request stays closed and the approver is told to look at what was done.
- With no chief, director or CEO to decide, superusers do. An action with no `approver` and no `RIGHT_AWAY` can't be asked for.

## Learning, tasks, posts and surveys

| Action | Starts as | Why |
| --- | --- | --- |
| Asking for a class, a mentor's own requests, a guide, a certificate, a tag, a help topic, a creator's item | Right away | One item, the site keeps the old value or the pilot can change it back |
| A post | Right away | A new one is a draft, and publishing stays on the site. An edit to the pilot's own published post shows at once, as on the site |
| A help ticket, a project the pilot leads | Right away | The pilot's own |
| A task or reminder for someone else | Approved by the pilot | It messages another pilot |
| A class, who mentors, one pilot's certificate | Thinkspeak's chiefs | What every pilot is taught, and by whom |
| An automatic task's switch or days | Superusers, on a draft (`tasks.rule`) | It gives many pilots a task, or takes it away |
| A survey, asking pilots to add a character again | Superusers | Reaches many pilots |

## What has to be true of a setting first

An assistant can only be given a setting that has all of these. They are good for people too, so every new settings screen should
have them:

1. One function saves it, and the website uses that function.
2. A save writes who, when, the old value and the new one, in the same transaction. `record_change` in `backend/audit/helpers.py` keeps
   one line of text, which isn't enough to undo. `FreightChangeLog` and `TribeConfigChange` keep both values.
3. Its screen is in `backend/manage_hub/screens.py` and `frontend/app/src/json/manage_screens.json`, so Admin can find it.

## What stays on the site

**Nothing that needs someone to act in game is an assistant's action, in either mode.** @bearthatcares: "There shouldn't be site
actions for things like SRP approval which require someone to do something in-game" (corrected to "MCP actions"). The site would
say it is done when nobody has done it. That rules out approving SRP, settling LP or buyback, accepting a corporation applicant,
marking a job delivered, starting a fleet and sending in-game mail. Accepting a tribe member is fine, because it happens on the
site.

No tool changes these, in either mode: the modes, what assistants may do, permissions and pilot features, and credentials. The full
list is in [#3850](https://github.com/minmatarfleet/minmatar.org/issues/3850).

## Guardrails

The rules and their limits are in [#3850](https://github.com/minmatarfleet/minmatar.org/issues/3850), and the limits there are proposed starting points. Two things are settled by how the server works:

- They are checked in our code (`agent_access/rules.py`, `price_rules.py` and `drafts.py`), on every call, never by asking a model.
- A refusal names the rule and how to fix the call, so the pilot's own assistant does the work of correcting it. It is a tool error. It
  doesn't count toward ending the sign-in, which only calls to tools the pilot may not use do.

## When it goes wrong

Two rules of #3850 make changes that are right away wait for approval (`backend/manage_hub/assistant_safety.py`). They only ever
add an approval.

| Rule | When | What happens |
| --- | --- | --- |
| Trust is earned | Three of a pilot's requests are turned down within 30 days | Everything their assistant changes needs approval for 30 days from the third. One more no within 30 days of two others starts the 30 days again |
| Automatic stop | Three changes to one action are undone under Admin, Changes within a day | The action is set to Needs approval for everyone, and every superuser gets a message |

- **Who approves.** An action in `ACTIONS` goes to its approver, on a draft. Any other goes to the pilot who asked, on the approval
  page: it may be their own sign-up or setting, which only they can save, and they have the same right on the site. The page shows
  everything the assistant sent, because a right-away plan may only count or shorten a text.
- **Only a no counts.** Turning down your own request, withdrawing one, letting it expire and leaving out part of it don't. Neither do
  doctrine and fitting proposals, which have a review of their own.
- **Changes that aren't a `ChangeTool`** can't wait, so `set_fitting_tags` and `review_change_request` are refused while trust is being
  earned, and the pilot does it on the site.
- **Undone changes** are counted by `AuditEntry.assistant_action`, the key of what an assistant did right away. A change a person
  approved has none, and what has no Undo there (fleets, timers, tasks, a fit's tags) is never counted. Undoing three items of one call counts as three.
- A stopped action without a switch gets one under Admin, Site, Assistants. A superuser turns it back there, or with Undo, and what
  was undone before that no longer counts. The change log says "Automatic stop" made the change.
- A superuser's admin tools (Discord, ESI, Reddit) are outside both rules, as they are outside this page.

## Adding a write tool

1. Check the setting against the list above, and fix what is missing first.
2. Choose its starting mode and its approver, and write both in the pull request.
3. A [one-off action](#one-off-actions) names its approver on the `Action`. A setting goes in `ACTIONS`: the screen, the website's own endpoint, the fields with their unit, and who approves. It then has its switch
   under Admin, Site, Assistants.
4. Give the tool its gate, and add it to the permission matrix (`backend/agent_access/tests/test_pilot_permissions.py`).
5. Test the refused pilot, the action in each mode, no chief in any seat, a chief who has stepped down, a value that moved, and two
   approvals at once.
6. A price goes through `price_rules.py`: list the field in `PRICES`, and give the plan its past changes, its effect and what counts
   as evidence (`setting_tools.py`).
7. Build it as a `ChangeTool`, so `rules.py` checks it, and update the public `/mcp/` page.
