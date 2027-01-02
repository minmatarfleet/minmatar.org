# Pilot sign-in for the agent MCP

Pilots connect an AI assistant (Claude, ChatGPT or Gemini) to their own Minmatar Fleet account. The assistant then gets
only the tools that pilot may use, decided by the same checks the website uses, on every call. This sits beside the admin-minted agent keys
([agent-discord-access.md](agent-discord-access.md)): those keep working, unchanged, on their own endpoints.

Issue: #3591. Plan and security review: the "Pilot sign-in for the Minmatar Fleet MCP" doc linked from the issue.

Code: `backend/agent_access/oauth.py` (the authorization server), `oauth_views.py` (its endpoints and the consent
page), `pilot.py` (the MCP server and its one permission check), `industry_tools.py` (the industry planning tools),
`read_tools.py` and `site_calls.py` (the reading tools for every area),
`backend/agent_access/endpoints/` (the member's own "AI assistants" API, one module per route).
Endpoint: `POST https://api.minmatar.org/api/agent/mcp` (Streamable HTTP, JSON replies, no sessions).

## Connecting

Members see these steps, with the address to copy, in **Account › AI assistants**. The public page `/mcp/`
(`frontend/app/src/pages/mcp/index.astro`) explains the same to anyone, signed in or not: the steps for each app,
and the tools each role gets. Its tool list (`src/data/mcp/tools.ts`) is tested against
`frontend/app/testing/contracts/agent_pilot_tools.json`, every tool's name, gate and admin flag, which
`agent_access.tests.test_pilot_tools_contract` writes from `pilot.ALL_TOOLS`. After adding, renaming or regating a tool,
rerun that test with `UPDATE_CONTRACTS=1` and update the page. `scripts/check_pull_request.py` fails a pull request that
changes a file in `backend/agent_access/` (code, endpoints or the consent template; not tests, migrations or management
commands) or the tool contract without changing `src/data/mcp/` or `src/pages/mcp/`, unless its description says why
`/mcp/` is still right.

1. Add the URL `https://api.minmatar.org/api/agent/mcp` as a custom connector (Claude), a custom MCP app in developer
   mode (ChatGPT), or an `httpUrl` server in `settings.json` followed by `/mcp auth` (Gemini CLI).
2. The app opens a browser window. Sign in with Discord (the backend login the admin uses), then press **Allow** on the
   consent page. The page names the app from its registration and the host it will return to.
3. The app's tools are now the ones your roles allow. `whoami` says who it is acting as.

Superusers get admin tools from claude.ai (cloud sessions included) or Claude Code (`claude mcp add --transport http
minmatar https://api.minmatar.org/api/agent/mcp`, then `/mcp`): tick **Also give it admin tools** on the consent page.

Nothing is copied or pasted: Claude finds the sign-in from the endpoint's `401` (RFC 9728), registers itself
(RFC 7591), and signs in with the authorization-code flow and PKCE (OAuth 2.1).

## Who gets what

| Who | Gate | Tools |
| --- | --- | --- |
| Any member with `agent.mcp.use` (Alliance and Associate by default; never On Leave or Alumni, except superusers, who pass every pilot feature) | the feature | `whoami`, and the read-only industry tools (below) |
| CEOs and directors of a FL33T or BUILD corporation | `corp_tools.leads_a_corporation`: the pilot owns the corporation's CEO or a director character (the site's ownership rule) | `list_corporation_members`, `corp_trial_tasks`, `corp_leave_tasks`, `corp_application_tasks`, `corp_likely_dual_citizens`, `get_corporation_discord`, `corp_activity_review` (quiet and active members by the Members tab's rule, for a corporation the health review doesn't cover; `corp_activity.py`), for their own corporations only |
| Alliance executors: the CEO of FL33T's or BUILD's executor corporation | `corp_tools.is_executor`. The executor corporation comes from ESI (`EveAlliance.executor_corporation_id`, refreshed daily by `refresh_alliance_executors`); until it is known, nobody is the executor | `list_corporations`. Members they get for the corporations they lead, as any CEO does |
| Readiness members: whoever may propose doctrine or fitting changes on the site (`fittings.doctrine.propose`, or a `fittings.change_doctrine*` permission) | `fitting_tools.can_propose` | `list_doctrines`, `get_doctrine`, `list_fittings`, `get_fitting` and `list_change_requests` (read-only), `set_fitting_tags` (a fit's categories, applied at once with no review; see [fittings](../fittings.md)), and `propose_fitting`, `propose_fitting_change`, `propose_refit`, `propose_module_substitution`, `propose_doctrine`, `propose_doctrine_change`, `propose_retirement` and `withdraw_proposal` ([below](#doctrine-and-fitting-proposals)) |
| The Readiness chief: whoever has `fittings.doctrine.approve` (by default the Readiness group's chiefs, including its timezone seats, and the Pulse tribe's chief; the executor while Pulse has no chief) | `fitting_tools.is_readiness_chief` | the same five read-only tools, `set_fitting_tags`, and `review_change_request`, which approves or rejects a pending doctrine or fitting change through the website's own review endpoint, so its per-tier rules and the pending-only check apply. It refuses every change an assistant proposed |
| Superusers | pass every gate above, as on the site | all of the above |
| Superusers who tick **Also give it admin tools** on the consent page (claude.ai, Claude Code or the Gemini CLI; never ChatGPT) | `is_superuser`, checked in code (`oauth.is_admin_user`), and the admin kill switch. Superusers pass every pilot feature, so `agent.mcp.admin` adds nothing for them; it exists so wiring it to a group never gives a non-superuser admin tools | Every tool of the Discord, ESI, Reddit and media endpoints, as the production key has them, plus creating and editing the main Discord server's channels and roles ([agent-discord-access.md](agent-discord-access.md#channels-and-roles)): post targets (except that any target in a server opens all its channels to `send_message`, `create_thread` and `add_reaction`), read blocks, limits, DMs, and ESI for every character with a stored token |

### Reading tools, one area at a time

`read_tools.py` holds 28 tools that read (#3850, step 1), at least one for each area of the site. Each has an area with a switch
(`AgentAreaSwitch`, in Django admin under "Agent area switches"), and **every area starts switched off**. A switched-off area offers
no tools to anyone, superusers included. An app that still calls one gets "Unknown tool", which doesn't count toward revoking.

| Area | Tools | Who, once the area is on |
| --- | --- | --- |
| `fleets` | `list_fleets`, `get_fleet`, `list_battle_reports`, `analyze_combat_log` (`fight_tools.py`: reads a pasted log of at most 50,000 characters and keeps nothing) | every pilot |
| `ships` | `get_my_characters`, `check_readiness`; also opens `list_doctrines`, `get_doctrine` and `get_fitting` to every pilot | every pilot |
| `srp` | `check_srp`, `list_srp_requests` | every pilot |
| `tribes` | `get_tribe`; `list_group_applicants` | every pilot; whoever leads a tribe group (`group_chief`) |
| `corporations` | `get_corporation` | every pilot |
| `freight` | `quote_freight`, `appraise_buyback` | every pilot |
| `industry` | `list_industry_orders`, `get_industry_order`, `get_product` | every pilot |
| `market` | `get_market`, `get_lp` | every pilot; `get_market`'s sections `hubs`, `tracked` and `not_tracked` answer only `market.manage`, as on the site |
| `structures` | `list_structures`, `list_timers`; `get_intel`; `get_affiliations` | every pilot; `intel.view`; whoever sees Affiliations on the site (`affiliations_viewer`). As on the site, the section `suggestions` answers only the Freighters chiefs, `blocs`, `bloc` and `review` the intel team, and `scouting` a fleet's FC, Strategic FCs and Recon |
| `campaigns` | `get_campaign` | every pilot |
| `learning` | `get_learning`, `find_a_mentor` | every pilot |
| `tasks` | `get_my_tasks`, `search_site`; `list_team_tasks` | every pilot; whoever gives tasks on the site (`team_leader`) |
| `content` | `get_survey_results` | survey managers |

A tool has sections, and each section is one of the website's own endpoint functions, called as the pilot (`site_calls.call`). So the
answer and the refusal are the site's, and a new section needs no new rule. The answer then goes through `site_calls.clean`:

- **Private fleets and undisclosed campaigns are taken out**, for everyone, including their creator and superusers. Asking for one by
  id or slug answers as if it didn't exist. A thing linked to an undisclosed campaign stays without the link, and the campaign's name is
  taken out of sentences. A total next to a row that was taken out is blanked, and a count that includes private fleets is left out
  (`Section.without`): check a new section's numbers for one.
- **Text a person wrote is marked**, as `{"written_by_a_person": "..."}`. The fields are `WRITTEN_FIELDS`, plus a
  section's own `written`: a test fails for a field that
  looks like free text and isn't there.
- **A long answer is cut** to about 60,000 characters, and says what was left out. `contains` and `skip` read the rest. `list_corporation_members` cuts at about 40,000, lists short rows by name, and gives every field with `full`.
- **A number too large for a JavaScript number** (a Discord id) is sent as text (`pilot.py`).

To add a section, import the endpoint function and add a `Section`. `test_read_tools.py` runs every section, and fails for one that writes.
`find_settings` and `get_settings` come with the approval requests, because they show each action's mode.

### Industry planning tools

`plan_industry_job`, `quote_invention`, `list_industry_facilities`, `get_system_industry`, `get_refine_rate`
(`industry_tools.py`). Each calls the same endpoint function as the website's planner
(`industry/endpoints/planner/`), with the same inputs and results, only without HTTP, and writes nothing: no ESI
writes, no site writes, no orders. A `character_id` (skills for the refine rate and plan) must be one of the signed-in
pilot's own characters; any other is refused like a tool the pilot isn't offered (audited, counted toward revoking).
Types, enums and ranges of every argument are checked server-side before the tool runs.

### Doctrine and fitting proposals

The `propose_*` tools (`fitting_tools.py`) call the website's own proposal endpoints
(`fittings/endpoints/`), as the signed-in pilot. An assistant can get a change wrong, so:

- **Nothing goes live.** Every proposal is a pending change request, also for an experimental doctrine, whose edits
  skip review on the site.
- **Retiring is a proposal too.** `propose_retirement` asks for a doctrine or a fit to be retired; it stays live until a
  Readiness reviewer approves.
- **A doctrine's locations are proposed too.** `locations` on `propose_doctrine` and `propose_doctrine_change` is the
  whole new list of location ids: left out it stays as it is, empty it clears them. One that is missing, retired or
  hidden from the pilot (`known_location_ids`, `structures/stagings.py`) is refused in the same words. Hidden ones
  already on the doctrine are kept, and no answer names them.
- **The fit is checked first.** Unknown items, or a fit with more modules than the hull has slots or hardpoints, or
  one that runs out of CPU, power grid or calibration with every skill at V (`fittings/helpers/fit_check.py`, the
  capabilities engine), are refused with the reason. So is a fit the engine can't check (an Upwell structure): propose
  those on the site.
- **A person decides.** The request is marked `submitted_via = "assistant"` in the transaction that files it.
  `review_change_request` refuses those, whoever asks; a reviewer decides on the review stream,
  `/ships/doctrines/review/`, which shows the diff, the fit check and that an assistant proposed it.

### Tools that change something

Every tool that writes follows [assistant-actions.md](../architecture/assistant-actions.md): each action is done right away or waits
for the area's chief, and no tool approves what an assistant filed. The pilot's own actions, Affiliations for whoever may
change them or fill them in on the site (`affiliations_filler`; Recon only adds, see the affiliations page), what market hubs keep in stock for the Market group (`market_manager`, the
`market.manage` feature), a tribe group's Discord channel for superusers, where industry orders deliver for whoever runs them, and the structure,
intel and campaign tools below are **right away** unless the table says who approves. Prices (freight, SRP, buyback and LP), what buyback takes and how a product is sourced start as **needs approval**:

| Area | Tool | What it changes |
| --- | --- | --- |
| `fleets` | `answer_fleet` | coming or not, one character's ship, Logi FC |
| `fleets` | `schedule_fleet` | schedules, edits or copies a fleet. For whoever may on the site: `fleets.create`, a tribe group's fleet hosts, or `fleets.manage_any` |
| `fleets` | `set_fleet_ships` | a fleet's added ships and refits, and how many of each hull it wants. For its FC |
| `fleets` | `sort_fleet_fights` | a past fleet's merges, splits and named parts. For its FC |
| `fleets` | `change_fleet_commanders` | who shares command of a Mumble fleet. For its FC |
| `fleets` | `make_battle_report` | a new battle report, or the pilot's own one |
| `fleets` | `send_fleet_ping` | needs the pilot's approval: a fleet's pre-ping, invites, or a message to those who signed up and aren't in fleet. For its FC |
| `fleets` | `write_fleet_report` | needs the pilot's approval: posts a past fleet's after action report, or changes it. For its FC |
| `fleets` | `cancel_fleet` | needs the pilot's approval: cancels a fleet that hasn't started, and its pilots are told. For its FC |
| `fleets` | `change_fleet_feed` | needs a Fleet Commanders chief's approval: adds, edits or switches an outside calendar. For whoever may on the site (`fleets.npsi_sources.manage`) |
| `ships` | `plan_training` | one character's queue of ships to train for |
| `ships` | `change_my_characters` | one of the pilot's own characters: the main, a tag, its EVE account, "not for fleets". Adding, removing and signing in a character stay on the site |
| `ships` | `change_skillset` | a skillset's name and skills, a new one, and the doctrines and fits it is linked to. For whoever authors them on the site (`skillsets.manage`, Readiness by default). Retiring and deleting one stay on the site |
| `srp` | `claim_srp` | needs the pilot's approval: files an SRP request for their own loss. What the site wouldn't take (too old, not covered, claimed already) is refused before it is filed. A combat log is added on the site |
| `tasks` | `act_on_task` | done, later, not now, bring back, take, hand back, comment |
| `tasks` | `change_my_preferences` | notifications, topics, Discord nickname, task switches, quiet hours, and desktop app settings that exist |
| `structures` | `change_standing` | where we stand with a group; rejects a likely link; decides on recommendations, which is all Recon may do |
| `structures` | `save_group_record` | what we know about a group: adds or changes a record, ends an agreement. Recon: structures, stagings, ship caches and notes, and only their own to change |
| `structures` | `set_main_alliance` | needs approval by a Diplomacy chief: puts a group under its main alliance, or confirms a likely link |
| `structures` | `change_coalition` | needs approval by a Diplomacy chief: makes a coalition, or adds and takes out its alliances. Renaming one and breaking it up stay on the site |
| `structures` | `add_timer` | adds a structure timer. For `structures.timers.manage` |
| `structures` | `change_timer` | needs approval by a Fleet Commanders chief: corrects a timer, or confirms it. For Fleet Commanders (`structures.timers.correct`) |
| `structures` | `report_structure` | a structure pilots saw, that it still stands, its condition, a target, or a moon survey. For `structures.view`; the site checks the rest |
| `structures` | `suggest_location` | suggests a place to dock, or its fees, to the Freighters chiefs. For `structures.view` |
| `structures` | `decide_location`, `change_location` | decides on a suggestion; edits or retires a listed place. For the Freighters chiefs (`structures.locations.manage`) |
| `structures` | `share_intel` | shares a D-scan or Local list. For `intel.report` |
| `structures` | `work_intel_task` | a fleet's scouting requests: ask, take back, take, hand back, report. For Recon and Fleet Commanders (`scouting_pilot`) |
| `structures` | `change_intel_records` | a bloc's name and notes, a wrong link, who is looked into next, tracked alliances. For the intel team; Recon and Fleet Commanders the last one |
| `campaigns` | `report_campaign_system` | one reading of each side's advantage in a system. For `campaigns.enlist` |
| `campaigns` | `start_gang` | the pilot approves: a gang the campaign's page tells about. For `campaigns.enlist` with `campaigns.form_gang` |
| `campaigns` | `change_campaign_details`, `change_campaign_plan` | name, description, dates; systems, structures, timers, ships, posts, week targets. For the campaign's managers |
| `campaigns` | `write_commander_order`, `publish_commander_order` | drafts the order; the pilot approves publishing it. For the campaign's managers |
| `campaigns` | `change_campaign_people`, `change_campaign_status` | superusers approve: coordinators and role members; a new campaign, going live, pausing, closing, hiding. For the campaign's managers |
| `freight` | `change_freight` | needs approval: one value of a route or of the freeform prices. For the Freighters chiefs (`freight.manage`) |
| `srp` | `change_srp_amount` | needs approval: what SRP pays for one ship. For whoever sets amounts on the site (`srp.programs.manage`) |
| `freight` | `change_buyback` | needs approval: one buyback rate, or whether buyback takes an item. For the Mining group (`buyback.manage`); its chiefs approve |
| `market` | `change_market_tracking` | which fits a hub tracks on contract or on the market, which items, and how many contracts and items to keep |
| `market` | `change_lp_price` | needs approval: what we pay or ask for one LP, and whether we buy or sell it. For the Loyalty Points group (`industry.loyalty.settings`); its chiefs approve |
| `market` | `change_market_order` | the pilot's own fitting buy orders: fits, swaps, splits, pasted stock and prices |
| `industry` | `take_industry_work` | a job on an order, or an offer of materials, blueprints or LP, for one of the pilot's characters |
| `industry` | `save_build_plan` | the pilot's build plans and their steps, the stock they pasted, and whether a character refines for others |
| `industry` | `change_product_strategy` | needs approval: how a product is sourced, which a Production chief approves, or `add` for new products the alliance builds, 20 at most, which the pilot approves. For order managers (`industry.order.manage`) |
| `industry` | `change_delivery_location` | adds, renames or switches a place where orders deliver. For order managers |
| `freight` | `order_from_buyback` | the pilot approves: a purchase from buyback's stock |
| `market` | `order_lp` | the pilot approves: an order to buy or sell LP at the published price |
| `industry` | `ask_a_refiner` | the pilot approves: a Discord message to a member who refines for others |
| `industry` | `place_industry_order` | the pilot approves: a new order, or the campaign of one. For `industry.order.submit` (Supply chiefs) and `industry.order.submit.produced` (the Market group, only what we produce) |
| `industry` | `cancel_industry_order` | the pilot approves: their own order, or for order managers anyone's, with a message to its owner and builders |
| `tribes` | `set_group_channel` | the Discord channel a tribe group's pings, posts and events go to |
| `tribes` | `apply_to_tribe` | applies to a group, picks its characters, answers an invite |
| `tribes` | `volunteer_as_chief` | the pilot approves: an offer to lead, or stepping down |
| `tribes` | `leave_or_remove_member` | the pilot approves leaving; the group's chiefs approve removing a member |
| `tribes` | `decide_tribe_application` | accepts or declines one applicant. For the group's chiefs (`group_chief`), as the next five |
| `tribes` | `invite_to_group` | the pilot approves: up to 10 invites by Discord message |
| `tribes` | `change_group_rank` | the group's chiefs approve: a new rank, or a member's rank |
| `tribes` | `change_group_requirement` | adds or edits one way into the group |
| `tribes` | `change_group_page` | description, About text, which corporations get its fleet posts |
| `tribes` | `change_group_event` | the pilot approves: creates, edits or cancels an event, on Discord too |
| `tribes` | `change_group_rules` | superusers approve: who may join, and the group's switches. For `tribes.configure` (`tribe_configurer`) |
| `tribes` | `change_tribe_chief` | superusers approve: a new chief. For `tribes.structure.manage` (`structure_manager`), the People Team |
| `learning` | `book_a_class` | the pilot's own class with a mentor: ask, cancel, say how it went. For the alliance (`learning.mentors`) |
| `learning` | `teach_a_class` | a mentor's requests and classes: accept, move, pass on, cancel, how it went, start or stop teaching; `apply` asks to mentor |
| `learning` | `change_guide`, `change_certificate` | a guide's title, summary and length, never its link; a certificate's title, summary and guides (`learning.manage`) |
| `learning` | `change_class`, `decide_mentor`, `change_certificate_award` | needs approval by Thinkspeak's chiefs: a class, who mentors, one pilot's certificate (`learning.manage`) |
| `tasks` | `run_project` | a leader's own project: start, update, finish |
| `tasks` | `give_task` | needs approval by the pilot: a task for someone they lead, or one reminder |
| `tasks` | `open_help_ticket` | a ticket in #help: opens one, or closes the pilot's own |
| `content` | `write_site_post` | the pilot's own post: a new draft, or an edit. Never publishes |
| `content` | `change_post_tag`, `change_creator_item`, `change_help_category` | a tag's name; an item featured or hidden; a help topic's name, description and switch. Each for whoever may on the site |
| `content` | `change_task_rule` | needs approval: one automatic task's switch or days (`tasks.manage`) |
| `content` | `change_survey`, `message_pilots_to_reconnect` | needs approval by superusers: a survey; the message to add a character again |
| any | `get_rules` | nothing: the limits, and each action's mode and questions |
| any | `list_requests`, `send_request`, `withdraw_request` | the pilot's draft and requests: read them, send the draft, take one back |

Some things in industry and trade stay on the site: marking a job delivered, settling or paying anything, finishing or deleting a build
plan, deleting a fitting buy order, volume discounts on LP, and adding an item to buyback. The site has no way to hand a job back, so
`take_industry_work` says so before it takes one.

What a pilot approves shows the price, and approving works it out again (`order_tools.py`): when a price or the stock moved, nothing
is ordered and the assistant asks again. A fit for each hull, a margin and a limit for each pilot are for the site's order form.

**What the fleet tools leave to the site** (`fleet_tools.py`, `fight_tools.py`):

- No ping, ever. The site pings an audience that isn't on the schedule as soon as a fleet is saved for it, so those are refused.
- Private fleets don't exist for these tools, and an undisclosed campaign can't be picked.
- Cancelling, starting, voice options and moving a fleet to another tribe group stay on the site. A fleet that is over can't be edited.
- A fleet's FC is whoever the site's `_fleet_manager` says: its creator while they are in the community, `fleets.manage_any` or
  `fleets.delete`. A pilot who may not schedule fleets, and is the FC of none, isn't offered the FC tools.
- A co-FC is a pilot who can see the fleet. The site's own field takes any character.
- A new battle report is for members, unless the pilot asks for anyone with the link.
- Someone else's words, such as another FC's briefing, are in a preview by their length and a mark only.

**An area has a second switch, "Changes"**, in the same Django admin list. It starts off, so switching an area on lets assistants read
it and no more. Both must be on for its tools here.

`change_tools.py` works out one change (a `Plan`) and `rules.py` decides whether it is saved. The tool is called twice:

1. **Preview.** Without a `code` nothing is saved. The answer has the current value, the value after, the action's questions and a
   one-time code. It writes an `AgentChange` row with both values (Django admin, "Agent changes").
2. **Save.** The same arguments plus `code`, `current`, `reason` and `answers`. Then the website's own endpoint function saves it.

| Rule | What is checked |
| --- | --- |
| Preview first | The code is this pilot's, from this exact change, unused and under 10 minutes old |
| Know the current value | `current` is what is saved now, and nothing moved since the preview |
| Give a reason | 20 to 500 characters |
| Answer the checklist | One answer for each question |
| One clear target | A name matches one character, ship or setting. Otherwise the matches come back and nothing changes |
| Clean text | No profanity, pings, or links (with or without `https://`) to sites that aren't in `rules.LINK_SITES` |
| Bring evidence | A price cites a freight contract between the same two places, a killmail of that ship, a buyback contract, an LP order for that LP or a market price, and it exists |
| Compare the effect | The preview has what five common hauls cost, or what a loss pays, before and after |
| Price step | Above 20% needs two pieces of evidence, not market prices alone, and warns the approver. Above 50% is refused, as is a price from or to nothing |
| Price drift | 50% in 7 days, every step by anyone added up |
| Changes in one request | 20 |
| Requests waiting | 3 for each pilot and area, and one for each item, whoever asked |
| Changes right away | `changes_per_day` on **Agent pilot sign-in settings**, 50 in 24 hours for each pilot |
| No hammering | The same mistake about the same thing three times in 15 minutes pauses that tool for 15 minutes |
| Trust is earned | Three requests turned down in 30 days, and everything the pilot's assistant changes needs approval for 30 days ([when it goes wrong](../architecture/assistant-actions.md#when-it-goes-wrong)) |
| Automatic stop | Three undone changes to one action in a day set it to needs approval, and superusers are told |

The price and request limits are fields on **Agent pilot sign-in settings** too (`price_rules.py`, `drafts.py`).

**What needs approval goes on a draft.** Saving such a change changes nothing: its `AgentChange` gets the status Draft for a day,
and the answer has the whole draft with a code. The assistant reads it back, and `send_request` with that code files it
(`change_settings`), one request for each area. A draft that changed since it was read has another code, and each change is
checked again before it is sent: the pilot's right to the tool, the area's switch, the value now, the price rules. The approver
sees the reason, the figures, the evidence and the checklist answers, marked as the assistant's
(`AssistantRequestChange.why`). An action with a `setting` (`setting_tools.py`) takes its mode from the switch under Admin, Site,
Assistants, so it can also be saved right away.

These tools follow the site: a Freighters member without a chief's seat can't open Freight settings, so they aren't offered
`change_freight`. A pilot who lost the right since asking no longer reads the old values, and an unsent draft can't be sent.

**A fleet's approval tools** (`fleet_request_tools.py`) show the approver what goes out: the ping's channel and whether it says
@everyone, everyone an invite names, the whole report. A fleet or a report that changed since is read again first. Left to the site:
a fleet with no form-up, closing a fleet that is out, re-pinging a private fleet, a report's screenshots, in-game fleet mail.

**A one-off action** that needs approval, such as an invite, skips the draft: confirming its preview files one request and answers with
its page (`one_offs.py`, [assistant-actions.md](../architecture/assistant-actions.md#one-off-actions)). When the pilot approves it
themselves, only they see that page.
| `corporations` | `apply_to_corporation` | the pilot approves: their application. An unmet requirement needs `apply_anyway`, as the site asks. `dual_citizen` answers the application's question ([dual-citizens.md](../dual-citizens.md)) |
| `corporations` | `decline_corporation_application` | declines one applicant, or passes them to another corporation. For the CEO, directors and recruiters (`application_reviewer`) |
| `corporations` | `promote_trial_member` | ends a member's trial. For CEOs, directors and alliance executors, not the People Team (`trial_promoter`) |
| `corporations` | `change_pilot_leave` | on leave (the CEO) or back (the CEO and directors). For `corporation_leader`, as the next six |
| `corporations` | `make_alumni` | the CEO approves: a member moves to alumni |
| `corporations` | `flag_dual_citizen` | **right away**: flags a member as a dual citizen, with how the leader knows, or removes the flag ([dual-citizens.md](../dual-citizens.md)) |
| `corporations` | `change_corporation_page` | headline, page text, forum thread, what Members counts |
| `corporations` | `change_corporation_requirement` | adds or edits a requirement, or the interview topics |
| `corporations` | `change_corporation_reddit_post` | the post's words; approved words stay up until a superuser reads the new ones |
| `corporations` | `refresh_corporation` | reads the corporation from EVE again |
| `corporations` | `invite_to_corporation_discord` | the pilot approves: a bot DM to each named member who isn't on the corporation's Discord. For `corporation_leader`, at most 50 names a call, with the site's one invite in 7 days. Roles, approvals and exemptions stay on the site |
| `corporations` | `answer_departures` | why one pilot left. For the corporation's CEO (`corporation_ceo`) |
| `corporations` | `track_scout_reply` | a tracked link for a scout's reply. For `recruitment.scout` (`recruitment_scout`) |

**The corporation tools** (`corporation_people_tools.py`, `corporation_page_tools.py`) save through the site's own endpoints too. Nobody accepts
an applicant, kicks, bans, marks a pilot "can't rejoin", or brings alumni back from an assistant: the website does. A director may ask to
make someone alumni, but the site keeps it for the CEO, so only the CEO's approval saves it. Reddit posts sent by hand are changed on the site.

**The tribe tools** (`tribe_member_tools.py`, `tribe_group_tools.py`) save through the site's own endpoints, so a chief changes only the
groups they lead. What the site does and they don't: delete a requirement or a rank, give a rank a Discord role, name a successor when stepping down.
A wrong voice channel name for an event is refused without listing the others: chiefs learn no channel names from an assistant.

An action without a mode, a `setting` or an `approver` in the code is refused. A refusal names the
rule, what is saved now and the next call that would pass. It is a tool error and never counts toward revoking the sign-in.

An assistant never switches the message about a new sign-in (`agent.sign_in`): that is how a pilot notices an app they didn't connect.

What Undo needs and the text doesn't say, such as a task's old detail, goes in `Plan.old`: it is kept and never shown to the
assistant. A fit an FC typed in is named by its hull, because its name is someone's own words.

**Affiliations** (`affiliation_tools.py`; what it is: [affiliations](../intel/affiliations.md#standings-and-what-we-know)). A record the
pilot can't see answers like one that isn't there, in previews too: read what is saved through `visible_records`. Left to a person on
the site: removing a group or a record, undoing a decision, starting from a campaign's sides, and showing a saved record to more
pilots than now, since a leak can't be taken back. Setting a main alliance and confirming a likely link delete the site's other guesses
about the group, so `set_main_alliance` waits for a Diplomacy chief. For an assistant, opening a group saves nothing and doesn't queue its kill history
(`request.from_assistant`). Recon has both tools too, so every plan checks what the pilot may do (`_editor`, `_filler`, `add_refusal`)
before the preview says anything.

**Structures** (`structure_tools.py`, `location_tools.py`). A structure the pilot can't see answers like one that isn't there, and a
report that lands on one gives the same preview and answer as any other. A timer under an undisclosed campaign is refused as if the
campaign didn't exist. `decide_location` refuses a suggestion that an assistant sent (the `suggest_location` change saved just before
it): a person decides on it under Structures, Manage. `change_timer` finds only timers on the pilot's own
timer list. Left to the site: deleting a timer, who sees a structure or a
listed place, the staging system, the price baseline, Market and Price tracking, and which campaign a deployment serves.

**Intel** (`intel_tools.py`). `share_intel`'s preview reads the paste and shares nothing. `work_intel_task` answers for a private
fleet as for one that doesn't exist, and never pings Recon. `change_intel_records` never deletes one of the site's guesses: it
rejects a suggested link, and corrects a confirmed one only when no guess is left for that group. Confirming a link and merging blocs
stay on the site.

A preview that adds something runs the site's own save in a transaction and takes it back (`trial.py`), so it is exact and refuses
what the site refuses. Use it only where the save's effects outside the database wait for the commit.

**Campaigns** (`campaign_tools.py` for pilots, `campaign_manager_tools.py` for managers). A manager is whoever has
`campaigns.manage`, or made the campaign and still has `campaigns.create`; the site checks which campaign on every call. An
undisclosed campaign answers like one that doesn't exist, to its managers too, and requests about it lose its name. A new start or end must be a day
away, because the site starts and closes a campaign by itself at its dates: doing it now is `change_campaign_status`, which superusers
approve. `add_timer` refuses a structure the campaign has already, since the site would write over it. `write_commander_order` saves a draft, which takes a published order off
the page until the next one is published. Only whoever has `campaigns.manage` can ask for a new campaign, because the superuser who
approves it becomes its maker. Left to the site: disclosing a campaign, what coordinators see, taking off a structure, side, area or
doctrine, Discord servers, phases and notices, allied fleets, and payout and discount codes.

**A group's Discord channel** (`tribe_tools.py`). For superusers only (the `superuser` gate), right away. BearThatCares, Dec 24, 2026: chiefs shouldn't
be able to look into other channels, so the website keeps it for superusers too ([group-settings.md](../tribes/group-settings.md#discord-channel)). The channel is
picked by name or id from the main server's text channels, the list its Discord settings page shows. It changes no rights on Discord:
`create_channel` and `set_channel_permissions` do that, for a superuser's admin sign-in. A channel those tools make is in the list at
once; one made on Discord can take 10 minutes.

**Market tracking** (`market_tools.py`). One call starts and stops tracking up to 50 fits or items at one hub, in one list
(`contracts`, `market` or `items`), and counts as one change. For `contracts` and `items`, `343:45` says how many to keep; an id alone
keeps the amount that is set, or 1. Items go by EVE type id. The preview names what it adds, changes, removes and leaves alone, and
points out a fit the hub's settings page doesn't offer (`check_first`). It is saved through the site's own endpoint once for each row,
in one transaction, so all are saved or none, and each has its line and its Undo under Admin, Changes. A whole doctrine at once, and
adding or removing a hub, stay on the site.

**Settings, read** (`settings_read.py`). `find_settings` and `get_settings` are for whoever can open a settings screen on the site.
Each section calls that screen's own endpoint, so it answers only what the site would. A screen counts under its own area
(`SCREEN_AREAS`): while Freight is switched off, its settings aren't shown either. Payout codes, and what pilots and mentors wrote about
each other, stay on the site. A new settings screen needs its line in `SCREEN_AREAS`, or a test fails.

**Help tickets** (`help_ticket_tools.py`). The bot opens tickets from the panel in #help. This opens the same one: a private thread
with the pilot, a mention of the topic's team, and the bot's own Close buttons, whose ids `discord/test_bot_custom_ids.py` checks. The
details say the pilot's assistant wrote them. If Discord refuses a step, no ticket is kept. One a minute for each pilot, as in the bot.

**Classes, posts, tags and tasks** (`learning_tools.py`, `content_tools.py`, `task_tools.py`) share `plans.py`: `edit()` changes only the
fields that were named and sends the site's form with the rest as saved. A long text is shown by its start, its length and a
fingerprint, so a change anywhere in it still counts as one. A pilot edits only posts they wrote, also as a superuser.

To add one: a `ChangeTool` in `change_tools.py` (or a file of its own area, listed in `pilot.CHANGE_TOOLS`) with an `Action` (mode and questions) for each action, and a plan function that
returns the value before, the value after and the call that saves it.

### Tool schemas work in every app

Names match `^[a-z0-9_]{1,64}$`, descriptions are plain text under 1,000 characters, and input schemas are flat JSON
Schema objects (simple types, enums, minimum/maximum, no `$ref`, `oneOf`/`anyOf`, `format` or nesting), so Claude,
ChatGPT and Gemini all accept them. `agent_access/tests/test_pilot_tools_schema.py` checks every non-admin tool. The admin tools
(Discord, ESI, Reddit, media) keep their own schemas; they are offered only to Claude's and loopback sign-ins.

The corporation reading tools check `corporation_id` on every call against the corporations the pilot
may see now (`corp_tools.pick_corporation`): asking for another one is refused, looks the same as one that doesn't
exist, and counts toward revoking the sign-in. A member's row is the Members tab's own, from the same function
(`member_rows` in `get_corp_member_details.py`). An executor gets no other corporation's members, as on the site.
`agent_access/tests/test_site_parity.py` holds these tools to the site's answers, and fails for an endpoint that keeps its rights in its sign-in class, which a tool calling the function
would skip. Trial and leave tasks come from the hourly alliance health
review (`AllianceHealthSnapshot`), trial rows only for pilots still on trial. The review reads FL33T's corporations
only: for any other the answer says `covered: false`, so an empty list doesn't read as nothing to do. Nothing here changes a status or an
application: pilots do that on the site.

## How a call is decided

Deny by default, in one place (`pilot.py`):

- Every tool is a `PilotTool` with a `gate`. A tool without one can't be built.
- `authorize()` decides for both `tools/list` and `tools/call`. A call to a tool the pilot isn't offered looks
  exactly like a call to one that doesn't exist, and is audited as a refusal. Arguments the tool's schema doesn't
  have, or missing ones, are refused too, but don't count toward revoking the sign-in (models get those wrong).
- Rights come from the account as it is now. On every request `oauth.authenticate` checks that the account is
  active and still has `agent.mcp.use`. For an admin sign-in it also checks `is_superuser`, the admin kill switch
  and, for a Claude Code sign-in, the address. Any failure revokes the sign-in. Going On Leave, leaving the alliance
  or being deactivated ends every sign-in at the next call.
- Five refused calls (`refusals_to_revoke`) within 10 minutes revoke the sign-in: a client that tries what it
  wasn't offered isn't kept.
- Per-pilot limits: `calls_per_minute` and `calls_per_day` on **Agent pilot sign-in settings**. A call the limit turns
  away is kept on record but doesn't count toward it.
- Admin tools run under an `AgentKey` made for that sign-in (`AgentKey.grant`), so the Discord, ESI and Reddit
  rules, limits and audit tables apply unchanged, counted per sign-in. That key's secret is thrown away, and
  `keys.authenticate` refuses a sign-in's key on the service endpoints anyway.

`agent_access/tests/test_pilot_permissions.py` holds `PERMISSIONS`, every tool against every role. CI signs each
role in and checks that it is offered exactly those tools and is refused the rest. A tool missing from the table
fails the build.

## Tokens and hacked accounts

| | Lifetime | Stored as |
| --- | --- | --- |
| Authorization code | 60 seconds, once | SHA-256 hash |
| Access token (`mfp_…`) | 15 minutes | SHA-256 hash |
| Refresh token (`mfr_…`) | until the sign-in ends; spent when used | SHA-256 hash |
| Sign-in (`AgentGrant`) | 30 days, admin tools included (revoke sooner from Account › AI assistants) | — |

- **Clients are told to ask for `pilot` only.** The 401 challenge names `scope="pilot"`, and both metadata
  documents list only `pilot`: MCP clients ask for the challenge's scope, or else every scope the metadata lists. A
  superuser chooses admin with the consent page's box, which always starts unticked: admin comes only from that box
  on the Allow POST, never from a scope in the link. A request for `admin` from anyone who may not have it is
  signed in with pilot tools, not refused.
- **Exact redirects.** Clients can only register callbacks on the allowlist, or plain-http loopback. The allowlist
  is `allowed_redirect_uris` on **Agent pilot sign-in settings**: one exact https URL per line, no wildcards, query
  or fragment (the admin form and `oauth.allowed_redirect_uri` both refuse anything else; saving it is in the admin
  history and logged). It starts with Claude's callbacks (`https://claude.ai/api/mcp/auth_callback`,
  `https://claude.com/api/mcp/auth_callback`) and ChatGPT's stable connector callback
  (`https://chatgpt.com/connector_platform_oauth_redirect`). Loopback (`http://localhost|127.0.0.1|[::1]:<port>/…`,
  Claude Code and Gemini CLI, which picks a random port) is allowed while `allow_loopback_redirects` is on. The
  authorize request must name one of the client's own, exactly, and it is checked against the allowlist again then,
  so removing a line ends that app's sign-ins. Until it matches, errors are shown on our page and never redirected.
  ChatGPT uses a per-connector callback (`https://chatgpt.com/connector/oauth/<id>`) when an authorization server
  doesn't meet its issuer-identification rules; ours does (`iss` on every response, RFC 9207), but if an admin sees
  that URL in a failed sign-in they add that exact line. Sources: OpenAI,
  [Authentication](https://developers.openai.com/plugins/build/auth); Google,
  [MCP servers with the Gemini CLI](https://geminicli.com/docs/tools/mcp-server/).
- **Admin tools stay with Claude and loopback.** The admin scope is offered, and accepted, only for a client whose
  every callback is Claude's or on the pilot's own machine. Other apps' callbacks (ChatGPT's) are shared and can't be
  pinned to an address, so those sign-ins get pilot tools only, whatever they ask.
- **Bound tokens.** Every code is bound to its client, redirect URI, PKCE S256 challenge and resource
  (`/api/agent/mcp`, RFC 8707). `state` is required.
- **Reuse is theft.** A code or refresh token used twice revokes the sign-in it made.
- **Fresh login for admin.** The admin scope needs this browser session to have logged in with Discord in the last
  5 minutes (stored in the session at login, `oauth.note_login`; the account's `last_login` moves when it logs in
  anywhere, so it isn't used). With an older session the consent page sends the pilot through Discord again. It
  never logs anyone out on a GET.
- **A new connector for admin.** The admin scope is refused for a client registered more than 10 minutes before
  the consent: an older client is someone else's connector, whose link may have been sent to a superuser.
- **Admin from claude.ai or Claude Code.** #3610 (#3623) limited admin to loopback callbacks so a consent link
  forwarded to a superuser couldn't put an admin sign-in in the sender's claude.ai. That left cloud sessions without
  admin tools, so claude.ai's callback is allowed again: the fresh Discord login, the 10-minute connector age and the
  consent page naming the requesting host are what stand against a forwarded link. A Claude Code sign-in stays pinned
  to its address; a claude.ai one can't be, because claude.ai's servers make the calls from changing addresses.
- **Claude Code admin sign-ins are pinned** to the address the client first exchanged its code from (the pilot's
  machine). A call or refresh from any other address revokes the sign-in and its key.
- **Every sign-in is announced.** The pilot gets a Discord DM (`agent.sign_in`), and an admin sign-in reaches Sentry
  as an error. Revocations of admin sign-ins reach Sentry too.
- **The consent page** names the app (the name it registered, which we can't verify), the redirect host and how long
  ago the connector was added, can't be framed, sends a same-origin Referer (Django's CSRF check needs it over HTTPS), and
  has a "not you? sign out" link.
- **Rate limits**: registration per address; the token endpoint per address and per client.

## The member's own view

**Account › AI assistants** (gate `agent.mcp.use`; htmx partial `assistants_component`) shows the MCP address with setup
steps for Claude, ChatGPT and Gemini, the member's connected apps (Disconnect revokes the sign-in) and their recent calls (tool, result, which app; no
arguments or addresses).
`GET /api/assistants`, `DELETE /api/assistants/apps/{id}` and `GET /api/assistants/calls` touch only the signed-in
member's rows: another member's id is a 404. Listing and disconnecting never need `agent.mcp.use`.
`GET /api/assistants/ask/{tool}` says whether the pilot's own assistant may use a tool now (`authorize()`, without admin scope) and
whether Claude is connected. Admin shows "Ask Claude" from it: a link to a new chat on claude.ai with the request typed in, which
the pilot sends there. Claude Code doesn't count as connected, because such a link doesn't reach it.

## Kill switches and revoking

**Agent pilot sign-in settings** in the admin:

- `enabled`: off by default until launch. Off refuses every sign-in and every pilot token.
- `admin_enabled`: off by default. Saving it off revokes every admin sign-in.
- `allowed_redirect_uris`, `allow_loopback_redirects`: where apps may return to (see Exact redirects).

**Agent sign-ins** lists every sign-in, with actions to revoke the selected ones or every sign-in of those pilots.
**Agent pilot calls** is the audit log of the pilot endpoint, with refusals marked.

A daily task (`agent_access.tasks.clean_up_agent_sign_ins`) deletes expired codes and tokens, and clients that
registered but never signed anyone in.

## Launch

1. Deploy, then `manage.py sync_pilot_features` (part of deploy) adds `agent.mcp.use` and `agent.mcp.admin`.
2. Check the wiring of `agent.mcp.use` under **Groups › Pilot features**. Leave `agent.mcp.admin` with no wiring.
3. Run `eveonline.tasks.corporations.refresh_alliance_executors` once (it runs daily at 05:17 UTC), so the
   executors are known.
4. Turn on `enabled`, and `admin_enabled` when superusers should sign in.
5. Set `AGENT_MCP_BASE_URL` if the API isn't served at `https://api.minmatar.org`: it is the issuer and the resource
   every token is bound to.
