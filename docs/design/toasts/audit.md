# Toast audit: every message on the website

220 of 261 messages become toasts and 41 stay in the page ([README.md](README.md) has the rules). Read from the code on January 1, 2027, so look at
each file again before you change it. Names and numbers in the new words are examples.

## Fleets

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Save Hide names | Line in the page: Saved | Stays: The switch shows it | `fleet_hide_names` |
| Save fleet voice settings | Line in the page: Saved | Toast: Voice settings saved | `voice_fleet_settings` |
| Send the fleet mail | Line in the page: Mail queued. It goes out in batches of 50. | Toast: Mail on its way to 84 pilots | `fleet_mail` |
| Add pasted pilots to the invites | Line in the page: Added {count} pilots. | Toast: 6 pilots added | `fleet_invite_resolve` |
| Save ship seats | Toast: Seats saved | Toast: no change | `fleet_invites` |
| DM pilots again | Toast: Queued one more DM to {count} pilots. | Toast: no change | `fleet_invites` |
| Save an AAR draft | Line in the page: Draft saved {time} EVE | Stays: It saves while you type | `fleet_aar` |
| AAR couldn't be saved | Line in the page: The report wasn't saved. Try again in a minute. | Stays: It is an open form | `FleetAarEditor` |
| Copy a fleet | Pop-up: Fleet copied: Same settings as the fleet you copied, on the new date. Pilots sign up again. | Toast: Fleet copied | `fleet_copy`, `[fleet_id]` |
| Refresh the MOTD | Pop-up: Fleet MOTD updated in-game. | Toast: MOTD updated | `refresh-motd`, `[fleet_id]` |
| MOTD refresh failed | A pop-up | Red toast: The MOTD wasn't updated. Try again. | `[fleet_id]` |
| Send a pre-ping | A pop-up | Toast: Pre-ping sent | `preping_buttom` |
| Start fleet failed | Pop-up: Nothing was posted to Discord. Create the fleet in EVE first... | Stays: They have to do something first | `fleet_start`, `fleet_status` |
| Stop tracking failed | A pop-up | Red toast: Tracking didn't stop. Try again. | `fleet_status` |
| Cancel a fleet | Nothing said: The page changes | Toast: Fleet cancelled | `fleet_state_button` |
| Cancel failed | A pop-up | Red toast: The fleet wasn't cancelled. Try again. | `fleet_state_button` |
| Delete a fleet | Nothing said: The fleet is gone | Toast: Fleet deleted | `fleet_remove_button` |
| Delete failed | A pop-up | Red toast: The fleet wasn't deleted. Try again. | `fleet_remove_button` |
| Volunteer for a role, failed | A pop-up | Red toast: You weren't added. Try again. | `fleet_role_item`, `fleet_role` |
| Pick ships, failed | A pop-up | Red toast: Your ships weren't saved. Try again. | `fleet_ship_volunteers` |
| Make a private fleet public | Nothing said: The page reloads | Toast: Fleet is open to everyone | `fleet_declassify` |
| Answer a private invite | Nothing said: The page reloads | Toast: You're in / You're sitting out | `fleet_invite_answer` |
| Schedule a fleet | Nothing said: Opens the new fleet | Toast: Fleet scheduled | `fleets/add` |
| Change a fleet | Nothing said: Opens the fleet | Toast: Fleet updated | `fleets/upcoming/edit` |
| Save an AAR link | Nothing said: The button changes | Toast: AAR link saved | `aarlink_button` |
| Save an AAR link, failed | A pop-up | Red toast: The link wasn't saved. Try again. | `aarlink_button` |
| DM pilots who haven't signed up | Line in the page: Sending DMs to {count} pilots… | Toast: DMs on their way to 12 pilots | `FleetMissingSignups` |
| Ask Recon to scout | Nothing said: The tab changes | Toast: Recon asked | `fleet_scouting` |
| Add a screenshot, video or log | Nothing said: The page reloads | Toast: Video added | `fleet_share` |
| Ask to be muted or removed from a video | Line in the page: You asked to be muted or removed. | Stays: It's that video's state | `fleet_media_item` |
| Add or remove a combat log, failed | A pop-up | Red toast: The log wasn't added. Try again. | `combatlog_list`, `combatlog_fleet_logs` |
| Copy the fleet name, link or list | Button changes its words: Name copied / Copied | Copy toast: Name copied | `FleetMasthead`, `FleetInvitedPilots` |
| Make a battle report | Nothing said: The tab changes | Toast with a link: Battle report added. View | `fleet_battle_report` |
| Invited to a fleet: join or sit out | Banner or card: {fc} invited you | Stays: It's why they opened the page | `FleetInviteBanner`, `FleetPrivateBanner` |
| EVE stopped the main character's login | Banner or card: We can't read {name} from EVE | Stays: It goes with the token pop-up | `main_esi_banner` |
| Start a flash form | Nothing said: Opens the fleet | Toast: Fleet scheduled | `fleets/flash_form` |
| Merge or split fights | Nothing said: The list changes, with its own undo | Stays: The list shows it | `fleet_fights_edit` |
| Make a battle report in an AAR | Nothing said: It opens, or joins the AAR | Stays: The report is what they see next | `fleet_aar_battle_report` |
| Set the in-game waypoint | Line in the page: A line by the button | Toast: Waypoint set to Amamake | `fleet_waypoint` |
| Sign up from a shared link | Nothing said: The page says you're in | Stays: It's the answer page | `fleet_rsvp` |

## Account

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Save notification choices | Line in the page: Saved | Stays: The switch shows it | `NotificationPreferences` |
| Save your active time | Line in the page: Saved | Toast: Active time saved | `prime_timezone` |
| Save active time, failed | A pop-up | Red toast: Your active time wasn't saved. Try again. | `prime_timezone` |
| Change character roles | Line in the page: Saved | Stays: The tick shows it | `account/tags` |
| Set the main character | Nothing said: The page reloads | Toast: Torvald Ironside is your main | `set_primary_character` |
| Set main failed | A pop-up | Red toast: Your main wasn't changed. Try again. | `set_primary_character` |
| Remove a character | Nothing said: The row goes | Toast: Runa Sted removed | `pilots_list`, `guest_pilots_list` |
| Remove failed | A pop-up | Red toast: Runa Sted wasn't removed. Try again. | `pilots_list`, `guest_pilots_list` |
| Sync Discord roles | Pop-up: Discord roles updated | Toast: Discord roles updated | `refresh_discord_roles` |
| Sync failed | A pop-up | Red toast: Your roles weren't updated. Try again. | `refresh_discord_roles` |
| Change your Discord nickname | Line in the page: A line by the field | Toast: Nickname changed | `discord_nickname` |
| Sign out everywhere | Nothing said: Back to sign in | Toast: Signed out everywhere | `account_settings` |
| Delete the account | Nothing said: Back to the home page | Toast: Your account is deleted | `account_deletion` |
| Connect or disconnect an assistant | Line in the page: A line in the panel | Toast: Claude disconnected | `assistants` |
| Adding a character failed (from EVE) | Line in the page: An old red box, bottom right | Red toast: The character wasn't added. Try again. | `account.astro` |
| Characters that need fixing | Pop-up: Your tokens need updating, a pop-up on every page | Stays: The pop-up stays, with its 2FA steps | `token_fix` |
| Say you're back from a pause | Nothing said: The switch changes | Stays: The switch shows it | `tasks_preferences` |
| Link Reddit | Line in the page: Reddit linked. Refreshing… | Toast: Reddit linked | `link_reddit_modal` |
| Mute a task type | Line in the page: Stopped asking | Toast: Stopped asking for this | `tasks_mine` |

## Tribes

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Save any settings section (11 sections) | Line in the page: Saved. / Rank saved. / Requirement removed. | Toast: Discord settings saved | `tribe_group_settings` |
| Save tribe admin settings | Line in the page: Saved. | Toast: Supply saved | `tribe_admin_settings` |
| Connect, save or disconnect the group's Discord | Line in the page: Roles saved. They update within a few minutes. | Toast: Roles saved | `tribe_discord` |
| Give a member a rank | Line in the page: A line above the list | Toast: Runa Sted is now Officer | `tribe_group_members` |
| Approve a member | Toast: {name} approved | Toast: no change | `tribe_group_membership_review` |
| Decline or remove a member | Nothing said: The queue moves on | Toast: Runa Sted declined | `tribe_group_membership_review` |
| Apply to a group | Nothing said: The button changes | Toast: Application sent | `tribe_group_status` |
| Apply or withdraw, failed | A pop-up | Red toast: Your application wasn't sent. Try again. | `tribe_group_status` |
| Join by invite | Nothing said: The page reloads | Toast: You're in Mining | `tribe_group_invitation` |
| Decline an invite | Pop-up: You declined the invite. {name} has been told. | Toast: Invite declined | `tribe_group_invitation` |
| Invited to a group: join or decline | Banner or card: {name} invited you to {group} | Stays: It's why they opened the page | `TribeGroupInvitationBanner` |
| Volunteer as a chief | Pop-up: Sent to the executor. Your name now shows on their volunteer list. | Toast: Sent to the executor | `tribe_chief_volunteer` |
| Volunteer failed | A pop-up | Red toast: You weren't added. Try again. | `tribe_chief_volunteer` |
| Offer or withdraw a chief seat | Line in the page: Offer sent. The alliance executor answers by Discord DM. | Toast: Offer sent | `tribe_group_chief_seats` |
| Appoint or swap a chief, step down | Nothing said: The page reloads | Toast: Runa Sted is chief | `tribe_chief_volunteers`, `tribe_chief_swap` |
| Appoint or swap failed | A pop-up | Red toast: The chief wasn't changed. Try again. | `tribe_chief_volunteers`, `tribe_chief_swap` |
| Create, rename or archive a tribe or group | Nothing said: Opens the changed page | Toast: Mining archived | `tribe_structure` |
| Cancel an event | Nothing said: The event goes | Toast: Event cancelled | `tribe_group_events` |
| Create or change an event | Nothing said: Opens the event | Toast: Event added | `events/new`, `edit` |
| Follow or approve a corporation's fleet posts | Line in the page: A line above the list | Toast: Ember Forge approved | `tribe_group_corporation_follows` |

## Corporations

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Send an application | Nothing said: Opens the corporation with its state | Toast: Application sent | `corporation_application_send` |
| Move an application | Nothing said: The page reloads | Toast: Application moved | `corporation_application_move` |
| Accept or decline an applicant | Nothing said: The row changes | Toast: what happened, in the answer's own words (Passed. The next mentor who fits has it) | `corporation_application`, `corporation_application_item` |
| Accept or decline, failed | A pop-up | Red toast: Runa Sted wasn't accepted. Try again. | `corporation_application`, `corporation_application_item` |
| Refresh corporation data | Line in the page: Refresh queued. New data shows once it runs. | Toast: Refreshing in the background | `corporation_refresh` |
| Save corporation settings | Line in the page: Saved. | Toast: Settings saved | `corporation_settings` |
| Save the page text | Line in the page: Saved. | Toast: Page text saved | `corporation_page_text` |
| Link or remove the forum thread | Line in the page: Thread linked. / Thread link removed. | Toast: Thread linked | `corporation_forum_post` |
| Open or close applications | Line in the page: Saved. Pilots can apply. | Toast: Pilots can apply | `corporation_takes_applications` |
| Save requirements | Line in the page: A line above the list | Toast: Requirements saved | `corporation_requirements_settings` |
| Save channel posts | Line in the page: Saved. | Toast: Channels saved | `corporation_forwarding_rules` |
| Follow a group's fleet pings | Line in the page: Saved. A group chief has to approve it before anything is sent. | Toast: Sent to the group's chief to approve | `corporation_fleet_follows` |
| Stop following | Line in the page: Stopped. Nothing more is sent. | Toast: Stopped following Mining | `corporation_fleet_follows` |
| Save or remove the Discord server | Line in the page: Discord server saved. | Toast: Discord server saved | `corporation_discord` |
| Save Discord access | Line in the page: Saved. Roles update within a few minutes. | Toast: Access saved. Roles update in a few minutes. | `corporation_discord` |
| Approve held removals | Line in the page: Approved. The bot removes them within the hour. | Toast: Approved. They're removed within the hour. | `corporation_discord` |
| Send Discord invites | Line in the page: {count} invites on their way | Toast: 24 invites on their way | `corporation_discord_invites` |
| Save the Members view | Line in the page: Members view saved. | Toast: Members view saved | `corporation_activity_focus` |
| Change members in bulk | Line in the page: \~COUNT queued. Changes show within a minute. | Toast: 12 members changing. Takes a minute. | `CorporationMemberBulkResult` |
| Promote a trial member, set leave | Nothing said: The row changes | Toast: Runa Sted is an active member | `corporation_member_insights` |
| Save a departure | Line in the page: Saved | Toast: Departure saved | `corporation_departures` |
| Release a graduate | Line in the page: {name} is released from the Academy. | Toast: Runa Sted released from the Academy | `corporation_graduation` |
| Accept or send back an associate | Nothing said: The dialog closes | Toast: Ember Forge accepted | `associate_accept` |
| Ask to become an associate | Nothing said: Opens the request | Toast: Request sent | `associate_request` |
| Copy names | Button changes its words: Copied | Copy toast: 12 names copied | `CorporationMemberBulkActions`, `MemberDetail` |
| Application kept but not sent | Banner or card: Application not sent. Finish it | Stays: It's that page's main button while a draft waits | `CorporationApplicationDraft` |

## SRP

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Claim a loss | Line in the page: Killmail submitted | Stays: Shows what happens next | `srp_claim` |
| Approve or reject a claim | Nothing said: The row changes | Toast: Claim approved | `srp_table`, `fleet_srp_review` |
| Saved, but the mail failed | Pop-up: Saved, but the pilot wasn't told | Red toast: Claim approved, but Runa Sted wasn't told. Write to them yourself. | `srp_table`, `fleet_srp_review` |
| Approve failed | Pop-up: The decision wasn't saved | Red toast: The claim wasn't approved. Try again. | `srp_table`, `fleet_srp_review` |
| Mark a claim paid, or not paid | Nothing said: The button becomes who paid it | Stays: The open claim shows it, and a toast would cover "Not paid" | `srp_table`, `fleet_srp_review` |
| Save SRP amounts | Line in the page: Saved: \~LIST. | Toast: 3 amounts saved | `srp_programs` |
| Add a hull | Line in the page: Added \~NAME at \~AMOUNT. | Toast: Sabre added at 85M | `srp_programs` |
| PLEX and game time support | Banner or card: Your PLEX pays for SRP | Stays: Part of the page | `SrpSupportBar` |
| Copy the discount code | Button changes its words: Copied! | Copy toast: MINMATAR copied | `SrpSupportBar` |

## Market

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Cancel a buyback order | Pop-up: Order cancelled. | Toast: Order cancelled | `buyback/history` |
| Cancel failed | A pop-up | Red toast: The order wasn't cancelled. Try again. | `buyback/history` |
| Copy a contract field | Button changes its words: Copied! | Copy toast: Amount copied | `BuybackBarActions`, `BuybackHistoryItem` |
| Place a buyback order | Nothing said: Opens the contract steps | Stays: The next step is the page | `buyback/order` |
| Save buyback rates | Line in the page: Saved | Toast: Rates saved | `buyback_settings`, `BuybackRates` |
| Add or remove a buyback item | Line in the page: Removed | Toast: Tritanium removed | `buyback_settings`, `BuybackItemRow` |
| Save freight pricing | Line in the page: Freeform pricing saved. | Toast: Pricing saved | `freight_settings` |
| Save freight add-ons | Line in the page: Add-ons saved. | Toast: Add-ons saved | `freight_settings` |
| Save collateral and savings | Line in the page: Collateral & savings saved. | Toast: Collateral and savings saved | `freight_settings` |
| Add items to freight pricing | Line in the page: Added \~NAMES | Toast: 2 items added | `freight_settings` |
| Save service settings | Line in the page: Service settings saved. | Toast: Service settings saved | `FreightServiceSettings` |
| Create a discount code | Line in the page: \~CODE created. | Toast: SUMMER27 created | `FreightDiscountCodes` |
| Save a route | Line in the page: Saved | Toast: Jita to Amamake saved | `FreightRouteEditor` |
| Add a route | Nothing said: The list changes | Toast: Jita to Amamake added | `freight_routes` |
| Turn a route on or off | Nothing said: The switch changes | Stays: The switch shows it | `freight_routes` |
| Route switch failed | A pop-up | Red toast: The route wasn't turned on. Try again. | `FreightRouteLanes` |
| Approve or remove a ship hauler | Line in the page: Removed | Toast: Runa Sted approved | `freight_ship_haulers` |
| Save a seeding order | Nothing said: The dialog closes | Toast with a link: Order saved. View | `seeding_order` |
| Copy a shopping list | Button changes its words: Copied | Copy toast: List copied | `SeedingOrders` |
| Add, change or remove a hub | Nothing said: The page reloads | Toast: Amamake added | `market_hubs` |
| Save a hub | Line in the page: Saved | Toast: Amamake saved | `market_hubs` |
| Offer to bring an item | Nothing said: The list changes | Toast: You're bringing 50 | `sourcing` |
| Post what we need | Nothing said: The list changes | Toast: 12 items posted | `sourcing` |
| Save landed prices | Line in the page: Saved {count} prices. | Toast: 24 prices saved | `FittingBuyOrderLanded` |
| Copy the multibuy | Line in the page: Multibuy copied. Paste landed prices below, then copy fits on the contract step. | Copy toast: Multibuy copied | `FittingBuyOrderShopping` |
| Ship hauling bookings | Line in the page: A line by the order | Toast: Booking cancelled | `freight_ships` |
| Place, cancel or finish a ship order | Nothing said: The card changes | Toast: Order placed | `ship_orders_order`, `_yours`, `_supply` |
| Stop an export | Nothing said: The list changes | Toast: Offer stopped | `exports` |
| Sell or keep idle assets private | Nothing said: The form changes | Toast: Offer sent | `assets_sell`, `assets_privacy` |
| Answer about idle ships | Line in the page: Thanks. {name} sees your answer. | Stays: It's a page opened from a DM | `assets_answer` |
| Offer to buy exports | Nothing said: Opens the offer | Toast: Offer posted | `exports_offer` |
| Ask pilots about idle ships | Nothing said: The list changes | Toast: 3 pilots asked | `assets_pilots` |
| Add or remove an assets organizer | Nothing said: The list changes | Toast: Runa Sted added | `assets_organizers` |
| Get a buyback offer | Line in the page: The offer, or why not under the field | Stays: It's the answer they asked for | `buyback_offer` |

## Industry

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Create an order | Nothing said: Opens the order | Toast: Order created | `industry/orders/create` |
| Cancel an order | Nothing said: Back to the list | Toast: Order cancelled | `order_cancel` |
| Change an order | Nothing said: The page reloads | Toast: Order updated | `order_manage` |
| Claim or return an item, mark delivered, failed | A pop-up | Red toast: Your claim wasn't saved. Try again. | `order_item`, `order_delivery_button` |
| Claim an item | Nothing said: The row changes | Toast: You're building 10 Sabre | `order_item` |
| Mark a delivery | Nothing said: The button changes | Toast: Marked delivered | `order_delivery_button` |
| Change coordinators, failed | A pop-up | Red toast: Coordinators weren't saved. Try again. | `order_coordinators` |
| Add fittings to an order | Nothing said: Opens the new list | Toast: Fittings added | `order_fittings` |
| Save a build plan, failed | Pop-up: Your plan wasn't saved | Red toast: Your plan wasn't saved. Try again. | `build_plan`, `build_plan_step` |
| Save your stock | Nothing said: The page reloads | Toast: Stock saved. When something was left out, the open pop-up says so instead | `build_stock` |
| Save your stock, failed | Pop-up: Your stock isn't saved | Red toast: Your stock wasn't saved. Try again. | `build_stock` |
| Save a build plan | Nothing said: Opens the plan | Toast: Plan saved | `build_plan` |
| Ask a refiner | Line in the page: Sent to {name} | Toast: Sent to Runa Sted | `ask_refiner` |
| Ask a refiner, failed | Pop-up: Your message wasn't sent | Red toast: Your message wasn't sent. Try again. | `ask_refiner` |
| Finish or delete a build plan | Nothing said: Back to the planner | Toast: Plan finished | `build_plan_step` |
| Save planner settings | Nothing said: The page reloads | Stays: The numbers change in view | `build_settings` |
| Save industry settings | Line in the page: Saved | Toast: Amamake saved | `industry_manage` |
| Report a moon | Pop-up: Moon added successfully | Toast: Moon added | `add_moon_result`, `UniverseMoonReport` |
| Refine for others, failed | A pop-up | Red toast: That wasn't saved. Try again. | `refining_help` |

## Loyalty Points

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Place an LP order | Pop-up: A pop-up, or the page reloads | Toast: Order placed | `LoyaltyOrderBook` |
| Order rejected by a rule | Pop-up: Seven pop-ups | Stays: Say it at the field | `LoyaltyOrderBook` |
| Claim, cancel or finish an order | Nothing said: The page reloads | Toast: Order claimed | `LoyaltyOrderBook`, `loyalty_order_tracker` |
| Mark LP or ISK sent | Nothing said: The step moves on | Stays: The tracker shows it | `loyalty_sell`, `loyalty_order_tracker` |
| Move a buyer's order on | Nothing said: The step moves on | Toast: LP sent to Runa Sted | `loyalty_desk_purchases` |
| Save prices | Nothing said: Back to the page | Toast: Prices saved | `loyalty_prices` |
| Copy the station or amount | Button changes its words: Copied | Copy toast: Station copied | `LoyaltyOrderTracker` |
| Buy LP, or withdraw | Nothing said: The page moves on | Stays: The page shows the order | `loyalty_buy` |

## Ships and doctrines

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Send a change for approval | Line in the page: Change request submitted. | Toast with a link: Sent for approval. View | `doctrine_change_form`, `fitting_change_form`, `doctrine_proposal_form`, `fitting_proposal_form` |
| Save a fit or doctrine | Line in the page: Saved. | Toast: Sabre saved | `doctrine_tools`, `fitting_tools` |
| Save tags | Line in the page: Tags saved. | Toast: Tags saved | `fitting_change_form` |
| Save skill plans | Line in the page: Skill plans saved. | Toast: Skill plans saved | `doctrine_tools` |
| Retire a fit or doctrine | Nothing said: The page reloads | Toast with Undo: Sabre retired. Undo | `doctrine_tools`, `fitting_tools` |
| Restore a fit or doctrine | Line in the page: A line above the list | Toast: Sabre restored | `retired_items` |
| Approve or decline a change | Line in the page: A line above the queue | Toast: Change to Sabre approved | `doctrine_change_queue` |
| Withdraw a proposal | Line in the page: A line above the list | Toast: Proposal withdrawn | `my_proposals` |
| Copy a fit, its link or its skill plan | Button changes its words: Copied! | Copy toast: Fit copied | `ClipboardButton`, `FittingShareButton`, `FittingSkillPlan` |

## Campaigns

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Add a battle report | Line in the page: Report added. Its kills arrive in a few minutes. | Toast: Report added. Kills arrive in a few minutes. | `campaign_battles`, `campaign_war` |
| Remove a battle report | Line in the page: Report removed. Its kills no longer count. | Toast: Report removed | `campaign_battles` |
| A battle report link that is refused | Line in the page, and the pop-up closes | Under the field: the reason, and the link stays | `CampaignAddBattleReport` |
| Save any settings section | Line in the page: Saved | Toast: Systems saved, or the name of what was added, removed, turned on or turned off | `campaign_settings` |
| Revoke a timer tool | Line in the page: Party removed | Toast: Ember Forge removed | `campaign_settings` |
| Connect the campaign's Discord | Line in the page: Saved | Toast: Discord channels saved | `campaign_discord` |
| Save a payout code | Line in the page: Saved | Toast: Code saved | `campaign_payout_codes` |
| Add or remove a role holder | Nothing said: The list changes | Toast: Runa Sted is a coordinator; Runa Sted removed; Runa Sted invited | `campaign_roles`, `campaign_settings` |
| Publish or resume a campaign | Nothing said: The page reloads | Toast: Campaign published | `campaign_publish`, `campaign_resume` |
| Create a campaign | Nothing said: Opens its settings | Toast: Campaign created | `campaign_new` |
| Feature or remove a post | Nothing said: The page reloads | Toast: Post featured | `campaign_content` |
| The campaign is paused | Banner or card: Paused since \~DATE. | Stays: It's the page's state | `CampaignPausedBanner` |
| A notice from the coordinators | A pop-in card | Stays: Writing to read, not a confirmation | `CampaignNotice` |

## Intel

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Change where we stand | Nothing said: The page changes | Toast: Rusty Nail Union set to Hostile | `affiliation_group` |
| Add a group | Nothing said: Opens its page | Toast: Rusty Nail Union added | `affiliation_list` |
| Remove a group | Nothing said: Back to the list | Toast: Rusty Nail Union removed | `affiliation_group` |
| Save bloc settings | Line in the page: Saved. | Toast: Bloc saved | `intel_bloc_settings` |
| Decide on an affiliation | Line in the page: A line in the row | Toast: Rusty Nail Union confirmed | `intel_affiliation_decision` |
| Look into a group | Line in the page: Queued | Toast: Looking into Rusty Nail Union | `intel_entity_investigate` |
| Add or remove an associate type | Nothing said: The list changes | Toast: Ember Forge added | `affiliation_type` |
| Track or stop tracking a group's capitals | Nothing said: The tab changes | Toast: Tracking their capitals | `affiliation_capitals` |
| Save, change or remove a record, or end an agreement | Nothing said: The page changes | Toast: Staging added | `affiliation_group` |
| Answer a recommendation, or undo it | Line in the page: A line with Undo | Toast: Metenox Moon Drill, Lamaa confirmed, and the line with Undo | `affiliation_group` |
| Start the list from a campaign | Nothing said: The list changes | Toast: Groups added | `affiliation_list` |
| Merge two blocs | Nothing said: Opens the bloc | Toast: Blocs merged | `intel_bloc_settings` |
| Share a scan | Line in the page: A line by the button | Toast: Scan shared | `dscan_share` |
| Add a timer | Line in the page: Timer added, a last screen with Done | Toast: Timer added | `structure_timer_add` |
| Change or check a timer | Line in the page: Saved | Toast: Gate Keep saved, verified or deleted | `StructureTimerForm` |
| The pings sent for timers | Line in the page: Posted | Stays: It is a log, with nothing to press | `StructurePingsPanel` |
| Save a feed of NPSI fleets | Line in the page: Added / Saved | Toast: Spectre Fleet added | `NpsiFeedForm` |
| Try a feed | Line in the page: Read \~COUNT events, \~UPCOMING upcoming. | Stays: It's the answer they asked for | `npsi_sources` |
| Delete a battle report | Nothing said: Back to the list | Toast: Battle report deleted, or saved | `brs_report` |
| Change or rebuild a battle report, failed | A pop-up | Red toast: The report wasn't changed. Try again. | `brs_report` |
| Add an affiliation, failed | Line in the page: Not added: {error} | Stays: It is an open form | `intel_affiliation_add` |
| Ask for cynos, take it back, watch a system | Nothing said: The button changes | Toast: Cyno pilots asked, or Ask taken back. Watching stays in the page, where its button was | `jump_planner` |
| Offer a character as cyno | Nothing said: The switch changes | Stays: The switch shows it | `jump_cyno_pilots` |
| Delete a structure's note, or change its report | Nothing said: The row changes | Toast: Azbel confirmed, saved, or a target | `universe_structures` |

## Structures

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Add a structure | Line in the page: Sent for approval, a last screen with Done | Toast: Sent for approval | `StructureAddSteps` |
| Approve or decline a structure | Line in the page: Declined \~NAME. | Toast: Azbel declined | `structures_review` |
| Save structure settings | Line in the page: Saved. | Toast: Azbel saved | `structure_settings` |
| Save a scanned fitting | Line in the page: Scan saved. | Toast: Scan saved | `structure_fitting` |
| Ask for a tax change | Line in the page: A line in the form | Toast: Tax change sent for approval | `structure_tax` |
| Approve or decline a tax change | Line in the page: \~NAME's taxes are updated. | Toast: Azbel's taxes updated | `structures_tax_review` |
| Retire a structure | Line in the page: Retired \~NAME. | Toast: Azbel retired | `structures_retire` |
| Report a structure or moon | Line in the page: Thanks, recorded, a last screen with Done | Toast: Report added, or Moons reported: 3 new, 2 updated. What was refused in a moon scan stays in the pop-up | `UniverseReportSteps`, `UniverseMoonReport` |
| Copy the structure's name | Button changes its words: Copied | Copy toast: Name copied | `StructureCard`, `structures/[id]` |

## Learning, mentors and posts

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Ask a mentor | Line in the page: Request sent. {name} has a Discord DM. | Toast: Runa Sted has your request | `mentor_request_modal` |
| Save or publish a class | Nothing said: Opens the class | Toast: Class published | `mentor_class_editor` |
| Save mentor settings | Line in the page: Saved | Toast: Settings saved | `mentors_settings` |
| Answer as a mentor | Line in the page: A green box above the tab | Toast: what happened, in the answer's own words (Passed. The next mentor who fits has it) | `MentorsNotice` |
| Save a guide, certificate or skill plan | Line in the page: Saved | Toast: Guide saved | `learning_manage_*` |
| Reorder certificates | Line in the page: Order saved | Stays: The new order shows it | `learning_manage_certificates` |
| Bump the onboarding version | Nothing said: The row changes | Toast: Everyone is asked to acknowledge SRP rules again | `learning_manage_onboarding` |
| Save or publish a post | Nothing said: Opens the post | Toast: Post published | `propaganda/editor` |
| Delete or unpublish a post | Nothing said: The post goes | Toast: Post deleted | `post_actions`, `user_post_list` |
| Delete failed | A pop-up | Red toast: The post wasn't deleted. Try again. | `post_actions`, `user_post_list` |
| Approve a story, or send it back | Line in the page: A line above the queue | Toast: Story approved | `media_stories`, `media_schedule` |
| Publish, or mark as posted | Line in the page: A line above the list | Toast: Marked as posted | `media_out` |
| Save media channels | Line in the page: Channels saved. | Toast: Channels saved | `media_setup` |
| Save creators | Line in the page: Approved / Saved | Toast: Creator approved | `creators_moderation` |
| Approve a Reddit post | Line in the page: Approved. | Toast: Approved. The CEO was messaged on Discord | `reddit_review` |
| Add or rename a post tag | Line in the page: Added {tag}. | Toast: Lore added | `post_tags` |
| Copy the caption | Button changes its words: Copied | Copy toast: Caption copied | `media_out` |
| Send a survey | Pop-up: We've recorded your response. | Stays: It ends the survey | `surveys/fill` |
| Save a survey | Line in the page: A line by the button | Toast: Survey saved | `surveys/edit` |
| Send the exit survey | Line in the page: Thanks, that's sent | Stays: It ends the survey | `exit_survey` |
| Save a training plan or move | Line in the page: A line by the plan | Toast: Plan saved | `training`, `training_move` |

## Admin and tasks

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Undo an admin change | Line in the page: Undone | Stays: The row shows it | `admin_change_undo` |
| Answer an assistant's request | Nothing said: The page reloads | Toast: Request approved | `admin_request` |
| Let an assistant act alone | Nothing said: The switch changes | Stays: The switch shows it | `admin_assistant_action` |
| Save help ticket categories | Line in the page: Category added. | Toast: Ships and fittings added | `help_tickets_settings` |
| Create a task | Line in the page: Task created. | Toast: Task created | `tasks_new` |
| Act on a task | Nothing said: The task goes | Toast: what was done (Task done, Snoozed for a week, Handed back) | `tasks_mine`, `tasks_detail` |
| Save task settings | Line in the page: Saved | Toast: Weekly list saved | `tasks_digest`, `tasks_rule` |
| Message pilots about lost access | Line in the page: Sent to \~COUNT pilots. | Toast: 24 pilots messaged. Who was skipped, and why, stays in the page | `esi_health` |
| Save access rules | Line in the page: Saved | Toast: Mining ledger saved | `esi_health` |
| Allow someone into a feature | Nothing said: The list changes | Toast: Runa Sted added | `feature_characters` |
| Name or make a quiz link | Nothing said: The list changes | Toast: Link renamed. A new link shows in the pop-up, to copy | `quiz_links`, `quiz_link_make` |

## Every page

| What the pilot does | Today | Becomes | File |
| --- | --- | --- | --- |
| Share a page | Line in the page: Link copied, beside the icon | Copy toast: Link copied | `PageShare` |
| Something failed while loading the page | Line in the page: An old red box, bottom right | Red toast: The same words, as the red toast | `Viewport`, `GuestsViewport` |
| First visit: color blind mode | Banner or card: Greetings fellow capsuleer. Have difficulty distinguishing colors?... | Stays: It shows the two colors to compare | `ColorBlindPrompt` |
| Deployment Update | Banner or card: A card, bottom right | Stays: It's news. It waits for toasts | `DeploymentUpdate` |
| A part of the page didn't load | Line in the page: A line where the part goes | Stays: It belongs where the part is missing | `ErrorRefetch` |
| Text previews and live calculators | Nothing said: The preview redraws | Stays: Nothing was saved | 9 previews |
| Sign in to voice, and voice status | Line in the page: Checking, connected or not | Stays: It's the state of the page | `voice_connect`, `voice_status` |
