// Fixtures for the Corporations and tribes feature stories. Names of pilots other than the
// EVE.character_* one are invented; corporation and alliance ids are real.
import { corporation_logo_items } from '@helpers/corporations/showcase'
import type {
    ApplicationBasic,
    CorporationBasic,
    CorporationObject,
    TribeEventRowUI,
    TribeGroupRefUI,
    DiscordChannelUI,
} from '@dtypes/layout_components'
import type { CorporationLeadershipMember, DiscordBotAccess, DepartureGroup, ExitSurveyForm, FlaggedJoin, HistoryEntry, TrialProgress, TribeMembership, MembershipQueueRow, MembershipReview, MembershipAuditEvent, TribeGroupRequirements, AffiliationImpact, AffiliationTypeDetail, TribeGroupRanks, TribeGroupRosterEntry, TribeGroupExternalGuild, TribeGroupExternalGuildOptions, TribeGroup, TribeGroupPublishing, TribeInvitation } from '@dtypes/api.minmatar.org'
import { EVE } from '../../stories/_controls'

// Corporations -----------------------------------------------------------------------------

export const a_rat: CorporationObject = {
    corporation_id: EVE.corporation_id,
    corporation_name: EVE.corporation_name,
    alliance_id: EVE.alliance_id,
    alliance_name: EVE.alliance_name,
    active: true,
    trial: false,
    corporation_type: 'alliance',
    status: 'available',
}

const other_corps: CorporationObject[] = [
    { corporation_id: 98685730, corporation_name: 'Minmatar Fleet Academy', alliance_id: EVE.alliance_id, alliance_name: EVE.alliance_name, active: true, trial: true, corporation_type: 'alliance', status: 'available' },
    { corporation_id: 98644291, corporation_name: 'Tribal Liberation Force', alliance_id: EVE.alliance_id, alliance_name: EVE.alliance_name, active: true, trial: false, corporation_type: 'alliance', status: 'pending' },
    { corporation_id: 98720311, corporation_name: 'Sebiestor Industrial Combine', alliance_id: EVE.alliance_id, alliance_name: EVE.alliance_name, active: true, trial: false, corporation_type: 'alliance', status: 'available' },
    { corporation_id: 98701177, corporation_name: 'Krusual Trade Syndicate', alliance_id: EVE.alliance_id, alliance_name: EVE.alliance_name, active: true, trial: false, corporation_type: 'associate', status: 'available' },
    { corporation_id: 98733455, corporation_name: 'Thukker Wayfarers', alliance_id: EVE.alliance_id, alliance_name: EVE.alliance_name, active: true, trial: false, corporation_type: 'alliance', status: 'rejected' },
    { corporation_id: 98750812, corporation_name: 'Brutor Vanguard', alliance_id: EVE.alliance_id, alliance_name: EVE.alliance_name, active: true, trial: false, corporation_type: 'militia', status: 'available' },
]

export const corporations_typical: CorporationObject[] = [a_rat, ...other_corps]

/** a_rat with what its slide on Our corporations shows. */
export const a_rat_showcase: CorporationObject = {
    ...a_rat,
    tagline: 'Casual PvP',
    introduction: 'A cult of Minmatar pilots who worship a fictional deity, the Rat, who they believe is the source of their strength.',
    prime_timezones: ['EU', 'US', 'AU'],
}

/** The logo row: one corporation with timezones, the rest list none. */
export const logo_row_items = corporation_logo_items([a_rat_showcase, ...other_corps], (path) => path)

export const corporations_busy: CorporationObject[] = [
    ...corporations_typical,
    ...Array.from({ length: 12 }, (_, i): CorporationObject => ({
        corporation_id: 98800000 + i,
        corporation_name: `Ember Wing ${['Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrot', 'Golf', 'Hotel', 'India', 'Juliet', 'Kilo', 'Lima'][i]}`,
        alliance_id: EVE.alliance_id,
        alliance_name: EVE.alliance_name,
        active: true,
        trial: i % 5 === 0,
        corporation_type: 'alliance',
        status: 'available',
    })),
]

export const corporation_no_alliance: CorporationObject = {
    corporation_id: 98812345,
    corporation_name: 'The Quiet Moon Hauling and Reprocessing Cooperative of the Great Minmatar Republic',
    alliance_id: null,
    alliance_name: null,
    active: true,
    corporation_type: 'public',
    status: 'available',
}

export const corporation_trial: CorporationObject = { ...other_corps[0] }

// Applications -----------------------------------------------------------------------------

export const application_corporation: CorporationBasic = { id: EVE.corporation_id, name: EVE.corporation_name }

export const application_pending: ApplicationBasic = {
    id: 4412,
    applied_corporation: EVE.corporation_id,
    character_id: EVE.character_id,
    character_name: EVE.character_name,
    corporation_id: 98685730,
    corporation_name: 'Minmatar Fleet Academy',
    status: 'pending',
}

export const application_second: ApplicationBasic = {
    id: 4413,
    applied_corporation: EVE.corporation_id,
    character_id: 2119001147,
    character_name: 'Vaska Tennen',
    corporation_id: 1000115,
    corporation_name: 'University of Caille',
    status: 'pending',
}

// A character with no id (id 0) is an application whose pilot didn't resolve: the row names the
// application by id, and offers View and Deny.
export const application_orphan: ApplicationBasic = {
    id: 4414,
    applied_corporation: EVE.corporation_id,
    character_id: 0,
    character_name: 'Unknown pilot',
    corporation_id: 1000115,
    corporation_name: 'University of Caille',
    status: 'pending',
}

// Decided applications, as the records page lists them: outcome and date, no actions but View.
export const application_accepted: ApplicationBasic = {
    ...application_second,
    id: 4380,
    status: 'accepted',
    created_at: '2026-11-02T18:20:00Z',
    updated_at: '2026-11-04T09:15:00Z',
}

export const application_rejected_orphan: ApplicationBasic = {
    ...application_orphan,
    id: 4371,
    status: 'rejected',
    created_at: '2026-10-28T21:00:00Z',
    updated_at: '2026-10-30T12:00:00Z',
}

// Tribe groups and events ------------------------------------------------------------------

export const group_capitals: TribeGroupRefUI = { id: 3, code: 'capitals', name: 'Capitals', tribe_id: 1, tribe_name: 'Warfare' }
export const group_mining: TribeGroupRefUI = { id: 7, code: 'mining', name: 'Mining', tribe_id: 2, tribe_name: 'Supply' }
export const group_long: TribeGroupRefUI = {
    id: 11,
    code: 'long',
    name: 'Faction Warfare Frigate Skirmishers of Amamake',
    tribe_id: 1,
    tribe_name: 'Warfare',
}

const ISO = (day: number, hour: number, minute = 0) => new Date(Date.UTC(2026, 10, day, hour, minute)).toISOString()

export const event_scheduled: TribeEventRowUI = {
    id: 501,
    title: 'Capital Doctrine Night: Nidhoggur logistics',
    cover_url: null,
    starts_at: ISO(24, 19),
    ends_at: ISO(24, 21),
    where_kind: 'stage',
    where_label: 'Capitals Stage',
    recurrence_label: 'Weekly',
    status: 'scheduled',
    interested_count: 23,
    discord_event_url: 'https://discord.com/events/1000/501',
    edit_href: null,
}

export const event_editable: TribeEventRowUI = {
    ...event_scheduled,
    id: 502,
    title: 'Rattini Tribe fleet doctrine review',
    recurrence_label: null,
    where_kind: 'voice',
    where_label: 'Fleet Voice 2',
    interested_count: 8,
    edit_href: '/alliance/tribes/1/3/events/502/edit/',
}

export const event_cancelled: TribeEventRowUI = {
    ...event_scheduled,
    id: 503,
    title: 'Titan assembly at Auga',
    recurrence_label: null,
    status: 'cancelled',
    interested_count: 41,
}

export const event_completed: TribeEventRowUI = {
    ...event_scheduled,
    id: 504,
    title: 'Hauler escort run to Rens',
    starts_at: ISO(15, 18),
    ends_at: ISO(15, 20),
    recurrence_label: null,
    where_kind: 'place',
    where_label: 'Amamake gate',
    status: 'completed',
    interested_count: 17,
}

export const event_no_date: TribeEventRowUI = {
    id: 505,
    title: 'Moon mining kickoff',
    cover_url: null,
    starts_at: null,
    ends_at: null,
    where_kind: 'voice',
    where_label: 'Mining Voice',
    recurrence_label: null,
    status: 'scheduled',
    interested_count: 0,
    discord_event_url: null,
    edit_href: null,
}

export const event_no_end: TribeEventRowUI = { ...event_scheduled, id: 506, ends_at: null, recurrence_label: null }

export const events_week: TribeEventRowUI[] = [event_scheduled, event_editable, event_no_end, event_no_date, event_completed, event_cancelled]

// Trial progress ---------------------------------------------------------------------------

export const trial_on_pace: TrialProgress = { day: 18, on_pace: true, review_day: 28, scale_days: 45, average_days: 34, average_scope: 'corporation' }
export const trial_behind: TrialProgress = { day: 31, on_pace: false, review_day: 28, scale_days: 45, average_days: 34, average_scope: 'corporation' }
export const trial_alliance_average: TrialProgress = { ...trial_on_pace, day: 9, average_days: 38, average_scope: 'alliance' }
export const trial_no_average: TrialProgress = { day: 5, on_pace: true, review_day: 28, scale_days: 45, average_days: null, average_scope: null }
export const trial_below_review_average: TrialProgress = { ...trial_on_pace, average_days: 20 }
export const trial_overdue: TrialProgress = { day: 62, on_pace: false, review_day: 28, scale_days: 45, average_days: 34, average_scope: 'corporation' }

const tz = (...brackets: string[]) => ({ brackets, secondary: [], source: 'declared', weekend: [] })

// Leadership -------------------------------------------------------------------------------

export const leadership_full: CorporationLeadershipMember[] = [
    { character_id: EVE.character_id, character_name: EVE.character_name, role: 'ceo', on_leave: false, timezone: tz('USTZ') },
    { character_id: 2119001147, character_name: 'Vaska Tennen', role: 'director', on_leave: false, timezone: tz('EUTZ') },
    { character_id: 2119002203, character_name: 'Ordan Sebiestor', role: 'director', on_leave: false, timezone: tz('AUTZ') },
    { character_id: 2119003310, character_name: 'Hela Brutori', role: 'director', on_leave: true, timezone: tz('USTZ', 'EUTZ') },
    { character_id: 2119004419, character_name: 'Tavi Krusual', role: 'director', on_leave: false, timezone: tz() },
]
export const leadership_ceo_only: CorporationLeadershipMember[] = [leadership_full[0]]
export const leadership_directors_only: CorporationLeadershipMember[] = leadership_full.slice(1, 3)

// Chief's membership review (docs/tribes/membership-review.md) --------------------------

export const membership_queue_requests: MembershipQueueRow[] = [
    { membership_id: 9101, user_id: 401, character_id: 2119001147, character_name: 'Vaska Tennen', corporation_ticker: 'L3ARN', since: '2026-11-06T10:00:00Z', days: 44, state: 'unqualified' },
    { membership_id: 9102, user_id: 402, character_id: EVE.character_id, character_name: EVE.character_name, corporation_ticker: 'SLTAR', since: '2026-12-01T10:00:00Z', days: 19, state: 'qualified' },
    { membership_id: 9103, user_id: 403, character_id: 2119002203, character_name: 'Ordan Sebiestor', corporation_ticker: 'FOSFO', since: '2026-12-17T10:00:00Z', days: 3, state: 'qualified' },
]

export const membership_queue_members: MembershipQueueRow[] = [
    { membership_id: 9201, user_id: 501, character_id: 2119003310, character_name: 'Hela Brutori', corporation_ticker: 'FOSFO', since: '2026-01-12T10:00:00Z', days: 342, state: 'active' },
    { membership_id: 9202, user_id: 502, character_id: 2119004419, character_name: 'Tavi Krusual', corporation_ticker: 'SLTAR', since: '2026-10-15T10:00:00Z', days: 66, state: 'unqualified' },
    { membership_id: 9203, user_id: 503, character_id: 2119001147, character_name: 'Vaska Tennen', corporation_ticker: 'A-RAT', since: '2026-09-02T10:00:00Z', days: 109, state: 'inactive' },
]

// Expiry dates far ahead, so the invites stay open; "days left" isn't asserted.
const invitation = (id: number, character_name: string, extra: Partial<TribeInvitation> = {}): TribeInvitation => ({
    id, character_name, tribe_id: 1, tribe_name: 'Capitals', tribe_group_id: 3, tribe_group_name: 'Dreads',
    user_id: 600 + id, character_id: 2119003310, corporation_id: 98713904, corporation_name: 'Soltech Armada',
    invited_by_id: 402, invited_by_character_id: EVE.character_id, invited_by_name: EVE.character_name, note: '', status: 'pending',
    created_at: '2026-12-18T10:00:00Z', expires_at: '2027-01-01T10:00:00Z', responded_at: null, joined_character_count: null, dm_status: 'sent', dm_error: '',
    ...extra,
})
export const tribe_invitation_delivered = invitation(1, 'Doran Kett', { note: 'You were great last time. Come back.' })
export const tribe_invitation_undelivered = invitation(2, 'Lafey Tennen', { dm_status: 'skipped', dm_error: 'Discord DM forbidden (403)' })
export const tribe_invitation_declined = invitation(3, 'Keva Brutori', { status: 'declined', responded_at: '2026-12-19T10:00:00Z' })
export const tribe_invitations: TribeInvitation[] = [tribe_invitation_delivered, tribe_invitation_undelivered, tribe_invitation_declined]

const review_requirements: MembershipReview['requirements'] = [
    {
        requirement_id: 31,
        met: true,
        assets_title: 'Naglfar',
        assets_on_staging: true,
        assets_met: true,
        assets_counted: 1,
        asset_characters: 2,
        assets: [
            { type_id: 19722, type_name: 'Naglfar', character_name: 'Laz Hauling', location_name: 'Amamake - Freeport', counts: true },
            { type_id: 19722, type_name: 'Naglfar', character_name: EVE.character_name, location_name: 'Jita IV - Moon 4 - Caldari Navy Assembly Plant', counts: false },
        ],
        skill_characters: [],
        skills: [],
        skills_met: null,
        skills_complete: [],
    },
    {
        requirement_id: 32,
        met: true,
        assets_title: null,
        assets_on_staging: false,
        assets_met: null,
        assets_counted: 0,
        asset_characters: 0,
        assets: [],
        skill_characters: ['Laz Hauling', EVE.character_name],
        skills: [
            { skill_id: 3344, skill_name: 'Capital Ships', minimum_level: 4, levels: [5, 4] },
            { skill_id: 20532, skill_name: 'Minmatar Dreadnought', minimum_level: 3, levels: [3, 2] },
        ],
        skills_met: true,
        skills_complete: [2, 1],
    },
]

export const membership_review_request: MembershipReview = {
    membership_id: 9102,
    group_name: 'Dreads',
    welcome_note: 'Welcome to Dreads. Form-ups are posted in #dreads.',
    status: 'pending',
    character_id: EVE.character_id,
    character_name: EVE.character_name,
    corporation_id: EVE.corporation_id,
    corporation_name: 'Soltech Armada',
    corporation_joined_at: '2026-09-01T10:00:00Z',
    corporation_days: 110,
    applied_at: '2026-12-01T10:00:00Z',
    waiting_days: 19,
    approved_at: null,
    member_days: null,
    characters: [
        { character_id: EVE.character_id, character_name: EVE.character_name, corporation_name: 'Soltech Armada', is_main: true, applied: true, skill_points: 48_200_000 },
        { character_id: 2119001147, character_name: 'Laz Hauling', corporation_name: 'Soltech Armada', is_main: false, applied: true, skill_points: 61_500_000 },
        { character_id: 2119002203, character_name: 'Laz Scout', corporation_name: 'Soltech Armada', is_main: false, applied: false, skill_points: 9_100_000 },
    ],
    requirements: review_requirements,
    trial_requirement: { met: true, full_member_since: '2026-10-14T10:00:00Z' },
    compare: {
        scope: 'corporation',
        corporation_id: EVE.corporation_id,
        corporation_name: 'Soltech Armada',
        signals: [
            { signal: 'fleets', tier: 'above', percentile: 71 },
            { signal: 'kills', tier: 'average', percentile: 52 },
            { signal: 'voice', tier: 'well_above', percentile: 90 },
        ],
    },
    trial: {
        started_at: '2026-09-01T10:00:00Z',
        ended_at: '2026-10-14T10:00:00Z',
        promoted_by: 'Hela Brutori',
        days: 43,
        average_days: 52,
        average_scope: 'corporation',
        weekly_fleets: [2, 4, 3, 5, 4, 3, 4],
        doctrine_fleets: 25,
        helpful_fleets: 23,
        kills: 31,
    },
    group_activity: null,
    history: [
        {
            id: 77,
            kind: 'denied',
            at: '2026-08-30T10:00:00Z',
            by_name: 'Hela Brutori',
            by_self: false,
            reason: 'missing_asset',
            reason_label: 'Missing a required ship or asset',
            message: 'Your Naglfar is in Jita. Move it to staging and apply again.',
            reapply_after: '2026-09-29T10:00:00Z',
        },
    ],
}

export const membership_review_member: MembershipReview = {
    ...membership_review_request,
    status: 'active',
    approved_at: '2026-10-15T10:00:00Z',
    member_days: 66,
    waiting_days: null,
    trial: null,
    group_activity: {
        fleets: 7,
        fleets_tier: 'above',
        kills: 12,
        kills_tier: 'average',
        last_fleet_at: '2026-12-14T19:00:00Z',
        last_fleet_ship: 'Naglfar',
    },
}

export const membership_review_open: MembershipReview = {
    ...membership_review_request,
    membership_id: 9103,
    requirements: [],
    trial_requirement: null,
    compare: null,
    trial: null,
    history: [],
}

export const membership_audit: MembershipAuditEvent[] = [
    { ...membership_review_request.history[0], id: 81, kind: 'approved', at: '2026-12-19T18:00:00Z', reason: null, reason_label: null, message: null, reapply_after: null, membership_id: 9201, pilot_name: 'Hela Brutori', pilot_character_id: 2119003310 },
    { ...membership_review_request.history[0], membership_id: 9102, pilot_name: EVE.character_name, pilot_character_id: EVE.character_id },
]

export const membership_declined: TribeMembership = {
    id: 9102,
    user_id: 402,
    tribe_group_id: 3,
    tribe_group_name: 'Dreads',
    tribe_id: 1,
    status: 'inactive',
    rank_id: null,
    rank_code: null,
    rank_name: null,
    inactive_reason: 'denied',
    requirement_snapshot: null,
    created_at: '2026-12-01T10:00:00Z',
    approved_by_id: null,
    approved_at: null,
    left_at: '2026-12-20T10:00:00Z',
    primary_character_id: EVE.character_id,
    primary_character_name: EVE.character_name,
    characters: [],
    reapply_after: '2027-01-19T10:00:00Z',
    decision_reason: 'missing_asset',
    decision_reason_label: 'Missing a required ship or asset',
    decision_message: 'Your Naglfar is in Jita. Move it to staging and apply again.',
    decided_at: '2026-12-20T10:00:00Z',
    decided_by_name: 'Hela Brutori',
}

export const membership_declined_quiet: TribeMembership = {
    ...membership_declined,
    decision_reason: null,
    decision_reason_label: null,
    decision_message: null,
    decided_by_name: null,
    reapply_after: null,
}


// Departures tab (#3198): invented pilots; 1000167 is Pator Tech School, a real NPC corporation.
const departure = (fields: Partial<DepartureGroup>): DepartureGroup => ({
    departure_ids: [101],
    character_id: 2112000101,
    character_name: 'Arkan Veld',
    alt_names: [],
    registered: true,
    months_in_corporation: 14,
    first_missing_at: '2026-11-20T12:00:00Z',
    destination_corporation_id: 1000167,
    destination_name: 'Pator Tech School',
    kind: 'exit',
    destination_is_npc: true,
    reason: '',
    can_rejoin: null,
    note: '',
    flag_id: null,
    survey_sent_at: null,
    ...fields,
})

export const departures_open: DepartureGroup[] = [
    departure({}),
    departure({ departure_ids: [102], character_id: 2112000102, character_name: 'Mira Stonehand', registered: false, months_in_corporation: null, destination_name: 'Republic University', destination_corporation_id: 1000168 }),
    departure({ departure_ids: [103], character_id: 2112000103, character_name: 'Kesh Varo', months_in_corporation: 3, kind: 'alliance_move', destination_is_npc: false, destination_corporation_id: 98000002, destination_name: 'Tribal Liberation Force', reason: 'left' }),
    departure({ departure_ids: [104], character_id: 2112000104, character_name: 'Dren Halvik', months_in_corporation: 1, reason: 'kicked_other', can_rejoin: false, note: 'Awoxed a corp Orca', flag_id: 7 }),
]

export const departures_answered: DepartureGroup[] = [
    departure({ reason: 'kicked_inactive', can_rejoin: true }),
    departure({ departure_ids: [105], character_id: 2112000105, character_name: 'Lyss Corran', reason: 'left', survey_sent_at: '2026-11-06T12:00:00Z' }),
]

export const departures_with_alts: DepartureGroup[] = [
    departure({ departure_ids: [106, 107, 108], character_id: 2112000106, character_name: 'Toren Ashblade', alt_names: ['Toren Alt', 'Toren Hauler'], kind: 'exit', destination_is_npc: false, destination_corporation_id: 98000003, destination_name: 'Brave Newbies Inc.' }),
]

// Alliance history on the application page (#3198): invented corporations and pilots.
export const history_flagged: HistoryEntry[] = [
    { departure_id: 1, corporation_id: 98000001, corporation_name: 'Example Corp', left_at: '2026-11-09T12:00:00Z', reason: 'kicked_other', can_rejoin: false, note: 'Awoxed a corp Orca', answered_by_name: 'Arkan Veld', flag_active: true },
    { departure_id: 2, corporation_id: 98000002, corporation_name: 'Second Corp', left_at: '2026-09-02T12:00:00Z', reason: 'kicked_inactive', can_rejoin: true, note: 'Gone 3 months, no word', answered_by_name: 'Sela Morn', flag_active: false },
    { departure_id: 3, corporation_id: 98000003, corporation_name: 'Third Corp', left_at: '2026-05-14T12:00:00Z', reason: 'left', can_rejoin: null, note: '', answered_by_name: 'Toma Vey', flag_active: false },
]

export const history_inactive_only: HistoryEntry[] = [history_flagged[1]]

export const flagged_joins: FlaggedJoin[] = [
    { id: 1, character_id: 2112000104, character_name: 'Dren Halvik', seen_at: '2026-11-22T12:00:00Z', removal_expected: false, flags: [history_flagged[0]] },
    { id: 2, character_id: 2112000109, character_name: 'Vex Arlen', seen_at: '2026-11-21T12:00:00Z', removal_expected: true, flags: [history_flagged[0]] },
]

// Exit survey page (#3198): the questions of definition version 1.
const survey_question = (key: string, type: string, label: string, fields: Record<string, unknown> = {}) => ({
    key, type, label, help: '', choices: [] as string[], rows: [], required: false, trendable: false,
    group: '', scale_labels: null as string[] | null, scale_kind: '', context: null, ...fields,
})
const survey_ratings = (corporation: string) => ({
    key: 'exit.ratings', title: 'Your time in the corporation', description: '',
    questions: [
        survey_question('exit.enjoyment', 'scale5', `Overall, how much did you enjoy ${corporation}?`, { required: true, scale_labels: ['Not at all', 'A lot'] }),
        survey_question('exit.leadership', 'scale5', 'Leadership', { required: true, scale_labels: ['Poor', 'Great'] }),
        survey_question('exit.activity', 'scale5', 'Activity and content', { required: true, scale_labels: ['Poor', 'Great'] }),
        survey_question('exit.welcome', 'scale5', 'Feeling welcome and included', { required: true, scale_labels: ['Poor', 'Great'] }),
    ],
})

export const exit_survey_form = {
    definition_key: 'exit', title: 'Exit survey', corporation_id: 98000001, corporation_name: 'Example Corp',
    character_name: 'Kesh Varo', member_from: '2026-08-02T12:00:00Z', member_to: '2026-11-15T12:00:00Z',
    kind: 'exit', new_corporation_name: null,
    blocks: [
        survey_ratings('Example Corp'),
        { key: 'exit.leaving', title: 'Leaving', description: '', questions: [
            survey_question('exit.why_left', 'multi', 'Why did you leave?', { help: 'Pick any that fit', choices: ['I was inactive in EVE', 'The corporation was inactive', 'Leadership issues', 'Timezone', 'I wanted different content', 'I joined friends elsewhere', "I'm quitting EVE", 'Other'] }),
            survey_question('exit.problem', 'text', 'Was there a problem with the corporation we should know about?'),
            survey_question('exit.anything_else', 'text', 'Anything else?'),
        ] },
    ],
} as unknown as ExitSurveyForm

export const alliance_move_survey_form = {
    ...exit_survey_form, definition_key: 'alliance_move', title: 'Alliance move survey', kind: 'alliance_move',
    new_corporation_name: 'Tribal Liberation Force', member_from: null,
    blocks: [
        survey_ratings('Example Corp'),
        { key: 'move.moving', title: 'Moving', description: '', questions: [
            survey_question('move.why', 'text', 'Why did you move to Tribal Liberation Force?'),
            survey_question('move.onboarding', 'scale5', "What was Tribal Liberation Force's onboarding like?", { scale_labels: ['Poor', 'Great'] }),
        ] },
    ],
} as unknown as ExitSurveyForm

// Affiliation types page (#3004) -------------------------------------------------------------

export const affiliation_type: AffiliationTypeDetail = {
    affiliation_id: 1,
    name: 'Alliance',
    default: false,
    requires_trial: true,
    corporations: [
        { corporation_id: 98000001, name: 'Example Corp', ticker: 'EXMPL', registered_pilots: 42 },
        { corporation_id: 98000002, name: 'Sample Academy', ticker: 'SMPL', registered_pilots: 58 },
    ],
    alliance_count: 1,
    faction_count: 0,
    pilot_count: 3,
    history: [
        { corporation_name: 'Example Corp', action: 'added', changed_by: 'Arkan Veld', changed_at: '2026-12-02T19:04:00Z' },
        { corporation_name: 'Test Corp', action: 'removed', changed_by: null, changed_at: '2026-11-28T11:20:00Z' },
    ],
}

export const affiliation_removal: AffiliationImpact = {
    pilots: 42,
    moves: [
        { from_type: 'Alliance', to_type: 'Associate', count: 36 },
        { from_type: 'Alliance', to_type: 'Guest', count: 4 },
    ],
    keeps: [{ affiliation: 'Alliance', via: 'character', count: 2 }],
    trials_starting: 0,
    trials_ending: 3,
    leave_ending: 2,
}

// Tribe group requirements editor (#3001) ---------------------------------------------------

export const tribe_group_requirements: TribeGroupRequirements = {
    requirements: [
        {
            id: 11,
            locked: false,
            qualifying_skills: [
                { skill_type_id: 20525, skill_name: 'Minmatar Dreadnought', minimum_level: 4 },
                { skill_type_id: 20533, skill_name: 'Capital Ships', minimum_level: 3 },
            ],
            asset_types: [
                { type_id: 19722, type_name: 'Naglfar', location_ids: [1022167642188] },
            ],
        },
        {
            id: 12,
            locked: false,
            qualifying_skills: [],
            asset_types: [
                { type_id: 73790, type_name: 'Naglfar Fleet Issue', location_ids: [] },
            ],
        },
    ],
    locations: [
        { location_id: 1022167642188, name: 'Amamake - Staging', active: true },
        { location_id: 1030049082711, name: 'Huola - Forward', active: true },
    ],
}

// A ship still names a staging that is no longer active (#3276 review).
export const tribe_group_requirements_inactive_staging: TribeGroupRequirements = {
    requirements: [
        {
            ...tribe_group_requirements.requirements[0],
            asset_types: [
                { type_id: 19722, type_name: 'Naglfar', location_ids: [1022167642188, 1022734985679] },
            ],
        },
    ],
    locations: [
        ...tribe_group_requirements.locations,
        { location_id: 1022734985679, name: 'Old Hek - Staging', active: false },
    ],
}

// One requirement left: removing it opens the group (#3276).
export const tribe_group_requirements_last: TribeGroupRequirements = {
    requirements: [tribe_group_requirements.requirements[0]],
    locations: tribe_group_requirements.locations,
}

export const tribe_group_requirements_empty: TribeGroupRequirements = {
    requirements: [],
    locations: tribe_group_requirements.locations,
}

// Tribe group ranks editor (#3001) ----------------------------------------------------------

export const tribe_group_ranks: TribeGroupRanks = {
    ranks: [
        { id: 21, name: 'Strategic FC', code: 'strategic', sort_order: 10, discord_role: 'Strategic FC', previous_role: null, suggested_role: 'Fleet Commanders Strategic FC', holders: 4, locked: false },
        { id: 22, name: 'Skirmish FC', code: 'skirmish', sort_order: 20, discord_role: null, previous_role: null, suggested_role: 'Fleet Commanders Skirmish FC', holders: 9, locked: false },
        { id: 23, name: 'Warzone FC', code: 'warzone', sort_order: 30, discord_role: null, previous_role: 'Warzone FC', suggested_role: 'Fleet Commanders Warzone FC', holders: 2, locked: false },
    ],
    can_link_roles: false,
}

// What our bot may do on a Discord server (#4210) -----------------------------------------

const DISCORD_BOT_ABILITIES: Record<string, string[]> = {
    corporation: ['view', 'invite', 'post', 'ping', 'roles', 'names', 'kick'],
    campaign_ally: ['view', 'post', 'ping'],
    campaign_ours: ['view', 'post', 'ping', 'roles', 'invite', 'read'],
    tribe: ['view', 'roles', 'names'],
    tribe_group: ['view', 'roles', 'invite', 'names', 'kick'],
}

/** The list for one use, with the abilities in `on` turned on. */
export function discord_bot_access(use: string, on: string[], extra: Partial<DiscordBotAccess> = {}): DiscordBotAccess {
    return {
        use,
        administrator: false,
        known: true,
        abilities: DISCORD_BOT_ABILITIES[use].map((key) => ({
            key,
            elsewhere: false,
            always: key === 'view' || (key === 'post' && use.startsWith('campaign')),
            on: on.includes(key),
        })),
        lost_channels: [],
        ...extra,
    }
}

// Tribe group secondary Discord server (#3001) ----------------------------------------------

export const tribe_group_external_guild: TribeGroupExternalGuild = {
    binding: {
        guild_id: '834087499658952735',
        guild_name: 'Fishermen',
        member_role_id: '1543301902375329922', member_role_name: 'Fisherman',
        alert_channel_id: '1543302547157286972',
        alert_channel_name: 'info-fl33t',
        is_active: true,
        live_seats: 12,
        stuck_seats: 1,
    },
    guilds: [],
    bot_access: discord_bot_access('tribe_group', ['view', 'roles', 'invite', 'names', 'kick']),
    bot_available: true,
    can_edit: false,
}

export const tribe_group_external_guild_options: TribeGroupExternalGuildOptions = {
    roles: [
        { id: '1543301902375329922', name: 'Minmatar Fleet Alliance' },
        { id: '1543301902375329923', name: 'Guests' },
    ],
    channels: [
        { id: '1543302547157286972', name: 'info-fl33t' },
        { id: '1543302547157286973', name: 'general' },
    ],
}

/** A bulk status answer's members that won't change (#3000). */
export const bulk_status_refused = [{ name: 'Bravo', detail: 'Already on leave' }]

// Tribe group members with rank pickers (#3317) ---------------------------------------------

const roster_row = (membership_id: number, name: string, rank: { id: number, code: string, name: string, sort_order: number } | null): TribeGroupRosterEntry => ({
    user_id: membership_id + 1000,
    membership_id,
    primary_character_id: EVE.character_id,
    primary_character_name: name,
    corporation_id: EVE.corporation_id,
    corporation_name: 'Minmatar Fleet Associates',
    rank_id: rank?.id ?? null,
    rank_code: rank?.code ?? null,
    rank_name: rank?.name ?? null,
    rank_sort_order: rank?.sort_order ?? null,
    approved_at: '2026-10-01T12:00:00Z',
})

export const tribe_group_roster: TribeGroupRosterEntry[] = [
    roster_row(31, 'Strategic Pilot', { id: 21, code: 'strategic', name: 'Strategic FC', sort_order: 10 }),
    roster_row(32, 'Skirmish Pilot', { id: 22, code: 'skirmish', name: 'Skirmish FC', sort_order: 20 }),
    roster_row(33, 'New Pilot', null),
]

// A Dreads group with one chief that wants two, as a
// member of 30 days or more sees it (TribeGroupChiefSeats).
export const tribe_group_chief_seats: TribeGroup = {
    id: 7,
    tribe_id: 3,
    tribe_name: 'Capitals',
    code: 'capitals.dreads',
    name: 'Dreads',
    description: 'Siege green.',
    content: '',
    discord_channel_id: null,
    chief: { character_id: EVE.character_id, character_name: EVE.character_name },
    chiefs: [
        { label: 'USTZ', timezones: ['USTZ', 'EUTZ'], user_id: 41, chief: { character_id: EVE.character_id, character_name: EVE.character_name }, is_open: false, has_volunteered: false, offer_count: 0 },
        { label: '', timezones: [], user_id: null, chief: null, is_open: true, has_volunteered: false, offer_count: 0 },
    ],
    chief_target: 2,
    acting_chief: { character_id: EVE.character_id, character_name: EVE.character_name },
    chief_is_interim: false,
    can_appoint_chief: false,
    can_set_chief: false,
    has_volunteered: false,
    can_volunteer_chief: true,
    chief_volunteer_from: null,
    chief_offer_id: null,
    can_seat_chief: false,
    is_active: true,
    member_count: 14,
    requirements: [],
    ranks: [],
    required_token_type: null,
    require_off_trial: false,
    allowed_affiliations: [],
    can_apply: true,
    can_manage: false,
    roster_hidden: false,
    is_member: true,
    can_post: false,
    can_schedule_fleets: false,
    can_create_events: false,
    allow_alliance_posts: true,
    allow_open_fleets: false,
    invite_only: false,
    posts_enabled: true,
    fleets_enabled: true,
    events_enabled: true,
    effective_discord_channel_id: null,
    discord_role_name: null,
}

/** A group's publishing settings as its chief gets them: the channel is a superuser's to choose. */
export const tribe_group_publishing: TribeGroupPublishing = {
    group_id: 7,
    post_policy: 'chiefs',
    fleet_policy: 'chiefs',
    event_policy: 'chiefs',
    post_publishers: [],
    fleet_publishers: [],
    event_publishers: [],
    allow_alliance_posts: false,
    allow_open_fleets: false,
    fleets_enabled: true,
    events_enabled: true,
    track_mining_by_default: false,
    freight_notifications_available: false,
    freight_contract_alerts: false,
    freight_daily_summary: false,
    roundup_enabled: true,
    roundup_hour: 20,
    discord_channel_id: '1172908092573360149',
    can_link_channel: false,
    effective_discord_channel_id: '1172908092573360149',
    effective_discord_channel_name: 'dreads',
    discord_role_name: 'Tribe Group - Dreads',
    welcome_note: '',
}

export const tribe_group_discord_channels: DiscordChannelUI[] = [
    { id: '1172908092573360150', name: 'capitals', type: 'text' },
    { id: '1172908092573360149', name: 'dreads', type: 'text' },
]
