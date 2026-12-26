import type { components, operations } from './generated/api'

/**
 * Backend schemas, generated from the API's OpenAPI document (npm run gen:api).
 * New API types come from here, never as a hand-written copy:
 *     export type Thing = ApiResponse<'ThingResponse'>
 */
type Schemas = components['schemas']

/** Every field present, all the way down: Ninja serializes the whole model, sending null for an unset field. */
type Complete<T> = T extends (infer Item)[] ? Complete<Item>[]
    : T extends object ? { [Key in keyof T]-?: Complete<T[Key]> }
    : T

/** A response body. The API sends every field (null when unset), so none is optional. */
export type ApiResponse<Name extends keyof Schemas> = Complete<Schemas[Name]>

/** A request body: fields with a default may be left out. */
export type ApiRequest<Name extends keyof Schemas> = Schemas[Name]

/** The JSON body of an operation whose body is optional (declared in openapi_extra, so it has no named schema). */
export type ApiOperationBody<Name extends keyof operations> =
    NonNullable<operations[Name]['requestBody']> extends { content: { 'application/json': infer Body } } ? Body : never

export interface Skill {
    active_skill_level:   number;
    skill_id:             number;
    skillpoints_in_skill: number;
    trained_skill_level:  number;
}

export type GroupStatus = 'available' | 'requested' | 'confirmed'

export interface Group {
    id:             number;
    name:           string;
    description:    string | null;
    image_url:      string | null;
    officers?:      number[];
    directors?:     number[];
    members:        number[];
    content?:       string;
}

export interface TribeCharacterRef {
    character_id:   number;
    character_name: string;
}

export type DiscordNickname = ApiResponse<'DiscordNicknameSchema'>
export type AccountDeletionSummary = ApiResponse<'AccountDeletionSummarySchema'>
export type Assistants = ApiResponse<'AssistantsSchema'>
export type AssistantAsk = ApiResponse<'AssistantAskSchema'>
export type AssistantCall = ApiResponse<'RecentCallSchema'>
export type ShipOrderCatalog = ApiResponse<'ShipOrderCatalog'>
export type MyShipOrders = ApiResponse<'MyShipOrders'>
export type MyShipOrder = ApiResponse<'MyShipOrder'>
export type ShipOrderSupply = ApiResponse<'ShipOrderSupply'>
export type SupplyOrder = ApiResponse<'SupplyOrder'>
export type SourcingState = ApiResponse<'SourcingState'>
export type SourcingNeed = ApiResponse<'SourcingNeed'>
export type SourcingMine = ApiResponse<'SourcingMine'>
export type SourcingManage = ApiResponse<'SourcingManage'>
export type SourcingPosted = ApiResponse<'SourcingPosted'>
export type SourcingRecommended = ApiResponse<'SourcingRecommended'>
export type SourcingClaimant = ApiResponse<'SourcingClaimant'>
export type ShipsState = ApiResponse<'ShipsState'>
export type ShipHaulerRun = ApiResponse<'HaulerRun'>
export type ShipBooking = ApiResponse<'ShipBookingOut'>
export type MyShipBooking = ApiResponse<'MyBooking'>
export type ShipRun = ApiResponse<'RunOut'>
export type ShipOfferOptions = ApiResponse<'OfferOptions'>
export type ShipHaulingOverview = ApiResponse<'ShipHaulingOverview'>
export type FeatureCharacter = ApiResponse<'FeatureCharacterResponse'>
export type PrimaryCharacter = ApiResponse<'PrimaryCharacterResponse'>
export type CorporationAffiliations = ApiResponse<'CorporationAffiliations'>
export type AffiliationTypeSummary = ApiResponse<'AffiliationTypeSummary'>
export type AffiliationTypeDetail = ApiResponse<'AffiliationTypeDetail'>
export type AffiliationCorporationMatch = ApiResponse<'AffiliationCorporationMatch'>
export type AffiliationImpact = ApiResponse<'AffiliationImpact'>

export type CorporationMemberAccess = ApiResponse<'CorporationMemberAccess'>
export type CorporationMemberStatusBulk = ApiResponse<'CorporationMemberStatusBulkResponse'>
export type CorporationMemberStatusBulkAction = ApiRequest<'CorporationMemberStatusBulkRequest'>['action']
export type CorporationTakesApplications = ApiResponse<'CorporationTakesApplications'>
export type CorporationActivityFocus = ApiResponse<'CorporationActivityFocus'>
export type CorporationActivityFocusUpdate = ApiRequest<'CorporationActivityFocusUpdate'>
export type DiscordNicknamePatch = ApiRequest<'DiscordNicknamePatchSchema'>
export type CampaignStructureOwnerCheck = ApiResponse<'StructureOwnerCheckOut'>
export type CampaignStructureOwnerCheckRequest = ApiRequest<'StructureOwnerCheckRequest'>

export type TimezoneTag = ApiResponse<'TimezoneTag'>
export type TribeQualifyingAssetType = ApiResponse<'QualifyingAssetTypeSchema'>
export type TribeGroupExternalGuild = ApiResponse<'GroupExternalGuildResponse'>
export type TribeGroupExternalGuildOptions = ApiResponse<'GuildOptionsResponse'>
export type TribeGroupExternalGuildIn = ApiRequest<'ExternalGuildBindingIn'>
export type TribeGroupRanks = ApiResponse<'TribeGroupRanksResponse'>
export type TribeGroupRankEdit = ApiResponse<'RankOut'>
export type TribeGroupRankIn = ApiRequest<'RankIn'>
export type TribeGroupRankPatch = ApiRequest<'RankPatch'>
export type TribeGroupMemberRank = ApiResponse<'MembershipRankOut'>
export type TribeGroupMemberRankIn = ApiRequest<'MembershipRankIn'>
export type TribeGroupRequirement = ApiResponse<'RequirementSchema'>
export type TribeGroupRequirements = ApiResponse<'TribeGroupRequirementsResponse'>
export type TribeGroupRequirementIn = ApiRequest<'RequirementIn'>
export type FittingBuyCustomFitCheck = ApiResponse<'CustomFitCheckResponse'>

export interface TribeQualifyingSkill {
    skill_type_id:  number;
    skill_name:     string;
    minimum_level:  number;
}

export interface TribeRequirement {
    id:                     number;
    asset_types:            TribeQualifyingAssetType[];
    qualifying_skills:      TribeQualifyingSkill[];
}

export interface TribeGroupRank {
    id:         number;
    code:       string;
    name:       string;
    sort_order: number;
}

export interface TribeAffiliationRef {
    id:   number;
    name: string;
}

export type TribeGroup = ApiResponse<'TribeGroupSchema'>

// Tribe publishing (docs/tribes/tribe-publishing.md)
export type HostGroupRef = ApiResponse<'HostGroupRef'>
/** 403 body for a members-only fleet or post: names the group, hides the content. */
export type RestrictedResponse = ApiResponse<'RestrictedResponse'>
export type PublishingKind = ApiResponse<'PublishingKind'>
export type PublishingPolicy = ApiResponse<'PublishingPolicy'>
export type TribeGroupPublisher = ApiResponse<'PublisherSchema'>
export type TribeGroupPublishing = ApiResponse<'TribeGroupPublishingSchema'>
/** The chief's membership page (docs/tribes/membership-review.md). */
export type MembershipQueue = ApiResponse<'MembershipQueueSchema'>
export type MembershipQueueRow = ApiResponse<'MembershipQueueRowSchema'>
export type MembershipReview = ApiResponse<'MembershipReviewSchema'>
export type MembershipReviewRequirement = ApiResponse<'ReviewRequirementSchema'>
export type MembershipEvent = ApiResponse<'MembershipEventSchema'>
export type MembershipAuditEvent = ApiResponse<'AuditEventSchema'>
export type ApproveMembership = ApiOperationBody<'tribes_endpoints_memberships_post_membership_approve_post_membership_approve'>
export type DenyMembership = ApiOperationBody<'tribes_endpoints_memberships_post_membership_deny_post_membership_deny'>
export type TribeGroupPublishingPatch = ApiRequest<'TribeGroupPublishingPatch'>
export type PublishableGroup = ApiResponse<'PublishableGroupSchema'>
/** A corporation that follows a group's fleet posts in its own Discord. */
export type GroupCorporationFollow = ApiResponse<'GroupCorporationFollowSchema'>
export type GroupCorporationFollowDecision = ApiRequest<'CorporationFollowDecisionRequest'>
/** A corporation's Settings > Fleet pings: its follows and its server's channels. */
export type CorporationFleetFollows = ApiResponse<'CorporationFleetFollows'>
export type CorporationFleetFollow = ApiResponse<'CorporationFleetFollow'>
export type CorporationFleetFollowUpdate = ApiRequest<'CorporationFleetFollowUpdate'>
export type CorporationForwardingRules = ApiResponse<'CorporationForwardingRules'>
export type CorporationForwardingRuleUpdate = ApiRequest<'CorporationForwardingRuleUpdate'>
export type CorporationForwardingPauseUpdate = ApiRequest<'CorporationForwardingPauseUpdate'>
export type DiscordChannelKind = ApiResponse<'DiscordChannelKind'>
export type DiscordChannel = ApiResponse<'DiscordChannelSchema'>
export type TribeEventRecurrence = ApiResponse<'EventRecurrence'>
export type TribeEventWhereKind = ApiResponse<'EventWhereKind'>
export type TribeEventStatus = ApiResponse<'EventStatus'>
export type TribeEvent = ApiResponse<'TribeEventSchema'>
export type TribeEventCreate = ApiRequest<'TribeEventCreate'>
export type TribeEventPatch = ApiRequest<'TribeEventPatch'>
export type TribeCreate = ApiRequest<'TribeCreateRequest'>
export type TribeGroupCreate = ApiRequest<'TribeGroupCreateRequest'>
export type TribeStructurePatch = ApiRequest<'StructurePatchRequest'>
export type TribeEventPreview = ApiResponse<'TribeEventPreviewSchema'>
export type TribeEventAnnouncementPreview = ApiResponse<'TribeEventAnnouncementPreview'>

// Tribe group invitations (docs/tribes/tribe-invitations.md)
export type TribeInvitation = ApiResponse<'InvitationSchema'>
export type TribeInvitationCandidate = ApiResponse<'InvitationCandidateSchema'>
export type TribeInvitationsSend = ApiRequest<'SendInvitationsRequest'>

export type Tribe = ApiResponse<'TribeSchema'>
// Chief volunteers (docs/tribes/interim-chiefs.md)
export type TribeChiefVolunteer = ApiResponse<'ChiefVolunteerSchema'>
export type TribeChiefCandidate = ApiResponse<'ChiefCandidateSchema'>
export type TribeChiefSeat = ApiResponse<'ChiefSeatSchema'>
export type TribeChiefTarget = ApiResponse<'ChiefTargetSchema'>
// Superuser configuration and chief tools (docs/tribes/group-settings.md)
export type TribeGroupConfig = ApiResponse<'GroupConfigSchema'>
export type TribeGroupRules = ApiResponse<'GroupRulesSchema'>
export type TribeGroupRulesPatch = ApiRequest<'GroupRulesPatch'>
export type TribeGroupGrant = ApiResponse<'GrantSchema'>
export type TribeConfigLog = ApiResponse<'ConfigLogSchema'>
export type TribeConfigChange = ApiResponse<'ConfigChangeSchema'>
export type TribeSettingsPatch = ApiRequest<'TribeSettingsPatch'>
export type TribeGroupAboutPatch = ApiRequest<'GroupAboutPatch'>
export type TribeChiefStepDown = ApiResponse<'StepDownOut'>

export type TribeGroupRosterEntry = ApiResponse<'TribeGroupRosterEntrySchema'>

export interface TribeGroupShowcaseContributor {
    character_id:       number | null;
    character_name:     string;
    metric_key:         string;
    metric_value:       number | string;
    values:             Record<string, number>;
}

export interface TribeShowcaseBestMonth {
    month:              string;
    value:              number;
}

export interface TribeShowcaseHull {
    type_id:            number;
    name:               string;
    count:              number;
}

export interface TribeShowcaseWeek {
    week_start:         string;
    lp:                 number;
}

export interface TribeShowcaseWelcomed {
    character_id:       number;
    character_name:     string;
    promoted_at:        string;
}

export interface TribeShowcaseFixedTicket {
    pilot_character_id: number | null;
    pilot_name:         string;
    category:           string;
    closed_by:          string;
    hours:              number;
}

export interface TribeShowcaseWork {
    kind:               'post' | 'video' | 'vod' | 'stream';
    title:              string;
    post_id:            number | null;
    url:                string;
    thumbnail_url:      string;
    published_at:       string;
    author:             string;
}

export interface TribeShowcaseCatch {
    killmail_id:            number;
    ship_type_id:           number;
    ship_name:              string;
    ship_class:             string;
    victim_corporation_id:  number | null;
    killed_at:              string;
    hunters:                number;
}

/** Group-page extras; which keys exist depends on the group. */
export interface TribeShowcaseHighlights {
    best_month?:        TribeShowcaseBestMonth | null;
    best_quarter?:      number;
    record_week_lp?:    number;
    all_time?:          Record<string, number | null>;
    hulls?:             TribeShowcaseHull[];
    weekly?:            TribeShowcaseWeek[];
    welcomed?:          TribeShowcaseWelcomed[];
    fixed?:             TribeShowcaseFixedTicket[];
    latest_work?:       TribeShowcaseWork[];
    catches?:           TribeShowcaseCatch[];
}

export interface TribeGroupShowcase {
    group_id:           number;
    group_code:         string;
    group_name:         string;
    period:             string;
    period_start:       string | null;
    period_end:         string | null;
    manual:             boolean;
    warming?:           boolean;
    message:            string;
    totals:             Record<string, number | string>;
    columns:            string[];
    contributors:       TribeGroupShowcaseContributor[];
    highlights:         TribeShowcaseHighlights;
}

export interface TribeAboutPilot {
    character_id:       number | null;
    character_name:     string;
    value:              number;
}

/** One group's last 12 months; ``totals`` keys depend on the group's report. */
export interface TribeAboutGroup {
    id:                 number;
    code:               string;
    name:               string;
    member_count:       number;
    manual:             boolean;
    totals:             Record<string, number | string>;
    highlights:         TribeShowcaseHighlights;
    top_pilots:         TribeAboutPilot[];
}

export interface TribeAboutCorporation {
    corporation_id:     number;
    name:               string;
    ticker:             string;
    people:             number;
}

export interface TribeAboutHull {
    type_id:            number;
    name:               string;
    count:              number;
}

export interface TribeAboutHangarGroup {
    group_id:           number;
    code:               string;
    name:               string;
    total:              number;
    hulls:              TribeAboutHull[];
}

export interface TribeAboutCapitalKill {
    killmail_id:        number;
    ship_type_id:       number;
    ship_name:          string;
    ship_class:         string;
    system:             string;
    killed_at:          string;
}

export interface TribeAboutCapitals {
    hangar:                 TribeAboutHangarGroup[];
    kills_by_month:         { month: string, kills: number }[];
    year_kills:             number;
    all_time_kills:         number;
    first_kill:             string | null;
    victim_classes:         { name: string, kills: number }[];
    capital_kills_year:     number;
    recent_capital_kills:   TribeAboutCapitalKill[];
    systems:                { name: string, kills: number }[];
    fleets_year:            number;
    median_turnout:         number;
    hours:                  number[];
}

export interface TribeAboutSupply {
    mining_by_month:    { month: string, volume_m3: number }[];
    ores:               { name: string, volume_m3: number }[];
}

/** A year of the tribe; ``ready`` is false until the backend cache is built. */
export interface TribeAbout {
    tribe_id:           number;
    slug:               string;
    ready:              boolean;
    generated_at:       string | null;
    period_start:       string | null;
    period_end:         string | null;
    people:             number;
    multi_group_people: number;
    growth:             { months: { month: string, label: string }[], counts: number[] };
    corporations:       TribeAboutCorporation[];
    corporation_count:  number;
    character_count:    number;
    isk_destroyed:      number;
    groups:             TribeAboutGroup[];
    capitals:           TribeAboutCapitals | null;
    supply:             TribeAboutSupply | null;
}

/**
 * A year of one group, for its About tab; ``ready`` is false until the cache
 * is built. The blocks the schema leaves as dicts share the tribe's shapes.
 */
export type TribeGroupAbout = Omit<
    ApiResponse<'TribeGroupAboutSchema'>,
    'growth' | 'corporations' | 'year' | 'capitals' | 'supply'
> & {
    growth:             TribeAbout['growth'];
    corporations:       TribeAboutCorporation[];
    year:               TribeAboutGroup | null;
    /** The group's own slice of the capital line (capital groups only). */
    capitals:           TribeAboutCapitals | null;
    /** Ore by month and kind (Mining only). */
    supply:             TribeAboutSupply | null;
}

export type TribeMembershipStatus = 'pending' | 'active' | 'inactive'

export interface TribeMembershipCharacter {
    id:             number;
    character_id:   number;
    character_name: string;
    committed_at:   string | null;
    left_at:        string | null;
    /** Requirement qualification (present when viewer is chief). */
    qualifies?:     boolean | null;
    missing_skills?: boolean | null;
    missing_assets?: boolean | null;
    missing_token?: boolean | null;
}

export interface TribeMembership {
    id:                     number;
    user_id:                number;
    tribe_group_id:         number;
    tribe_group_name:       string;
    tribe_id:               number;
    status:                 TribeMembershipStatus;
    rank_id:                number | null;
    rank_code:              string | null;
    rank_name:              string | null;
    inactive_reason:        string | null;
    requirement_snapshot:   Record<string, unknown> | null;
    created_at:             string;
    approved_by_id:         number | null;
    approved_at:            string | null;
    left_at:                string | null;
    /** Always present when available; returned for all viewers. */
    primary_character_id:   number | null;
    primary_character_name: string;
    /** Committed characters (alts); only populated when viewer is a tribe chief/manager. */
    characters:             TribeMembershipCharacter[];
    /** A declined application: when the pilot may apply again (null when they may now). */
    reapply_after?:         string | null;
    decision_reason?:       string | null;
    decision_reason_label?: string | null;
    decision_message?:      string | null;
    decided_at?:            string | null;
    decided_by_name?:       string | null;
}

/** Per-requirement qualification result for one character (memberships/characters-available). */
export interface TribeRequirementQualification {
    requirement_id: string;
    display: string;
    met: boolean;
    detail: string;
}

/** User character with qualification status for a group's requirements (memberships/characters-available). */
export interface TribeAvailableCharacter {
    character_id: number;
    character_name: string;
    qualifies: boolean;
    requirements: TribeRequirementQualification[];
    /** When qualifies is false: missing skills, assets, or both (for simple UI). */
    missing_skills: boolean;
    missing_assets: boolean;
    /** True when the group requires an ESI token type the character lacks. */
    missing_token: boolean;
}

export type TribeExternalGuildJoin = ApiResponse<'ExternalGuildJoinSchema'>

export type TribeExternalGuildJoinError = ApiResponse<'ExternalGuildJoinErrorSchema'>

export type CorporationType = 'alliance' | 'associate' | 'militia' | 'public'

export type CorporationLeadershipRole = 'ceo' | 'director' | 'recruiter' | 'steward'

export type CorporationLeadershipMember = ApiResponse<'CorporationLeadershipResponse'>

export interface WeekdayCount {
    day:        number;
    members:    number;
    kills?:     number;
}

export type CorporationMediaKind = 'youtube' | 'image' | 'propaganda_post'

export interface CorporationMediaItem {
    id:             number;
    sort_order:     number;
    kind:           CorporationMediaKind | string;
    url?:           string | null;
    post_id?:       number | null;
    caption?:       string;
    youtube_id?:    string | null;
}

export interface CorporationCeo {
    character_id:   number;
    character_name: string;
}

export interface CorporationSummarySlice {
    key:    string;
    count:  number;
}

export interface CorporationApplicationProcess {
    outstanding: number;
    applications_per_month?: number | null;
    /** Mean days to acceptance over applications accepted in the last 30 days. */
    acceptance_days?: number | null;
    average_skill_points?: number | null;
}

export interface CorporationOpenApplication {
    application_id: number;
    character_id?: number | null;
    character_name: string;
    created_at: string;
}

/** An in-game corporation project's ESI state. */
export type CorporationProjectState = 'Unspecified' | 'Active' | 'Closed' | 'Completed' | 'Expired' | 'Deleted'

export interface CorporationProjectTarget {
    /** The configuration key: locations, ships, factions, identities, items, materials, corporations */
    kind:   string;
    names:  string[];
}

export interface CorporationProjectContributor {
    character_id:   number;
    character_name: string;
    contributed:    number;
}

export interface CorporationProjectCampaign {
    slug:   string;
    name:   string;
    status: string;
}

export interface CorporationProject {
    project_id:                 string;
    corporation_id:             number;
    corporation_name:           string;
    name:                       string;
    description:                string;
    state:                      CorporationProjectState | string;
    /** ESI configuration key, e.g. capture_fw_complex, destroy_ship, manual */
    kind:                       string;
    targets:                    CorporationProjectTarget[];
    creator_id:                 number | null;
    creator_name:               string;
    progress_current:           number;
    progress_desired:           number;
    reward_initial:             number | null;
    reward_remaining:           number | null;
    reward_per_contribution:    number | null;
    participation_limit:        number | null;
    created:                    string | null;
    expires:                    string | null;
    finished:                   string | null;
    last_modified:              string;
    contributors:               CorporationProjectContributor[];
    campaigns:                  CorporationProjectCampaign[];
}

export interface CorporationProjects {
    corporation_id: number;
    /** CEO or director: may put a project toward a campaign */
    can_manage:     boolean;
    /** A CEO or director token holds esi-corporations.read_projects.v1 */
    has_token:      boolean;
    synced_at:      string | null;
    refreshing:     boolean;
    projects:       CorporationProject[];
    /** Scheduled and active campaigns a project can be put toward */
    campaigns:      CorporationProjectCampaign[];
}

/** alliance: posted as u/MinmatarFleet; automatic: posted from the CEO's linked account */
export type RedditDeliveryMethod = 'alliance' | 'automatic' | 'discord_reminder'

export type RedditPriority = 'high' | 'normal'

export type RedditRotationStatus = 'active' | 'paused' | 'admin_paused' | 'not_set_up'

export interface RedditUpcomingSlot {
    scheduled_for:  string;
    /** false: an estimate from next month's draft, which can still move */
    confirmed:      boolean;
}

export interface RedditScheduleChange {
    created_at:     string;
    slot_date:      string;
    scheduled_for:  string;
    /** true: the post gained this slot; false: it lost it */
    gained:         boolean;
    reason:         'rotation' | 'paused' | 'admin';
}

export type RedditAutomaticStatus = 'ready' | 'not_approved' | 'no_account' | 'account_invalid' | 'unscheduled'

export interface LinkedRedditAccount {
    username:       string;
    token_invalid:  boolean;
}

export type RedditMarkdownProblemCode = 'html' | 'image' | 'footnote' | 'task_list' | 'soft_line_break' | 'fenced_code' | 'heading_space'

export interface RedditMarkdownProblem {
    code:       RedditMarkdownProblemCode;
    line:       number;
    excerpt:    string;
    blocking:   boolean;
}

export interface CorporationRedditPost {
    corporation_id:         number;
    exists:                 boolean;
    title:                  string;
    content:                string;
    delivery_method:        RedditDeliveryMethod;
    subreddit:              string;
    paused:                 boolean;
    priority:               RedditPriority;
    rotation_status:        RedditRotationStatus;
    interval_days:          number | null;
    upcoming:               RedditUpcomingSlot[];
    recent_changes:         RedditScheduleChange[];
    approved:               boolean;
    approved_at:            string | null;
    /** The CEO's edits to an approved post, waiting for a superuser; the approved words keep posting meanwhile. */
    change_pending:         boolean;
    change_submitted_at:    string | null;
    /** Set when their last change was rejected; empty when no note was left. */
    change_rejected_note:   string | null;
    automatic_status:       RedditAutomaticStatus;
    last_post_at:           string | null;
    last_reddit_post_url:   string | null;
    last_reminder_at:       string | null;
    reddit_account:         LinkedRedditAccount | null;
    discord_linked:         boolean;
    /** Only the CEO: linking acts on the viewer's own Reddit account. */
    can_link_account:       boolean;
    markdown_problems:      RedditMarkdownProblem[];
}

export interface CorporationRedditPostUpdate {
    title:              string;
    content:            string;
    delivery_method:    RedditDeliveryMethod;
    /** Take the post out of the rotation, or put it back. Omit to leave it. */
    paused?:            boolean;
}

export interface CorporationForumPost {
    corporation_id:     number;
    exists:             boolean;
    url:                string | null;
    topic_id:           number | null;
    title:              string;
    updated_at:         string | null;
    last_bumped_at:     string | null;
}

export interface CorporationForumPostUpdate {
    url:                string;
}

export type CorporationDiscordSettings = ApiResponse<'CorporationDiscordSettings'>
export type CorporationRefresh = ApiResponse<'CorporationRefreshResponse'>
export type CorporationRefreshStatus = ApiResponse<'CorporationRefreshStatusResponse'>
export type DiscordRoleMappingUpdate = ApiRequest<'DiscordRoleMappingUpdate'>
export type DiscordMemberAccess = ApiResponse<'DiscordMemberAccess'>
export type DiscordMemberAccessUpdate = ApiRequest<'DiscordMemberAccessUpdate'>
export type TribeDiscordSettings = ApiResponse<'TribeDiscordSettings'>
export type TribeDiscordMappingUpdate = ApiRequest<'TribeDiscordMappingUpdate'>
export type CorporationDiscordInvitePreview = ApiResponse<'CorporationDiscordInvitePreview'>
export type QuizMatch = ApiResponse<'QuizMatch'>
export type QuizOther = ApiResponse<'QuizOther'>
export type QuizNeed = ApiResponse<'QuizNeed'>
export type QuizResultRequest = ApiRequest<'QuizResultRequest'>
export type CorporationPageText = ApiResponse<'CorporationPageText'>
export type CorporationPageTextUpdate = ApiRequest<'CorporationPageTextUpdate'>
export type AcademyGraduationPipeline = ApiResponse<'AcademyGraduationPipeline'>
export type AcademyGraduationPilot = ApiResponse<'AcademyGraduationPilot'>
export type AcademyGraduate = ApiResponse<'AcademyGraduate'>
export type AcademyGraduationCorporation = ApiResponse<'AcademyGraduationCorporation'>
export type AcademyGraduationReview = ApiResponse<'AcademyGraduationReviewOut'>
export type AcademyGraduationReviewRequest = ApiRequest<'AcademyGraduationReviewRequest'>
export type CorporationDiscordInviteRequest = ApiRequest<'CorporationDiscordInviteRequest'>

export interface CorporationPublicSummary {
    window_days:            number;
    community: {
        humans: number;
        slices: CorporationSummarySlice[];
    };
    fleet_participation: {
        fleet_instances:    number;
        humans:             number;
        slices:             CorporationSummarySlice[];
    };
    fleet_ships: {
        /** Pilots who flew any role; each role counts every pilot who flew it. */
        pilots:         number;
        slices:         CorporationSummarySlice[];
    };
    kills: {
        killmails:  number;
        slices:     CorporationSummarySlice[];
    };
}

export type CorporationPrimeWindow = ApiResponse<'CorporationPrimeWindow'>

export interface CorporationTenureBand {
    key:    'two_years' | 'one_year' | 'three_months' | 'new';
    count:  number;
}

export interface CorporationLeaderRow {
    character_id:   number;
    character_name: string;
    value:          number;
}

/** What a typical pilot does in a month: the average over the last three full months. */
export type CorporationTypicalMonth = ApiResponse<'CorporationTypicalMonth'>

export interface CorporationAbout {
    founded?:       string | null;
    home_system?:   { name: string; share: number } | null;
    /** 7 rows (Monday first) x 24 EVE-time hours of kills. */
    heatmap?:       number[][];
    prime_windows?: CorporationPrimeWindow[];
    tenure?: {
        mains:          number;
        average_days:   number | null;
        bands:          CorporationTenureBand[];
    } | null;
    hulls?:         { type_id: number; name: string; pilots: number }[];
    leaderboards?: {
        fleets:     CorporationLeaderRow[];
        kills:      CorporationLeaderRow[];
        fleets_led: CorporationLeaderRow[];
    } | null;
    typical_month?: CorporationTypicalMonth | null;
}

export type Corporation = ApiResponse<'CorporationResponse'>

export type CorporationInfo = ApiResponse<'CorporationInfoResponse'>

export type CorporationMemberDetails = ApiResponse<'CorporationMemberDetails'>

export type CharacterCorp = ApiResponse<'CorporationMemberResponse'>

export interface CorporationApplication {
    status:         string;
    application_id: number;
    user_id:        number;
    corporation_id: number;
}

// One row of a corporation's applications, with when it was made and last changed.
export type CorporationApplicationListItem = ApiResponse<'CorporationApplicationListResponse'>

export interface OpenCorporationApplication {
    application_id:     number;
    corporation_id:     number;
    corporation_name:   string;
    status:             string;
}

/** The viewer's own application, as a corporation's page shows it. */
export type MyCorporationApplication = ApiResponse<'MyCorporationApplicationResponse'>

export interface CorporationApplicationDetails {
    status:         string;
    application_id: number;
    user_id:        number;
    corporation_id: number;
    description:    string;
    created_at:     Date;
    updated_at:     Date;
    characters:     Character[];
    /** Reviewers only; null for the applicant and for undecided applications (#3539). */
    rejection_reason?: string | null;
    rejection_note?:   string | null;
}

export interface Character {
    character_id:   number;
    character_name: string;
}

export interface UserProfile {
    user_id:               number;
    username:              string;
    permissions:           string[];
    is_superuser:          boolean;
    community_status?:     string | null;
    eve_character_profile: EveCharacterProfile | null;
    discord_user_profile:  DiscordUserProfile | null;
}

export type GateSource = 'legacy' | 'shadow' | 'features'

export type UserGates = ApiResponse<'UserGatesSchema'>
export type LedCorporation = ApiResponse<'LedCorporationSchema'>
export type LedTribeGroup = ApiResponse<'LedTribeGroupSchema'>

export interface DiscordUserProfile {
    id:          number;
    discord_tag: string;
    avatar:      string | null;
}

export interface EveCharacterProfile {
    user_id:            number;
    character_id:       number;
    character_name:     string;
    corporation_id:     number;
    corporation_name:   string;
    scopes:             string[];
}

export interface CharacterSkillset {
    name:           string;
    progress:       number;
    missing_skills: string[];
}

export interface CharacterAsset {
    type_id:        number;
    type_name:      string;
    location_id:    number;
    location_name:  string;
}

export type FittingTagSlug = Schemas['FittingTag']

export type KnownFittingKey =
    | 'guide.navy-destroyer.cat-blaster'
    | 'guide.navy-destroyer.cat-10mn'
    | 'guide.navy-destroyer.coercer-dual-neuts-mwd'
    | 'guide.navy-destroyer.coercer-mwd-scram-brawl'
    | 'guide.navy-destroyer.coercer-kite-beams'
    | 'guide.navy-destroyer.tfi-ac'
    | 'guide.navy-destroyer.tfi-arty'
    | 'guide.navy-destroyer.corm-dual-masb-neutrons'
    | 'guide.navy-destroyer.corm-buffer'
    | 'guide.navy-destroyer.corm-10mn'
    | 'guide.navy-destroyer.talfi-10mn-rocket'
    | 'guide.navy-destroyer.algos-10mn'
    | 'guide.navy-destroyer.algos-brawl'
    | 'guide.navy-destroyer.algos-farm'
    | 'guide.navy-destroyer.thrasher-arty'
    | 'guide.navy-destroyer.thrasher-ac'
    | 'guide.navy-destroyer.coercer-brawl'
    | 'guide.navy-destroyer.dragoon-neut'
    | 'guide.navy-frigate.hookbill-shield'
    | 'guide.navy-frigate.hookbill-control'
    | 'guide.navy-frigate.comet-blaster'
    | 'guide.navy-frigate.comet-rail'
    | 'guide.navy-frigate.slicer-beam'
    | 'guide.navy-frigate.firetail-arty'
    | 'guide.navy-frigate.vigil-web-kite'
    | 'guide.navy-frigate.tristan-brawl'
    | 'guide.navy-frigate.breacher-masb'
    | 'guide.fw-cruiser.arby-long-kite'
    | 'guide.fw-cruiser.arby-brawl'
    | 'guide.fw-cruiser.arby-td-support'
    | 'guide.fw-cruiser.augni-polarized'
    | 'guide.fw-cruiser.augni-kite-pulse'
    | 'guide.fw-cruiser.maller-pulse'
    | 'guide.fw-cruiser.omen-quad-light'
    | 'guide.fw-cruiser.omen-kite-pulse'
    | 'guide.fw-cruiser.omen-sniper'
    | 'guide.fw-cruiser.omenni-mid-kite'
    | 'guide.fw-cruiser.omenni-mid-sniper'
    | 'guide.fw-cruiser.caracalni-ham'
    | 'guide.fw-cruiser.ospreyni-ham-neut'
    | 'guide.fw-cruiser.ospreyni-rhml-kite'
    | 'guide.fw-cruiser.eni-blaster'
    | 'guide.fw-cruiser.eni-250rail'
    | 'guide.fw-cruiser.eni-dual-plate-electron'
    | 'guide.fw-cruiser.vexor-neut-plate'
    | 'guide.fw-cruiser.vexor-blaster-neut'
    | 'guide.fw-cruiser.vni-dual-rep'
    | 'guide.fw-cruiser.bellicose-ham'
    | 'guide.fw-cruiser.bellicose-xlsb'
    | 'guide.fw-cruiser.scythefi-dual-prop-ac'
    | 'guide.fw-cruiser.scythefi-rlml-armor'
    | 'guide.fw-cruiser.scythefi-rlml-xlsb'
    | 'guide.fw-cruiser.stabber-xlsb'
    | 'guide.fw-cruiser.stabber-vulcan-kite'
    | 'guide.fw-cruiser.stabberfi-dual-prop'

export interface Refit {
    id:             number;
    name:           string;
    eft_format:     string;
    description:    string;
    created_at:     Date;
    updated_at:     Date;
}

export interface Fitting {
    id:                 number;
    name:               string;
    ship_id:            number;
    description:        string;
    created_at:         Date;
    updated_at:         Date;
    eft_format:         string;
    minimum_pod:        string;
    recommended_pod:    string;
    latest_version:     string;
    known_key:          KnownFittingKey | null;
    /** The Fleet Roles guide whose ship card for this hull opens this fit. */
    fleet_role:         ApiResponse<'FittingResponse'>['fleet_role'];
    refits:             Refit[];
    tags:               FittingTagSlug[];
    /** Where the fit is listed, and how it is flown: both from its tags. */
    areas:              ApiResponse<'FittingResponse'>['areas'];
    style:              ApiResponse<'FittingResponse'>['style'];
}

/** A fit's Minimum and Optimal skill plans from no skills, and what is left of them for the viewer's character (`pilot`). */
export type FittingSkillPlan = ApiResponse<'FittingSkillPlanResponse'>
export type SkillPlanTier = ApiResponse<'SkillPlanTier'>
export type SkillPlanSkill = ApiResponse<'SkillPlanSkill'>

export type DoctrineTypes = 'shield' | 'armor' | 'armorshield'

/** A fitting in a doctrine, with what it does there. */
export type PlacedFitting = Fitting & Pick<ApiResponse<'PlacedFittingResponse'>, 'doctrine_role' | 'doctrine_role_set' | 'capital_class' | 'capital_order'>

export interface Doctrine {
    id:                 number;
    name:               string;
    type:               DoctrineTypes;
    created_at:         Date;
    updated_at:         Date;
    description:        string;
    primary_fittings:   PlacedFitting[];
    secondary_fittings: PlacedFitting[];
    support_fittings:   PlacedFitting[];
    utility_fittings?:  PlacedFitting[];
    alts_fittings?:     PlacedFitting[];
    capitals_fittings?: PlacedFitting[];
    sig_ids:            number[];
    location_ids:       number[];
    retired?:           boolean;
}

export const fleet_status = ['active', 'upcoming', 'recent'] as const
export type FleetStatus = typeof fleet_status[number]

export const fleet_types = ['strategic', 'non_strategic', 'training', 'npsi'] as const
export type FleetTypes = typeof fleet_types[number]

export type Fleet = ApiResponse<'EveFleetResponse'>
/** One fleet from GET /fleets/{id}, with what the viewer may do with it. */
export type FleetDetail = ApiResponse<'EveFleetDetailResponse'>

/** One of the viewer's characters in an in-game fleet (GET /fleets/current). */
export type UserActiveFleet = ApiResponse<'UserActiveFleetResponse'>

export interface Tracking {
    id:             number;
    start_time:     Date;
    end_time:       Date | null;
    is_registered:  boolean;
    is_free_move?:  boolean;
    has_motd?:      boolean;
}

export interface FleetRequest {
    type:               FleetTypes;
    description:        string;
    start_time:         Date;
    doctrine_id:        number | null;
    location_id?:       number | null;
    audience_id:        number;
    disable_motd:       boolean;
    hide_volunteers?:   boolean;
    track_mining?:      boolean;
    immediate_ping?:    boolean;
    status?:            TrackingStatus;
    campaign_id?:       number | null;
    host_group_id?:     number | null;
    open_to_alliance?:  boolean;
    on_schedule?:       boolean;
    voice_option_id?:   number | null;
    voice_channel_id?:  string | null;
    mumble_open?:       boolean;
}

export type FleetPatchRequest = ApiRequest<'UpdateEveFleetRequest'>
export type FleetPingPreviewRequest = ApiRequest<'FleetPingPreviewRequest'>
export type FleetPingPreview = ApiResponse<'FleetPingPreviewResponse'>

export const tracking_status = ['pending', 'active', 'complete', 'cancelled', 'unknown'] as const
export type TrackingStatus = typeof tracking_status[number]

export type Audience = ApiResponse<'EveFleetChannelResponse'>
/** A fleet form-up location (home staging, a deployment or another). */
export type FleetLocation = ApiResponse<'EveFleetLocationResponse'>

export interface FleetMember {
    character_id:       number;
    character_name:     string;
    ship_type_id:       number;
    ship_type_name:     string;
    solar_system_id:    number;
    solar_system_name:  string;
}

export interface BaseLocation {
    location_id:    number;
    location_name:  string;
}

export interface Location extends BaseLocation {
    solar_system_id:    number;
    solar_system_name:  string;
    short_name:         string;
    region_id:          number | null;
    market_active:      boolean;
    prices_active:      boolean;
    freight_active:     boolean;
    fleets_active:      boolean;
    staging_active:     boolean;
}

export interface FleetUsers {
    fleet_id:   number;
    user_ids: number[];
}

export type StructureTimer = ApiResponse<'EveStructureTimerResponse'>
// A new timer or a delivered structure also says whether its intel task took it.
export type UniverseStructureReported = ApiResponse<'StructureReportResponse'>
export type StructureTimerAlreadyReported = ApiResponse<'EveStructureTimerAlreadyReportedResponse'>
export type StructureTimerPatch = ApiRequest<'EveStructureTimerPatch'>
export type StructurePing = ApiResponse<'EveStructurePingResponse'>

export const structure_states = [ 'anchoring', 'armor', 'hull', 'unanchoring' ] as const
export type StructureState = typeof structure_states[number]

export const structure_types = [
    'astrahus',
    'fortizar',
    'keepstar',
    'raitaru',
    'azbel',
    'sotiyo',
    'athanor',
    'tatara',
    'tenebrex_cyno_jammer',
    'pharolux_cyno_beacon',
    'ansiblex_jump_gate',
    'orbital_skyhook',
    'metenox_moon_drill',
    'mercenary_den',
    'player_owned_customs_office',
    'player_owned_starbase',
] as const
export type StructureType = typeof structure_types[number]

export type StructureTimerRequest = ApiRequest<'EveStructureTimerRequest'>

export interface UniverseEntityMatch {
    id:     number;
    name:   string;
    ticker: string;
    kind:   'corporation' | 'alliance';
}

export interface CampaignStructureAttachRequest {
    name:                   string;
    structure_type:         StructureType | string;
    system_name:            string;
    corporation_name?:      string;
    corporation_id?:        number | null;
    alliance_name?:         string;
    alliance_id?:           number | null;
    related_alliance_name?: string;
    related_alliance_id?:   number | null;
    fitting?:               string;
    reinforce_hour?:        number | null;
    timer_at?:              string | null;
    timer_state?:           StructureState | null;
    selected_item_window?:  string;
    /** The reporter saw the owner is not an enemy and still wants it on the campaign. */
    confirm_not_enemy?:     boolean;
}

export type VerifyStructureTimerRequest = ApiRequest<'EveStructureTimerVerificationRequest'>

export type Post = ApiResponse<'EvePostResponse'>
/** A post in GET /blog/posts: no content, but its first image as `image`. */
export type PostListItem = ApiResponse<'EvePostListResponse'>

export interface PostParams {
    title?:             string;
    seo_description?:   string;
    state?:             PostStates;
    content?:           string;
    tag_ids?:           number[];
    tribe_group_ids?:   number[];
    campaign_id?:       number | null;
    host_group_id?:     number | null;
    members_only?:      boolean;
    announce?:          boolean;
}

export interface PostTag {
    tag_id:     number;
    tag:        string;
}

export const post_states = [ 'draft', 'published', 'trash' ] as const
export type PostStates = typeof post_states[number]

export type SystemMoon = ApiResponse<'MoonViewResponse'>

export interface SystemMoonDetails {
    monthly_revenue?:   number;
    reported_by:        string;
}

export interface MoonSummarySystem {
    system:         string;
    scanned_moons:  number;
}

export interface CombatLog {
    logged_events:      number;
    damage_done:        number;
    damage_taken:       number;
    weapons:            CombatLogItem[];
    enemies:            CombatLogItem[];
    times:              CombatLogItem[];
    start:              Date;
    end:                Date;
    db_id:              number;
    user_id:            number;
    fitting_id:         number;
    fleet_id:           number;
    character_name:     string;
    armor_repaired:     number;
    shield_repaired:    number;
    max_from:           CombatLogMax;
    max_to:             CombatLogMax;
    repairs:            Repairs[];
    rep_modules:        Repairs[];
}

export type RepairTypes = 'shield' | 'armor' | 'hull'

export interface Repairs {
    name:       string;
    category:   string;
    rep_type:   RepairTypes;
    cycles_to:  number;
    repairs_to: number;
    max_to:     number;
    avg_to:     number
    first:      Date;
    last:       Date;
}

export interface SavedCombatLog {
    id:             number;
    uploaded_at:    Date;
    user_id:        number;
    fleet_id:       number;
    fitting_id:     number;
    character_name: string;
    system_name:    string;
}

export interface CombatLogMax {
    event_time:     string;
    damage:         number;
    direction:      DamageDirection;
    entity:         string;
    weapon:         string;
    outcome:        string;
    location:       string;
    text:           string;
}

export interface CombatLogStoreOptions {
    access_token:   string;
    fitting_id?:    number;
    fleet_id?:      number;
}

export const damage_direction = [ 'from', 'to' ] as const
export type DamageDirection = typeof damage_direction[number]

export const combatlog_item_category = [ 'Weapon', 'Enemy', 'TimeBucket' ] as const
export type CombatlogItemCategory = typeof combatlog_item_category[number]

export interface CombatLogItem {
    name:           string;
    category:       CombatlogItemCategory;
    volleys_from:   number;
    damage_from:    number;
    max_from:       number;
    avg_from:       number;
    volleys_to:     number;
    damage_to:      number;
    reps_to:        number;
    max_to:         number;
    avg_to:         number;
    first:          Date;
    last:           Date;
}

export interface SavedLogsRequest {
    user_id?:   number;
    fleet_id?:  number;
    fitting_id?:  number;
}

export interface ContractDoctrine {
    id:     number;
    name:   string;
    type:   string;
    role:   string;
}

export interface ContractSeller {
    character_id:       number | null;
    character_name:     string | null;
    corporation_id:     number | null;
    corporation_name:   string | null;
    quantity:           number;
}

export interface Contract {
    expectation_id:             number | null;
    title:                      string;
    fitting_id:                 number;
    ship_id:                    number;
    structure_id:               number | null;
    location_id:                number;
    location_name:              string;
    desired_quantity:           number;
    current_quantity:           number;
    readiness:                  string;
    sellers:                    ContractSeller[];
    latest_contract_timestamp:  string | null;
    doctrines:                  ContractDoctrine[];
}

export interface History {
    date:       string;
    quantity:   number;
}

export interface DoctrineFitting {
    fitting_id:         number;
    fitting_name:       string;
    role:               string;
}

export const srp_status = [ 'pending', 'approved', 'rejected', 'withdrawn' ] as const
export type SRPStatus = typeof srp_status[number]

export type SRP = ApiResponse<'SrpRequestResponse'>
export type SRPList = ApiResponse<'SrpRequestListSchema'>
/** PATCH /api/srp/{id}: the decision saved; `evemail_status` is "Success", "Queued" (EVE's spam limit blocked it, sent later), "N/A" or why the pilot's mail failed. */
export type SRPPatchResult = ApiResponse<'SrpPatchResult'>

/** One of the pilot's ships lost in a fleet, and where its SRP claim stands. */
export type FleetSrpLoss = ApiResponse<'EveFleetSrpLossResponse'>
/** A loss that can still be claimed, with the fleet it died in. */
export type SrpClaimableLoss = ApiResponse<'SrpClaimableLossResponse'>
export type SrpFitCheck = ApiResponse<'SrpFitCheck'>

export interface SRPFilter {
    fleet_id?:  number;
    status?:    SRPStatus;
    user_id?:   number;
}

export interface PostRequest {
    user_id?:           number;
    tag_id?:            number;
    tribe_group_id?:    number;
    campaign_id?:       number;
    page_size?:         number;
    page_num?:          number;
    status?:            PostStates;
}

export interface ReferralLinkStats {
    name:       string;
    user_id:    number;
    referrals:  number;
}

export interface ReferralLink {
    name:       string;
    link:       string;
}

export interface ExternalReferralLink {
    name:       string;
    slug:       string;
    link:       string;
    target:     string;
    decription: string;
}

export interface NotificationSubscription {
    id:             number;
    subscription:   string;
}

export interface NotificationSubscriptionsFull {
    id:             number;
    user_id:        number | null;
    subscription:   string;
}

export interface CharacterSummary {
    user_id:        number;
    user_name:      string;
    discord_id:     string;
    characters:     SummaryCharacter[];
}

export const esi_token_status = [ 'ACTIVE', 'SUSPENDED' ] as const
export type ESITokenStatus = typeof esi_token_status[number]

export const character_errors = [ 'MAIN_NOT_IN_FL33T', 'NO_TOKEN_LEVEL', 'ESI_SUSPENDED', 'NO_MAIN_SET', 'NO_TAGS' ] as const
export type CharacterErrors = typeof character_errors[number]
/** UserCharacter, plus the ESI scope groups get_characters_summary_sorted (fetching/characters.ts) adds from the token info, and the role titles get_account_characters adds. */
export type SummaryCharacter = ApiResponse<'UserCharacter'> & {
    requested_groups?:  string[];
    actual_groups?:     string[];
    /** Character role titles, added by get_account_characters for the account page. */
    role_titles?:       string[];
}

export type CharacterESITokens = ApiResponse<'CharacterTokenInfo'>

export type CharacterTag = ApiResponse<'CharacterTagResponse'>
export type CharacterRoles = ApiResponse<'CharacterRolesResponse'>

export const esi_token_roles = [ 'Director', 'Public', 'Basic', 'Industry', 'Market', 'Executor', 'FleetCommander' ] as const
export type ESITokenRoles = typeof esi_token_roles[number]

export const prime_times = [ 'US', 'AP', 'EU' ] as const
export type PrimeTime = typeof prime_times[number]

export type Player = ApiResponse<'EvePlayerResponse'>

export type SRPCategory = 'logistics' | 'support' | 'dps' | 'capital'

export interface SRPRequest {
    external_killmail_link:     string;
    fleet_id:                   number;
    combat_log_id?:             number;
    /** What happened, in the pilot's words. */
    comments:                   string;
}

export interface BaseIndustryOrder {
    name:       string;
    type_id:    number;
    quantity:   number;
}

export interface NestedIndustryOrder extends BaseIndustryOrder {
    source:     string;
    depth:      number;
    children:   NestedIndustryOrder[];
}

export interface Producer {
    id:                 number;
    name:               string;
    total_value_isk?:   number;
}

export interface ProductBase {
    id:         number;
    type_id:    number;
    name:       string;
}

export type Product = ApiResponse<'IndustryProductDetail'>

export interface ProductBuilder {
    character_id:       number;
    character_name:     string;
    units:              number;
    jobs:               number;
    last_built_at:      string | null;
}

export interface ProductBuilderCorporation {
    corporation_id:     number;
    corporation_name:   string;
    units:              number;
}

export interface ProductOrderLine {
    order_id:           number;
    public_short_code:  string | null;
    character_id:       number | null;
    character_name:     string;
    created_at:         string;
    needed_by:          string | null;
    fulfilled_at:       string | null;
    quantity:           number;
    assigned:           number;
    delivered:          number;
}

export interface ProductLocationCount {
    location_name:      string;
    units:              number;
}

export interface ProductLoss {
    killmail_id:        number;
    killmail_time:      string;
    character_id:       number | null;
    character_name:     string;
    solar_system_id:    number | null;
}

export interface ProductFight {
    solar_system_id:    number;
    solar_system_name:  string;
    started_at:         string;
    ended_at:           string;
    units:              number;
    killmail_id:        number;
}

export interface ProductRunningJob {
    character_id:       number;
    character_name:     string;
    corporation_name:   string;
    units:              number;
    ends_at:            string;
}

export type ProductBuildMaterial = ApiResponse<'ProductBuildMaterial'>
export type ProductBuildInventionSource = ApiResponse<'ProductBuildInventionSource'>
/** How a T2/T3 product's blueprint copy is invented (Build tab). */
export type ProductBuildInvention = ApiResponse<'ProductBuildInvention'>
/** One run at average prices: base SDE quantities and time, no ME/TE. */
export type ProductBuild = ApiResponse<'ProductBuild'>

/** Invention sources and decryptors for a T2/T3 product (planner). */
export type PlannerInventionInfo = ApiResponse<'PlannerInventionInfoSchema'>
/** The chosen way to invent a lot's copies, its buy list and runners-up. */
export type PlannerInvention = ApiResponse<'PlanInventionSchema'>
export type PlannerInventionOption = ApiResponse<'PlanInventionOptionSchema'>

/** What building one or several items earns at each location, best first (build planner). */
export type BuildProfit = ApiResponse<'BuildProfitSchema'>
export type BuildRefiners = ApiResponse<'BuildRefinersSchema'>
export type BuildPickedRefiner = ApiResponse<'BuildPickedRefinerSchema'>
export type BuildImprovements = ApiResponse<'BuildImprovementsSchema'>
export type BuildProfitRequest = ApiRequest<'BuildProfitRequestSchema'>
export type BuildSettingsBody = ApiRequest<'BuildSettingsSchema'>
export type BuildLocation = ApiResponse<'BuildLocationSchema'>
/** What everything earns at one market, at the picked location. */
export type BuildMarketChoice = ApiResponse<'BuildMarketChoiceSchema'>
export type BuildItem = ApiResponse<'BuildItemSchema'>
export type BuildPart = ApiResponse<'BuildPartSchema'>
/** The items of a pasted list that can be built, and the names left out. */
export type BuildList = ApiResponse<'BuildListSchema'>
/** The stock a pilot pasted, and the names left out. */
export type PastedStock = ApiResponse<'PastedStockSchema'>
/** A ship selling at our staging market that is worth building. */
export type BuildIdea = ApiResponse<'BuildIdeaSchema'>

/** A plan a pilot is working through, as its card shows it, and in full with one of its stages. */
export type SavedPlanSummary = ApiResponse<'SavedPlanSummarySchema'>
export type SavedPlan = ApiResponse<'SavedPlanSchema'>
export type PlanStage = ApiResponse<'PlanStageSchema'>
export type SavedPlanPatch = ApiRequest<'PatchSavedPlanSchema'>

// Reactions tracker (GET /api/industry/reactions)
export type Reactions = ApiResponse<'ReactionsResponse'>
export type ReactionRow = ApiResponse<'ReactionRowResponse'>
export type ReactionRefinery = ApiResponse<'ReactionRefineryResponse'>
export type ReactionPlan = ApiResponse<'ReactionPlanResponse'>
export type ReactionPlanSlot = ApiResponse<'ReactionPlanSlotResponse'>
export type ReactionMode = Reactions['mode']

export interface ProductWeek {
    week_start:         string;
    built:              number;
    sold:               number;
    lost:               number;
}

/** GET /products/{id}/insights; cached, ready=false while the rollup runs. */
export interface ProductInsights {
    ready:              boolean;
    generated_at:       string | null;
    is_ship:            boolean;
    window_days:        number;
    recent_days:        number;
    unit_price:         number | null;
    built: {
        units_30d:          number;
        units_90d:          number;
        jobs_90d:           number;
        builders_90d:       number;
        running_units:      number;
        running_jobs:       number;
        last_built_at:      string | null;
    };
    builders:           ProductBuilder[];
    corporations:       ProductBuilderCorporation[];
    running:            ProductRunningJob[];
    orders: {
        open_orders:            number;
        open_units:             number;
        open_assigned_units:    number;
        open_delivered_units:   number;
        ordered_units_90d:      number;
        recent:                 ProductOrderLine[];
    };
    sales: {
        market_units_30d:       number;
        market_units_90d:       number;
        contract_units_30d:     number;
        contract_units_90d:     number;
        listed_units:           number;
        lowest_listed_price:    number | null;
        outstanding_contracts:  number;
        locations:              ProductLocationCount[];
    };
    /** Only ships are tracked in hangars and losses; null otherwise. */
    hangars: {
        units:          number;
        pilots:         number;
        locations:      ProductLocationCount[];
    } | null;
    losses: {
        units_30d:              number;
        units_90d:              number;
        recent:                 ProductLoss[];
        fights:                 ProductFight[];
        small_fight_units:      number;
        small_fight_systems:    number;
    } | null;
    weekly:             ProductWeek[];
}

/** Planetary (PI) API types */
export interface PlanetaryCharacterRef {
    character_id:   number;
    character_name: string;
}

/** One colony on a planet (primary + actual character). */
export interface ColonyEntry {
    primary_character:  PlanetaryCharacterRef;
    actual_character:   PlanetaryCharacterRef;
}

export type RootItem = ApiResponse<'OrderItemQuantityResponse'>

export type IndustryOrder = ApiResponse<'OrderListItemResponse'>

export interface OrderCapabilities {
    can_submit:     boolean;
    produced_only:  boolean;
}

export type CreateOrderItemInput = ApiRequest<'OrderItemInput'>
export type CreateOrderRequest = ApiRequest<'CreateOrderRequest'>
export type OrderPriceBasis = NonNullable<CreateOrderItemInput['price_basis']>
export type OrderLinePricing = ApiResponse<'OrderLinePricingResponse'>

export interface CreateOrderResponse {
    order_id:           number;
    public_short_code:  string;
}

export type OrdersProfitSummaryOrder = ApiResponse<'ProfitSummaryOrderResponse'>
export type OrdersProfitSummaryRow = ApiResponse<'ProfitSummaryRowResponse'>
export type OrdersProfitSummaryTotals = ApiResponse<'ProfitSummaryTotalsResponse'>
export type OrdersProfitSummary = ApiResponse<'OrdersProfitSummaryResponse'>

export const freight_contract_statuses = [ 'outstanding', 'in_progress', 'finished'  ] as const
export type FreightContractStatus = typeof freight_contract_statuses[number]

export type FreightContract = ApiResponse<'FreightContractResponse'>
export type FreightContractHistory = ApiResponse<'FreightContractHistoryResponse'>

export type SpaceTruckerStatistics = ApiResponse<'FreightCharacterStatResponse'>

export interface MarketOperatorStatistics {
    primary_character_id:       number | null;
    primary_character_name:     string | null;
    total_isk_on_market:        number;
}

export interface IndustryOrderCharacterStatistics {
    primary_character_id:       number | null;
    primary_character_name:     string | null;
    delivered_isk_estimate:     number;
}

export interface FreightContractsStats {
    active_count:               number;
    average_delivery_seconds:   number | null;
    active_haulers_count:       number;
    window_days:                number;
}

export interface BuybackLocation {
    location_id:    number;
    name:           string;
    short_name:     string;
}

export interface BuybackRateRules {
    ore_refine:         number;
    demand_jita_buy:    number;
    surplus_jita_buy:   number;
}

export interface BuybackUsedInProduct {
    type_id:    number;
    name:       string;
}

export interface BuybackAcceptedItem {
    type_id:    number;
    name:       string;
    category:   string;
    used_in?:   BuybackUsedInProduct[];
    in_demand?: boolean;
    demand_status?: string;
    demand_quantity?: number;
    stockpile_quantity?: number;
}

export interface BuybackSettings {
    active:                 boolean;
    assignee_name:          string;
    corporation_id:         number;
    location:               BuybackLocation | null;
    locations?:             BuybackLocation[];
    accepted_categories:    string[];
    accepted_items:         BuybackAcceptedItem[];
    rate_rules:             BuybackRateRules;
    exclusions:             string[];
    discord_thread_url:     string;
    leading_text:           string;
}

export interface BuybackOnHandItem {
    type_id: number;
    name: string;
    category: string | null;
    quantity: number;
    demand_status: string | null;
    isk_value?: number | null;
}

export interface BuybackOnHand {
    items: BuybackOnHandItem[];
    updated_at: string | null;
}

export type BuybackStockStats = ApiResponse<'BuybackStockStatsResponse'>

/** One row of buyback History: a sale to buyback or a purchase from it. */
export type BuybackHistoryRow = ApiResponse<'BuybackHistoryRowResponse'>
export type BuybackHistory = ApiResponse<'BuybackHistoryResponse'>

export interface BuybackAppraisalLine {
    type_id:            number | null;
    name:               string;
    quantity:           number;
    category:           string;
    rate:               number | null;
    jita_buy:           number | null;
    unit_price:         number | null;
    line_total:         number | null;
    accepted:           boolean;
    reject_reason:      string | null;
    rate_reason?:       string | null;
}

export interface BuybackAppraisal {
    lines:              BuybackAppraisalLine[];
    offer_total:        number;
    accepted_count:     number;
    rejected_count:     number;
    rate_rules:         BuybackRateRules;
}

export interface BuybackPurchasePick {
    type_id: number;
    name: string;
    quantity: number;
    fill_source: string;
    unit_price: number | null;
    line_total: number | null;
}

export interface BuybackPurchaseShortfall {
    type_id: number | null;
    name: string;
    quantity: number;
}

export interface BuybackPurchaseFill {
    picks: BuybackPurchasePick[];
    shortfalls: BuybackPurchaseShortfall[];
    unresolved_names: string[];
    janice_tsv: string;
    shortfall_tsv: string;
    contract_total: number;
    refine_rate: number;
    refine_rate_source: string;
    facility_key: string;
    facility_name: string;
    sell_price_basis: string;
    sell_markup: number;
}

export const buyback_purchase_order_status = [
    'pending',
    'completed',
    'cancelled',
] as const
export type BuybackPurchaseOrderStatus = typeof buyback_purchase_order_status[number]

export interface BuybackPurchaseOrderLine {
    type_id: number;
    name: string;
    quantity: number;
    unit_price: number;
    line_total: number;
    fill_source: string;
}

export interface BuybackPurchaseOrder {
    id: number;
    status: BuybackPurchaseOrderStatus;
    source: string;
    created_by_user_id: number;
    character_id: number | null;
    character_name: string;
    contract_total: number;
    sell_price_basis: string;
    sell_markup: number;
    janice_tsv: string;
    created_at: string;
    completed_at: string | null;
    discord_thread_id: number | null;
    discord_thread_url: string | null;
    lines: BuybackPurchaseOrderLine[];
}

export const blueprint_owner_entity = [ 'character', 'corporation'  ] as const
export type BlueprintOwnerEntity = typeof blueprint_owner_entity[number]

export const blueprint_location_flag = [ 'Hangar', 'Cargo', 'AssetSafety', 'FleetHangar', 'Deliveries', 'CorpSAG'  ] as const
export type BlueprintLocationFlag = typeof blueprint_location_flag[number]

export type BlueprintOwner = ApiResponse<'BlueprintOwnerResponse'>

export interface Blueprint {
    item_id:                number;
    type_id:                number;
    blueprint_name:         string;
    type_name:              string;
    location_id:            number;
    location_flag:          BlueprintLocationFlag;
    material_efficiency:    number;
    time_efficiency:        number;
    runs:                   number;
    owner:                  BlueprintOwner;
    in_job:                 boolean;
    activity_id:            number | null;
}

export interface KindHealthLatest {
    id:                 number;
    captured_at:        string;
    location_id:        number;
    location_name:      string;
    short_name:         string;
    health_pct:         number | null;
    viability_pct:      number | null;
    targets:            number;
    listed_targets:     number;
    fulfilled:          number;
    viable_fulfilled:   number;
    isk:                number;
    synced_at:          string | null;
    history_days:       number;
}

export interface KindHealthHistoryPoint {
    id:                 number;
    captured_at:        string;
    health_pct:         number | null;
    viability_pct:      number | null;
    targets:            number;
    listed_targets:     number;
    fulfilled:          number;
    viable_fulfilled:   number;
    isk:                number;
    synced_at:          string | null;
    history_days:       number;
}

export interface KindHealth {
    latest:     KindHealthLatest | null;
    history:    KindHealthHistoryPoint[];
}

export interface MarketHealth {
    contracts:      KindHealth;
    sell_orders:    KindHealth;
    chart:          MarketHealthChartPoint[];
}

export interface MarketHealthChartPoint {
    captured_at:                    string;
    contracts_health_pct:           number | null;
    contracts_viability_pct:        number | null;
    sell_orders_health_pct:         number | null;
    sell_orders_viability_pct:      number | null;
}

export interface InferredSalesMonthlyVolumeClass {
    slug: string
    label: string
    count: number
}

export interface InferredSalesMonthlyVolumeRow {
    type_id: number
    name: string
    group: string
    category: string
    fills: number
    units: number
    isk: number
    isk_label: string
    amamake_avg: number
    jita: number | null
    freight: number
    markup_pct: number | null
    extra_isk: number | null
    extra_isk_label: string | null
}

export interface InferredSalesMonthlyVolumePage {
    location_id: number
    year: number
    month: number
    page: number
    page_size: number
    total: number
    total_pages: number
    sort: string
    sold_class: string
    q: string
    classes: InferredSalesMonthlyVolumeClass[]
    rows: InferredSalesMonthlyVolumeRow[]
}

export type OrderAssignment = ApiResponse<'AssignmentResponse'>

export type RootSingleItem = ApiResponse<'OrderItemResponse'>
export type OrderFitting = ApiResponse<'OrderFittingResponse'>

export interface BuildPack {
    title:          string;
    count:          number;
    price:          string | null;
    location_name:  string | null;
}

export type IndustrySingleOrder = ApiResponse<'OrderDetailResponse'>
export type OrderDeliveryLocation = ApiResponse<'OrderLocationResponse'>
export type OrderClaimCharacters = ApiResponse<'OrderClaimCharactersResponse'>
export type OrderPatch = ApiRequest<'PatchOrderRequest'>

export type OrderFittings = ApiResponse<'OrderFittingsResponse'>
export type OrderFittingShip = ApiResponse<'OrderFittingShip'>
export type OrderPurchaseList = ApiResponse<'OrderPurchaseList'>
export type OrderFittingsLine = ApiRequest<'OrderFittingsLineRequest'>
export type FittingBuyIndustryOrder = ApiResponse<'FittingBuyIndustryOrderSchema'>
export type OrderSupply = ApiResponse<'OrderSupplyResponse'>
export type OrderMaterialNeed = ApiResponse<'OrderMaterialNeedResponse'>
export type OrderLpNeed = ApiResponse<'OrderLpNeedResponse'>

export interface LoyaltyCurrency {
    id:                 number;
    name:               string;
    corporation_id:     number;
    /** What we pay for LP. */
    default_isk_per_lp: number;
    /** What we sell it at; null when we have no price. */
    sell_isk_per_lp:    number | null;
    /** Cheaper for the whole order from `from_lp` on. */
    volume_discounts:   { from_lp: number, isk_per_lp: number }[];
    /** Express (<24h) rate; null when express is switched off. */
    express_isk_per_lp: number | null;
    is_active:          boolean;
    allow_buy:          boolean;
    allow_sell:         boolean;
    /** Percent on the LP's price when we turn a buyer's LP into blueprints. */
    conversion_fee_percent: number;
}

export type LoyaltyOrderTier = 'standard' | 'express'

export interface LoyaltyMarketOrderClaim {
    id:                              number;
    amount:                          number;
    destination_character_name:      string;
    destination_corporation_name:    string;
    /** Resolved from the name for its logo; null when unknown. */
    destination_corporation_id?:     number | null;
    claimed_by_user_id:              number | null;
    claimed_by_name:                 string | null;
    claimed_by_character_id:         number | null;
    created_at:                      Date | string;
}

export interface LoyaltyMarketOrder {
    id:                         number;
    loyalty_point_id:           number;
    loyalty_point_name:         string;
    corporation_id:             number;
    side:                       'buy' | 'sell' | string;
    quantity:                   number;
    quantity_claimed:           number;
    quantity_remaining:         number;
    isk_per_lp:                 number;
    tier:                       LoyaltyOrderTier;
    /** Express SLA deadline; null for standard or cancelled orders. */
    express_due_at:             Date | string | null;
    status:                     string;
    created_by_user_id:         number | null;
    created_by_name:            string | null;
    created_by_character_id:    number | null;
    /** The character the LP comes from, when the seller said. */
    seller_character_id?:       number | null;
    seller_character_name?:     string;
    claimed_by_user_id:         number | null;
    claimed_by_name:            string | null;
    claimed_by_character_id:    number | null;
    destination_character_name: string;
    /** Logo id for the corporation the LP goes to; null when unknown. */
    destination_corporation_id?: number | null;
    discord_thread_id:          number | null;
    /** Only on GET /orders/{id}: link to the order's Discord thread. */
    discord_thread_url?:        string;
    notes:                      string;
    claims:                     LoyaltyMarketOrderClaim[];
    created_at:                 Date | string;
    updated_at:                 Date | string;
    completed_at:               Date | string | null;
}

export interface LoyaltyOrderStatsTier {
    /** Non-cancelled orders posted in the window. */
    orders:             number;
    /** Orders completed in the window (close time / price sample). */
    completed:          number;
    avg_close_seconds:  number | null;
    median_close_seconds?: number | null;
    /** Completed orders paid within 24 hours of posting. */
    paid_within_day?:   number;
    lp_completed?:      number;
    isk_completed?:     number;
    /** LP-weighted over completed orders. */
    avg_isk_per_lp:     number | null;
}

export interface LoyaltyOrderStatsWeek {
    /** Monday the week starts on (YYYY-MM-DD). */
    week_start: string;
    lp:         number;
}

export interface LoyaltyOrderStatsConverter {
    user_id:                number;
    name:                   string;
    character_id:           number | null;
    orders:                 number;
    lp:                     number;
    isk:                    number;
    /** First claim to paid, median. */
    median_settle_seconds:  number | null;
}

export interface LoyaltyOrderStats extends LoyaltyOrderStatsTier {
    days:       number;
    /** Posted to first claim, median over completed orders. */
    median_claim_seconds?:  number | null;
    /** First claim to paid, median over completed orders. */
    median_settle_seconds?: number | null;
    standard:   LoyaltyOrderStatsTier;
    express:    LoyaltyOrderStatsTier;
    /** LP completed per week, the last 12 weeks, oldest first. */
    weekly?:     LoyaltyOrderStatsWeek[];
    converters?: LoyaltyOrderStatsConverter[];
}

export interface LoyaltyMarketOrdersList {
    items:  LoyaltyMarketOrder[];
    total:  number;
    limit:  number | null;
    offset: number;
}

export type LoyaltyOffer = ApiResponse<'LoyaltyOfferResponse'>
export type LoyaltyOfferRequiredItem = ApiResponse<'LoyaltyOfferRequiredItem'>
export type LoyaltyOfferConversionCosts = ApiResponse<'LoyaltyOfferConversionCosts'>
export type LoyaltyOffersList = ApiResponse<'LoyaltyOffersListResponse'>
export type LoyaltyBuyOptions = ApiResponse<'LoyaltyBuyOptionsResponse'>
export type LoyaltyShipOffer = ApiResponse<'LoyaltyShipOffer'>
export type LoyaltyCharacterLp = ApiResponse<'LoyaltyCharacterLpResponse'>
export type LoyaltyPurchase = ApiResponse<'LoyaltyPurchaseResponse'>
/** A sell order from the Sell LP form; the rest of the request has defaults. */
export type LoyaltySell = Pick<Schemas['CreateLoyaltyMarketOrderRequest'], 'loyalty_point_id' | 'quantity' | 'seller_character_id' | 'expected_isk_per_lp'>
export type LoyaltyPurchaseCreate = ApiRequest<'CreateLoyaltyPurchaseRequest'>
export type LoyaltyPurchaseAction = ApiRequest<'LoyaltyPurchaseActionRequest'>['action']

export interface OrderBlueprintCoordinatorEveType {
    eve_type_id:    number;
    eve_type_name:  string;
}

export interface OrderBlueprintCoordinator {
    id:                 number;
    character_id:       number;
    character_name:     string;
    eve_types:          OrderBlueprintCoordinatorEveType[];
}

export type FleetMetrics = ApiResponse<'EveFleetMetric'>

export type FleetCommanderMetrics = ApiResponse<'EveFleetCommanderMetric'>
export type FleetCommander = ApiResponse<'EveFleetCommander'>

export interface CandidateFleetCommander {
    character_id:           number;
    character_name:         string;
    corporation_id:        number;
    corporation_name:       string;
}

export type CandidateFleet = ApiResponse<'CandidateFleetResponse'>

export interface EVEType {
    id:     number;
    name:   string;
}

export interface EVEGroup {
    id:     number;
    name:   string;
}

export interface EVECAtegory {
    id:     number;
    name:   string;
}

export interface SRPCurrentAmount {
    id:             number;
    program_id:     number;
    srp_value:      number;
    created_at:     string;
}

export type SRPProgram = ApiResponse<'ShipReimbursementProgramResponse'>
export type SRPProgramAmount = ApiResponse<'ShipReimbursementProgramAmountResponse'>
export type SRPRecalculationPreview = ApiResponse<'RecalculationPreviewResponse'>
export type SRPRecalculationResult = ApiResponse<'RecalculationResultResponse'>

export type DoctrineChangeRequestRow = ApiResponse<'ChangeRequestResponse'>
export type DoctrineChangeRequestDetail = ApiResponse<'ChangeRequestDetailResponse'>
export type ProposedFitCheck = ApiResponse<'FitCheckResponse'>
export type DoctrineChangePreview = ApiResponse<'ChangePreviewResponse'>
export type NewFittingProposalBody = ApiRequest<'FittingProposalBody'>
export type DoctrineChangeDiff = ApiResponse<'FieldDiffResponse'>
export type FittingChangeBody = ApiRequest<'FittingChangeRequest'>
export type DoctrineChangeBody = ApiRequest<'DoctrineChangeRequestBody'>

export type KillmailResolve = ApiResponse<'ResolveKillmailResponse'>

export type SRPStatsOverview = ApiResponse<'SrpStatsOverviewResponse'>
export type SrpRole = ApiResponse<'SrpRoleResponse'>
export type SrpFleetRole = SrpRole['role']
export type SrpMyTotals = ApiResponse<'SrpStatsMineResponse'>

export interface OnboardingStatusResponse {
    program_type:           string;
    current_version:        string;
    acknowledged_version:   string | null;
    is_current:             boolean;
}

export interface PageProgressStatusResponse {
    page_key:           string;
    version:            string | null;
    page_title:         string;
    read_sections:      string[];
    missing_sections:   string[];
    read_count:         number;
    section_total:      number;
    percent:            number;
    is_acknowledged:    boolean;
}

export interface MarkSectionReadResponse {
    page_key:           string;
    section_id:         string;
    version:            string;
    created:            boolean;
    read_count:         number;
    section_total:      number;
    percent:            number;
    is_acknowledged:    boolean;
}

export interface PageAckResponse {
    page_key:           string;
    version:            string;
    read_count:         number;
    section_total:      number;
    percent:            number;
    is_acknowledged:    boolean;
    missing_sections:   string[];
}

export interface PageProgressImportPage {
    page_key:           string;
    version:            string;
    page_title?:        string;
    section_total?:     number;
    read_sections:      string[];
    is_acknowledged?:   boolean;
}

export interface PageProgressImportResult {
    page_key:           string;
    version:            string;
    read_count:         number;
    section_total:      number;
    percent:            number;
    is_acknowledged:    boolean;
}

export interface PageProgressImportResponse {
    imported:           PageProgressImportResult[];
    skipped:            number;
}

export type CharacterMembership = ApiResponse<'MembershipCharacterSchema'>

export type LearningPersona = 'alliance' | 'militia' | 'other'

export type LearningContentKind =
    | 'guide'
    | 'blog'
    | 'page'
    | 'youtube'
    | 'external'
    | 'mentor_class'
    | 'other'

export interface LearningItem {
    slug:                   string;
    title:                  string;
    summary:                string;
    url:                    string;
    content_kind:           LearningContentKind;
    thumbnail_url:          string;
    estimated_minutes:      number | null;
    order:                  number;
}

export type LearningCertificate = ApiResponse<'CertificateSchema'>

export interface LearningCertificateAward {
    slug:                   string;
    title:                  string;
    awarded_at:             string;
}

export interface LearningMeResponse {
    persona:                LearningPersona | null;
    persona_confirmed:      boolean;
    completed_learning_slugs: string[];
    awards:                 LearningCertificateAward[];
}

export interface LearningCompleteResponse {
    learning_slug:          string;
    completed:              boolean;
    newly_awarded:          LearningCertificateAward[];
}

export interface LearningImportResponse {
    imported_slugs:         string[];
    persona:                LearningPersona | null;
    completed_learning_slugs: string[];
    awards:                 LearningCertificateAward[];
}

export interface CreatorAccount {
    provider:           string;
    platform_user_id:   string;
    platform_username:  string;
    is_live:            boolean;
    live_title:         string;
    live_started_at:    string | null;
    token_invalid:      boolean;
    last_synced_at:     string | null;
}

export type CampaignStatus = 'draft' | 'scheduled' | 'active' | 'paused' | 'completed' | 'archived'
export type CampaignAdvantageBasis = 'reading' | 'estimate' | 'unknown'
export type CampaignStatusChip = 'gaining' | 'holding' | 'losing'
export type CampaignPace = 'on_pace' | 'behind' | 'ahead'
export type CampaignSystemPriority = 'high' | 'medium' | 'low'
export type CampaignLeaderboardMetric = 'kills' | 'sites' | 'advantage' | 'fcs'
export type CampaignLeaderboardPeriod = 'week' | 'rolling7' | 'all'
export type CampaignCharacterState = 'ready' | 'needs_update' | 'lapsed' | 'removed' | 'missing'
export type CampaignKillmailOutcome = 'kill' | 'loss'

export interface CampaignSystemTrendPoint {
    captured_at:                string;
    contested_percent:          number | null;
    victory_points:             number | null;
}

export interface CampaignSystemSummary {
    id:                         number;
    name:                       string;
    solar_system_id:            number;
    role:                       string;
    goal:                       string;
    priority:                   CampaignSystemPriority;
    is_fw_objective:            boolean;
    contested_percent:          number | null;
    contested_change_24h:       number | null;
    victory_points:             number | null;
    victory_points_threshold:   number | null;
    operational_state:          string;
    contested_updated_at:       string | null;
    advantage_updated_at:       string | null;
    occupier_faction_id:        number | null;
    owner_faction_id:           number | null;
    advantage_basis:            CampaignAdvantageBasis;
    advantage_source:           'pilot' | 'manager' | 'frontlines';
    advantage_our_pct:          number | null;
    advantage_enemy_pct:        number | null;
    advantage_net_pct:          number | null;
    advantage_age_minutes:      number | null;
    advantage_is_stale:         boolean;
    kills_24h:                  number;
    losses_24h:                 number;
    kills_change_24h:           number;
    trend:                      CampaignSystemTrendPoint[];
    status_chip:                CampaignStatusChip;
}

export type CampaignAreaScope = 'constellation' | 'region'

export interface CampaignArea {
    id:                 number;
    scope:              CampaignAreaScope;
    name:               string;
    constellation_id:   number | null;
    region_id:          number | null;
    goal:               string;
    priority:           string;
}

export type CampaignKind = 'faction_warfare' | 'strategic'

export type CampaignPartyKind = 'character' | 'corporation' | 'alliance' | 'faction'
export type CampaignPartySide = 'enemy' | 'ally' | 'third_party'
export type CampaignStructureAffiliation = 'hostile' | 'friendly' | 'neutral'

export type CampaignParty = ApiResponse<'CampaignPartyOut'>

export type CampaignFitting = ApiResponse<'CampaignFittingOut'>

export interface CampaignStructure {
    id:                 number;
    name:               string;
    structure_type:     string;
    type_id:            number | null;
    solar_system_id:    number;
    system_name:        string;
    corporation_id:     number | null;
    corporation_name:   string;
    alliance_id:        number | null;
    alliance_name:      string;
    related_alliance_id: number | null;
    related_alliance_name: string;
    owner_alliance_id:  number | null;
    owner_alliance_ticker: string;
    affiliation:        CampaignStructureAffiliation;
    status:             'anchored' | 'reinforced' | 'destroyed' | 'unanchored';
    source:             'recon' | 'timer' | 'killmail';
    fitting:            string;
    reinforce_hour:     number | null;
    timer_id:           number | null;
    timer_at:           string | null;
    destroyed_at:       string | null;
    killmail_id:        number | null;
}

export interface CampaignListItem {
    id:                     number;
    slug:                   string;
    name:                   string;
    /** Managers and coordinators only; everyone else gets an Upcoming Campaign. */
    undisclosed:            boolean;
    short_code:             string;
    tagline:                string;
    kind:                   CampaignKind | '';
    status:                 CampaignStatus;
    start_at:               string;
    end_at:                 string;
    cover_image_url:        string;
    systems:                CampaignSystemSummary[];
    areas:                  CampaignArea[];
    parties:                CampaignParty[];
    structures_remaining:   number;
    structures_destroyed:   number;
    next_timer_at:          string | null;
    enlisted:               number;
    kills:                  number;
    isk_destroyed:          number;
    is_enlisted:            boolean;
}

export interface CampaignTotals {
    enlisted:               number;
    kills:                  number;
    losses:                 number;
    isk_destroyed:          number;
    isk_lost:               number;
    complexes:              number;
    advantage_sites:        number;
    advantage_generated:    number;
    structure_kills:        number;
    capital_kills:          number;
    structures_destroyed:   number;
    structures_remaining:   number;
    active_today:           number;
}

export interface CampaignDetail {
    id:                         number;
    slug:                       string;
    name:                       string;
    undisclosed:                boolean;
    /** This viewer gets only the Upcoming Campaign view. */
    redacted:                   boolean;
    viewer_role:                'manager' | 'coordinator' | 'member';
    /** The post pinned first in the Overview's news, if any. */
    pinned_post_id?:            number | null;
    /** Managers and Thinkspeak (campaigns.content): attach, detach and pin posts. */
    can_manage_content?:        boolean;
    /** Campaign roles this viewer holds: coordinator, fc, diplomat, recon. */
    viewer_roles?:              string[];
    /** This viewer reads the campaign because they are on its Ally side. */
    viewer_ally?:               boolean;
    /** What this viewer may change: sides, structures, timers, fleets, roles. */
    can_edit?:                  string[];
    /** Anyone taking part in the campaign adds timers to it here; no campaign role needed. */
    can_add_timer?:             boolean;
    coordination_ready:         boolean;
    coordinator_scopes:         string[];
    short_code:                 string;
    tagline:                    string;
    description_md:             string;
    cover_image_url:            string;
    kind:                       CampaignKind | '';
    status:                     CampaignStatus;
    start_at:                   string;
    end_at:                     string;
    commander_order_text:       string;
    commander_order_is_draft:   boolean;
    systems:                    CampaignSystemSummary[];
    areas:                      CampaignArea[];
    parties:                    CampaignParty[];
    structures:                 CampaignStructure[];
    fittings:                   CampaignFitting[];
    totals:                     CampaignTotals;
    is_enlisted:                boolean;
    characters_included:        number;
    characters_tracked:         number;
    standing_fleet_up:          boolean;
    standing_fleet_members:     number;
    standing_fleet_boss:        string | null;
    features:                   CampaignFeatures;
    paused_at:                  string | null;
    /** The Overview's timeline, oldest first (empty: the plain dates). Absent from older backends. */
    phases?:                    CampaignPhase[];
    /** The notice the Overview shows each visitor once (empty: none). */
    notice_title?:              string;
    notice_md?:                 string;
}

export interface CampaignWeekTarget {
    id:                     number;
    system:                 string;
    system_id:              number;
    goal:                   string;
    metric:                 string;
    target:                 number;
    progress:               number;
    pace_expected:          number;
    baseline:               number;
    pace:                   CampaignPace;
    proposed:               boolean;
    last_week_actual:       number;
    days_under_line:        number;
    projected_arc_date:     string | null;
    my_complexes:           number;
    my_advantage_sites:     number;
    my_readings:            number;
    my_structures_reported?: number;
}

export type CampaignObjectiveCode = CampaignWeekObjectiveRow['objective']

export type CampaignWeekObjectiveRow = ApiResponse<'WeekObjectiveRowOut'>

export interface CampaignWeekProgress {
    system:                 string;
    system_id:              number;
    contested_start:        number | null;
    contested_now:          number | null;
    victory_points_start:   number | null;
    victory_points_now:     number | null;
    advantage_our_start?:   number | null;
    advantage_our_now?:     number | null;
    /** Changed hands since the week opened: ours now, or theirs. */
    flipped?:               'captured' | 'lost' | null;
}

export interface CampaignWeekSummary {
    week_start?:    string;
    kills?:         number;
    complexes?:     number;
    active_pilots?: number;
}

export interface CampaignWeek {
    week_start:             string;
    week_end:               string | null;
    week_index:             number;
    week_count:             number;
    day_index:              number;
    /** The campaign is over: the week is its last one, read as it ended. */
    ended?:                 boolean;
    targets:                CampaignWeekTarget[];
    progress?:              CampaignWeekProgress[];
    /** The week's objective rows, built and ordered by the backend for the website and the desktop window. */
    objective_rows?:        CampaignWeekObjectiveRow[];
    commander_order_text:   string;
    summary:                CampaignWeekSummary;
}

export interface CampaignFleet {
    id:                 number;
    type:               string;
    description:        string;
    objective:          string;
    start_time:         string | null;
    status:             string;
    fleet_commander:    string | null;
    fleet_commander_id: number | null;
    doctrine:           string | null;
    aar_link:           string | null;
    is_live:            boolean;
    pilots:             number;
    kills:              number;
    losses:             number;
    isk_destroyed:      number;
}

export interface CampaignLeaderboardRow {
    rank:           number;
    user_id:        number;
    character_id:   number | null;
    character_name: string;
    value:          number;
}

export interface CampaignCorporationLeaderboardRow {
    rank:               number;
    corporation_id:     number | null;
    corporation_name:   string;
    /** Pilots who scored on this metric in the window. */
    pilots:             number;
    value:              number;
}

export interface CampaignKillmail {
    killmail_id:                number;
    killmail_time:              string;
    outcome:                    CampaignKillmailOutcome;
    solar_system_id:            number;
    victim_character_name:      string;
    victim_character_id:        number | null;
    victim_corporation_id:      number | null;
    victim_alliance_id:         number | null;
    victim_faction_id:          number | null;
    victim_ship_type_id:        number | null;
    killer_character_id:        number | null;
    killer_character_name:      string;
    killer_faction_id:          number | null;
    isk_value:                  number;
    enlisted_attacker_count:    number;
    is_solo:                    boolean;
    is_structure:               boolean;
    is_capital:                 boolean;
    structure_id:               number | null;
}

export interface CampaignSite {
    id:             number;
    occurred_at:    string;
    site_kind:      string;
    amount_lp:      number;
    system:         string;
    character_id:   number | null;
    character_name: string;
    plex_class:     string;
    plex_size:      string;
    confidence:     string;
}

export interface CampaignTimelineEvent {
    id:             number;
    kind:           string;
    occurred_at:    string;
    title:          string;
    body:           string;
    side:           string;
    source:         string;
    system:         string | null;
    is_active:      boolean;
}

export interface CampaignRosterPilot {
    user_id:                number;
    primary_character:      string;
    character_id:           number | null;
    corporation_id:         number | null;
    corporation_name:       string;
    timezone:               TimezoneTag;
    last_active_day:        string | null;
    characters_included:    number;
    characters_tracked:     number;
    kills:                  number;
    losses:                 number;
    isk_destroyed:          number;
    complexes:              number;
    advantage_sites:        number;
    fleets_attended:        number;
}

/** The roster rolled up by each pilot's primary character's corporation. */
export interface CampaignRosterCorporation {
    corporation_id:         number | null;
    corporation_name:       string;
    pilots:                 number;
    /** Pilots active in the last 7 days. */
    active_pilots:          number;
    characters_included:    number;
    kills:                  number;
    losses:                 number;
    isk_destroyed:          number;
    complexes:              number;
    advantage_sites:        number;
    fleets_attended:        number;
    last_active_day:        string | null;
}

export interface CampaignCoverageHour {
    hour:               number;
    our_active_days:    number;
    hostile_activity:   number;
}

export interface CampaignRoster {
    pilots:         CampaignRosterPilot[];
    corporations:   CampaignRosterCorporation[];
    coverage:       CampaignCoverageHour[];
    /** Pilots per timezone bracket in bracket order; bracket null is No TZ yet. */
    by_timezone:    { bracket: string | null; pilots: number }[];
}

export type CampaignReadinessCharacter = Omit<ApiResponse<'CharacterReadiness'>, 'state'> & {
    state:              CampaignCharacterState;
}

export type CampaignReadiness = Omit<ApiResponse<'ReadinessOut'>, 'characters'> & {
    characters: CampaignReadinessCharacter[];
}

export interface CampaignEnlistRequest {
    source?:                    string;
    notify_gang_forming?:       boolean;
    notify_standing_fleet?:     boolean;
    notify_activity_nearby?:    boolean;
    digest_hour?:               number;
}

export interface CampaignEnlistResponse {
    enlisted:                   boolean;
    characters_included:        number;
    characters_missing_scopes:  string[];
    token_chain_url:            string;
}

export interface CampaignAdvantageRequest {
    our_pct:    number;
    enemy_pct:  number;
}

export interface CampaignAdvantageResponse {
    accepted:   boolean;
    status:     string;
    our_pct:    number | null;
    enemy_pct:  number | null;
    net_pct:    number | null;
}

export interface IntelHull {
    type_id:            number;
    name:               string;
    count:              number;
    rank?:              number;
    /** Within on_grid_km; reports shared before distances were kept have none. */
    on_grid?:           number;    /** EVE ship group, e.g. Heavy Assault Cruiser (newer reports only). */
    group?:             string;
}

export interface IntelShipClass {
    name:               string;
    count:              number;
    rank:               number;
    on_grid?:           number;
    hulls:              IntelHull[];
}

export interface IntelOtherItem {
    type_id:            number;
    name:               string;
    group:              string;
    count:              number;
}

export interface IntelDscanSummary {
    objects:            number;
    ships:              number;
    capsules:           number;
    other:              number;
    classes:            IntelShipClass[];
    hulls:              IntelHull[];
    other_items:        IntelOtherItem[];
    /** Newer reports: false when the paste had no readable distances. */
    has_distances?:     boolean;
    on_grid_ships?:     number;
    on_grid_km?:        number;
}

export type IntelStanding = 'hostile' | 'neutral' | 'friendly';

export interface IntelLocalAlliance {
    id:                 number | null;
    name:               string;
    count:              number;
    standing:           IntelStanding;
    /** Reports shared before the affiliation database have no bloc. */
    bloc?:              IntelBlocRef | null;
}

export interface IntelLocalSummary {
    pilots:             number;
    resolved:           boolean;
    unknown?:           number;
    standings?:         Record<IntelStanding, number>;
    militia?:           { amarr: number; minmatar: number; none: number };
    alliances?:         IntelLocalAlliance[];
    /** Pilots outside an alliance, by corporation (newer reports only). */
    corporations?:      (IntelLocalAlliance & { id: number })[];
    /** Pilots by bloc (newer reports only). */
    blocs?:             IntelLocalBloc[];
    /** Every corporation, with its alliance (newer reports only). */
    all_corporations?:  IntelLocalCorporation[];
    /** Every pilot pasted, with their corporation and alliance (newer reports only). */
    characters?:        IntelLocalPilot[];
}

/** A corporation row of a Local report summary (an untyped dict from the API). */
export type IntelLocalCorporation = {
    id:                 number;
    name:               string;
    count:              number;
    standing:           IntelStanding;
    alliance_id:        number | null;
}

/** A pilot row of a Local report summary; ids are null when ESI didn't know the name. */
export type IntelLocalPilot = {
    name:               string;
    id:                 number | null;
    corporation_id:     number | null;
    alliance_id:        number | null;
    standing:           IntelStanding | null;
}

// Intel affiliation database: blocs, pets, alts, allies and associates.
export type IntelBlocRef = ApiResponse<'BlocRef'>
export type IntelEntityRef = ApiResponse<'EntityRef'>
export type IntelAffiliation = ApiResponse<'AffiliationSchema'>
export type IntelAffiliationReview = ApiResponse<'ReviewResponse'>
export type IntelQueueStats = ApiResponse<'QueueStatsSchema'>
export type IntelBlocSummary = ApiResponse<'BlocSummarySchema'>
export type IntelBlocDetail = ApiResponse<'BlocDetailResponse'>
export type IntelMemberCrosscheck = ApiResponse<'MemberCrosscheckRow'>
export type IntelEntitySearchResult = ApiResponse<'EntitySearchResult'>
export type IntelEntityProfile = ApiResponse<'EntityProfileResponse'>
export type IntelPartner = ApiResponse<'PartnerSchema'>
export type IntelInvestigation = ApiResponse<'InvestigateResponse'>
export type IntelDecisionRequest = ApiRequest<'DecisionRequest'>
export type IntelManualAffiliationRequest = ApiRequest<'ManualAffiliationRequest'>
export type IntelBlocPatch = ApiRequest<'BlocPatchRequest'>
export type IntelRelation = IntelManualAffiliationRequest['relation']
export type IntelEntityKind = IntelManualAffiliationRequest['kind']
/** A bloc row of a Local report summary (an untyped dict from the API). */
export type IntelLocalBloc = IntelBlocRef & {
    count:              number;
    groups:             (IntelEntityRef & { count: number; likely: boolean })[];
}

// A shared d-scan or Local; the API types its summary as a plain dict.
export type IntelReport = Omit<ApiResponse<'ReportResponse'>, 'kind' | 'summary'> & {
    kind:               'dscan' | 'local';
    summary:            IntelDscanSummary | IntelLocalSummary;
}
export type IntelPreview = Omit<ApiResponse<'PreviewResponse'>, 'kind' | 'summary'> & {
    kind:               'dscan' | 'local';
    summary:            IntelDscanSummary | IntelLocalSummary;
}
export type IntelRecent = ApiResponse<'RecentResponse'>
export type IntelRecentItem = ApiResponse<'RecentItemSchema'>

// Training tab: ships each character trains for, skill plans, accounts.
export type TrainingOverview = ApiResponse<'TrainingOverviewResponse'>
export type TrainingCharacterSummary = ApiResponse<'CharacterSummaryResponse'>
export type TrainingCharacter = ApiResponse<'TrainingCharacterResponse'>
export type TrainingShip = ApiResponse<'ShipResponse'>
export type TrainingShipStatus = ApiResponse<'ShipStatusResponse'>
export type TrainingGoal = ApiResponse<'GoalResponse'>
export type TrainingPlan = ApiResponse<'TrainingPlanResponse'>
export type TrainingShipOption = ApiResponse<'ShipOptionResponse'>
export type TrainingAccountOptions = ApiResponse<'AccountOptionsResponse'>
export type TrainingBring = ApiResponse<'BringResponse'>

// Trial tab and the corp Members row: trial length, tiers, ships, kills.
export type TrialReport = ApiResponse<'TrialReportResponse'>

export type LandingPulse = ApiResponse<'LandingPulseResponse'>
export type LandingEvent = ApiResponse<'LandingEvent'>
export type LandingMoment = ApiResponse<'LandingMoment'>
export type LandingWeek = ApiResponse<'LandingWeekResponse'>
export type TrialStatus = ApiResponse<'TrialStatusResponse'>
export type TrialProgress = ApiResponse<'TrialProgressResponse'>
export type TrialCompare = ApiResponse<'TrialCompareResponse'>
export type TrialShips = ApiResponse<'TrialShipsResponse'>
export type TrialFleet = ApiResponse<'TrialFleetResponse'>
export type MemberInsights = ApiResponse<'MemberInsightsResponse'>
export type CorporationMemberPromote = ApiResponse<'CorporationMemberPromoteResponse'>
export type CorporationMemberStatus = ApiResponse<'CorporationMemberStatusResponse'>
export type CorporationMemberStatusAction = ApiRequest<'CorporationMemberStatusRequest'>['action']
export type TrainingBringDoctrine = ApiResponse<'BringDoctrineResponse'>
export type TrainingDoctrineCell = ApiResponse<'DoctrineCellResponse'>
// Fleet Roles guide ladders: the best character and fit on each hull.
export type TrainingHullReadiness = ApiResponse<'HullReadinessResponse'>
// Fleet Roles guides: who flies a role most, and recent fleets that flew it.
export type TrainingRoleSpotlight = ApiResponse<'RoleSpotlightResponse'>
export type TrainingRoleHullUsage = ApiResponse<'RoleHullUsageResponse'>
export type TrainingGoalPatch = ApiRequest<'GoalPatchRequest'>
export type TrainingAccountMove = ApiRequest<'AccountMoveRequest'>

export type LearningManageGuide = ApiResponse<'ManageLearningSchema'>
export type LearningManageGuideWrite = ApiRequest<'ManageLearningRequest'>
export type LearningManageCertificate = ApiResponse<'ManageCertificateSchema'>
export type LearningManageCertificateWrite = ApiRequest<'ManageCertificateRequest'>
export type LearningManageAward = ApiRequest<'ManageAwardRequest'>
export type LearningManageOnboarding = ApiResponse<'ManageOnboardingSchema'>
export type LearningManageSkillset = ApiResponse<'ManageSkillsetSchema'>
export type LearningManageSkillsetWrite = ApiRequest<'ManageSkillsetRequest'>
export type LearningManageSkillImportPreview = ApiResponse<'ManageSkillImportPreview'>
export type LearningManageSkillPlanLink = ApiResponse<'ManageSkillPlanLink'>
export type SkillPlanProgress = ApiResponse<'PlanProgress'>
export type SkillPlanFlyCharacter = ApiResponse<'FlyCharacter'>
export type SkillPlanFittingStatus = ApiResponse<'FittingFlyStatus'>
export type DoctrineSkillPlans = ApiResponse<'DoctrineSkillPlans'>
export type DoctrineBoard = ApiResponse<'DoctrineBoardResponse'>
export type FittingCheck = ApiResponse<'PilotFitCheckResponse'>
export type FittingSupplyPlace = ApiResponse<'FittingSupplyPlace'>
export type HullPilot = ApiResponse<'HullPilot'>
export type DoctrineReadiness = ApiResponse<'DoctrineReadinessResponse'>
export type CreatorModerationAccount = ApiResponse<'ModerationAccountSchema'>
export type CreatorModerationItem = ApiResponse<'ModerationItemSchema'>
// Corporation recruitment requirements (applications app)
export type CorporationRequirements = ApiResponse<'CorporationRequirements'>
export type MyCorporationRequirements = ApiResponse<'MyCorporationRequirements'>
export type ManagedCorporationRequirements = ApiResponse<'ManagedCorporationRequirements'>
export type ManagedRequirementRule = ApiResponse<'ManagedRequirementRule'>
export type RequirementRule = ApiResponse<'RequirementRule'>
export type RequirementCheck = ApiResponse<'RequirementCheck'>
export type RequirementOptions = ApiResponse<'RequirementOptions'>
export type ApplicationRequirements = ApiResponse<'ApplicationRequirements'>
export type ApplicationActivity = ApiResponse<'ApplicationActivityResponse'>
export type RequirementCreateRequest = ApiRequest<'RequirementCreateRequest'>
export type RequirementUpdateRequest = ApiRequest<'RequirementUpdateRequest'>
export type RedditReviewItem = ApiResponse<'RedditReviewItem'>
export type RedditReviewQueue = ApiResponse<'RedditReviewQueue'>
export type RedditReviewDecision = ApiResponse<'RedditReviewDecision'>
export type RedditRotationPost = ApiResponse<'RedditRotationPost'>
export type RedditRotationMonth = ApiResponse<'RedditRotationMonth'>
export type RedditRotation = ApiResponse<'RedditRotation'>
export type RedditActionResult = ApiResponse<'RedditActionResult'>

export type NpsiSource = ApiResponse<'NpsiSourceResponse'>
export type NpsiSourceList = ApiResponse<'NpsiSourceList'>
export type NpsiSourceCreate = ApiRequest<'NpsiSourceCreate'>
export type NpsiSourcePatch = ApiRequest<'NpsiSourcePatch'>
export type NpsiEventPreview = ApiResponse<'NpsiEventPreview'>

export type HelpCategory = ApiResponse<'HelpCategoryResponse'>
export type HelpSettings = ApiResponse<'HelpSettingsResponse'>
export type HelpPanel = ApiResponse<'HelpPanelResponse'>
export type PostTagCount = ApiResponse<'EveTagCountResponse'>
export type PostTagMergePreview = ApiResponse<'EveTagMergePreview'>
export type HelpCategoryCreate = ApiRequest<'HelpCategoryCreate'>
export type HelpCategoryPatch = ApiRequest<'HelpCategoryPatch'>
// Settings editors (admin -> app migration)
export type MarketHub = ApiResponse<'HubResponse'>
export type MarketHubCreate = ApiRequest<'HubCreateRequest'>
export type MarketHubPatch = ApiRequest<'HubPatchRequest'>
export type MarketHubExpectations = ApiResponse<'HubExpectationsResponse'>

export type LoyaltySettingsCurrency = ApiResponse<'SettingsCurrency'>
export type LoyaltyCurrencyPatch = ApiRequest<'CurrencyPatchRequest'>

export type BuybackManageSettings = ApiResponse<'ManageSettings'>
export type BuybackManageItem = ApiResponse<'ManageItem'>
export type BuybackSettingsPatch = ApiRequest<'SettingsPatchRequest'>

export type FreightManageRoutes = ApiResponse<'ManageRoutes'>
export type FreightManageRoute = ApiResponse<'ManageRoute'>
export type FreightRouteCreate = ApiRequest<'RouteCreateRequest'>
export type FreightRoutePatch = ApiRequest<'RoutePatchRequest'>
export type FreightRouteLocation = ApiResponse<'RouteLocation'>
export type FreightRouteQuote = ApiResponse<'RouteQuote'>
export type FreightPricingPreview = ApiResponse<'PricingPreview'>

// Freight pricing v2: freeform quotes and the manage banks.
export type FreightSystem = ApiResponse<'FreightSystemResponse'>
export type FreightDestinations = ApiResponse<'FreightDestinationsResponse'>
export type FreightDestination = ApiResponse<'FreightDestinationResponse'>
export type FreightQuote = ApiResponse<'FreightQuoteResponse'>
export type FreightQuoteLeg = ApiResponse<'FreightQuoteLeg'>
export type FreightQuoteBreakdown = ApiResponse<'FreightQuoteBreakdown'>
export type FreightQuoteError = ApiResponse<'FreightQuoteErrorResponse'>
export type FreightQuoteDiscount = ApiResponse<'FreightQuoteDiscount'>
export type FreightDiscountQuoteRequest = ApiRequest<'DiscountQuoteRequest'>
export type FreightDiscountCode = ApiResponse<'DiscountCode'>
export type FreightDiscountCodeDetail = ApiResponse<'DiscountCodeDetail'>
export type FreightDiscountCodeCreate = ApiRequest<'DiscountCodeCreate'>
export type FreightDiscountCodePatch = ApiRequest<'DiscountCodePatch'>
export type FreightPricingSettings = ApiResponse<'PricingSettings'>
export type FreightPricingPatch = ApiRequest<'PricingSettingsPatch'>
export type FreightManageSystem = ApiResponse<'ManageFreightSystem'>
export type FreightAddSystemsResult = ApiResponse<'AddSystemsResponse'>
export type FreightBlockedStationType = ApiResponse<'BlockedStationType'>
export type FreightServiceSettings = ApiResponse<'FreightServiceSettings'>
export type FreightServiceSettingsPatch = ApiRequest<'FreightServiceSettingsPatch'>
export type FreightChangeLogEntry = ApiResponse<'FreightChangeLogEntry'>
export type FreightChangeLogPage = ApiResponse<'FreightChangeLogPage'>
export type FreightQuoteOptions = ApiResponse<'FreightQuoteOptionsResponse'>
export type FreightQuoteCorporation = ApiResponse<'FreightQuoteCorporation'>
export type FreightQuotePlace = ApiResponse<'FreightQuotePlace'>
export type FreightStandardRoute = ApiResponse<'FreightStandardRoute'>
export type FreightPopularRoute = ApiResponse<'FreightPopularRouteResponse'>
export type FreightServiceCorporation = ApiResponse<'ServiceCorporation'>
export type CampaignSettings = ApiResponse<'CampaignSettingsOut'>
export type CampaignCoordination = ApiResponse<'CampaignCoordinationOut'>
export type CampaignCoordinationPut = ApiRequest<'CampaignCoordinationRequest'>
export type CampaignDiscordLink = ApiResponse<'CampaignDiscordLinkOut'>
export type CampaignDiscordLinkPatch = ApiRequest<'CampaignDiscordLinkRequest'>
export type CampaignCoordinator = ApiResponse<'CampaignCoordinatorOut'>
export type CampaignRoles = ApiResponse<'CampaignRolesOut'>
export type CampaignContent = ApiResponse<'CampaignContentOut'>
export type CampaignPeople = ApiResponse<'CampaignPeopleOut'>
export type CampaignRole = ApiResponse<'CampaignRoleOut'>
export type CampaignRoleMember = ApiResponse<'CampaignRoleMemberOut'>
export type DiscordRoleOption = ApiResponse<'DiscordRoleOption'>
export type CampaignRoleSuggestions = ApiResponse<'CampaignRoleSuggestionsOut'>
export type CampaignRoleSuggestion = ApiResponse<'CampaignRoleSuggestionOut'>
export type CampaignDoctrine = ApiResponse<'CampaignDoctrineOut'>
export type CampaignDoctrines = ApiResponse<'CampaignDoctrinesOut'>
export type CampaignFeatures = ApiResponse<'CampaignFeatures'>
export type CampaignTimer = ApiResponse<'CampaignTimerOut'>
export type CampaignTimerToken = ApiResponse<'CampaignTimerTokenOut'>
export type CampaignTimerTokenCreated = ApiResponse<'CampaignTimerTokenCreated'>
export type CampaignWar = ApiResponse<'CampaignWarOut'>
export type CampaignSideAlliance = ApiResponse<'CampaignSideAllianceOut'>
export type CampaignBattle = ApiResponse<'CampaignBattleOut'>
export type CampaignBattleReportLink = ApiResponse<'CampaignBattleReportLinkOut'>
export type CampaignBattleStats = ApiResponse<'CampaignBattleStatsOut'>
export type CampaignBattleDay = ApiResponse<'CampaignBattleDayOut'>
export type CampaignStructureLoss = ApiResponse<'CampaignStructureLossOut'>
export type CampaignActivePilots = ApiResponse<'CampaignActivePilotsOut'>
export type CampaignSettingsSystem = ApiResponse<'SettingsSystemOut'>
export type CampaignCreate = ApiRequest<'CampaignCreateRequest'>
export type CampaignSettingsPatch = ApiRequest<'CampaignPatchRequest'>
export type CampaignPayoutCodes = ApiResponse<'PayoutCodesOut'>
export type CampaignPayoutCode = ApiResponse<'PayoutCodeOut'>
export type CampaignPayoutCodePut = ApiRequest<'PayoutCodeRequest'>
export type CampaignPhase = ApiResponse<'CampaignPhaseOut'>
export type CampaignPhaseInput = ApiRequest<'CampaignPhaseIn'>

// Manage hub (/api/manage)
export type ManageSummary = ApiResponse<'ManageSummaryResponse'>
export type ManageQueue = ApiResponse<'ManageQueueResponse'>
export type ManageScreen = ApiResponse<'ManageScreenResponse'>
export type ManageEntityMatch = ApiResponse<'ManageEntityMatchResponse'>
export type ManageSettingFound = ApiResponse<'SettingFoundResponse'>
export type ManageChanges = ApiResponse<'ChangesResponse'>
export type ManageChange = ApiResponse<'ChangeResponse'>
export type ManageRequestRow = ApiResponse<'RequestRowResponse'>
export type ManageRequest = ApiResponse<'RequestResponse'>
export type ManageRequestChange = ApiResponse<'RequestChangeResponse'>
export type ManageRequestApproval = ApiRequest<'ApproveBody'>
export type ManageAssistantAction = ApiResponse<'ActionModeResponse'>
export type ManageChangeValue = ApiResponse<'ChangeValueResponse'>

/** GET /api/campaigns/choices: each choice list with its backend `TextChoices` labels. */
export type CampaignChoices = ApiResponse<'CampaignChoicesOut'>
/** One stored campaign choice and its label. */
export type CampaignChoice = CampaignChoices['status'][number]

// Learning Center mentors (/api/learning/mentors)
export type MentorAvailability = ApiResponse<'AvailabilitySchema'>
export type MentorPerson = ApiResponse<'MentorPersonSchema'>
export type MentorClassRef = ApiResponse<'MentorClassRefSchema'>
export type MentorCard = ApiResponse<'MentorCardSchema'>
export type MentorRequest = ApiResponse<'MentorRequestSchema'>
export type MentorsHome = ApiResponse<'MentorsHomeResponse'>
export type MentorsMe = ApiResponse<'MentorsMeResponse'>
export type MentorRequirementCheck = ApiResponse<'RequirementCheckSchema'>
export type MentorClassDetail = ApiResponse<'MentorClassDetailResponse'>
export type MentorCreateRequest = ApiRequest<'CreateMentorRequestBody'>
export type MentoringView = ApiResponse<'MentoringResponse'>
export type MentorSlots = ApiResponse<'MentorSlotsResponse'>
export type MentorSettings = ApiResponse<'MentorSettingsResponse'>
export type MentorSettingsPatch = ApiRequest<'MentorSettingsBody'>
export type MentorTeaching = ApiResponse<'MentorTeachingSchema'>
export type MentorClassBody = ApiRequest<'MentorClassBody'>
export type MentorClassEdit = ApiResponse<'MentorClassEditResponse'>
export type MentorClassCreated = ApiResponse<'MentorClassCreatedResponse'>
export type MentorClassOptions = ApiResponse<'MentorClassOptionsResponse'>
export type MentorClassCover = ApiResponse<'MentorClassCoverSchema'>
export type MentorsAdmin = ApiResponse<'MentorsAdminResponse'>
export type MentorReport = ApiResponse<'MentorReportSchema'>
export type MentorAdminClass = ApiResponse<'AdminMentorClassSchema'>
export type MentorAdminMentor = ApiResponse<'AdminMentorSchema'>
export type MentorsMetrics = ApiResponse<'MentorsMetricsResponse'>
export type MentorAction = ApiResponse<'MentorActionResponse'>

// Fleet invite sign-up from the one-time I'm available link (/api/fleets/rsvp/{token})
export type RsvpForm = ApiResponse<'RsvpFormResponse'>
export type RsvpFleet = ApiResponse<'RsvpFleetResponse'>
export type RsvpCharacter = ApiResponse<'RsvpCharacterResponse'>
export type RsvpFit = ApiResponse<'RsvpFitResponse'>
export type RsvpResult = ApiResponse<'RsvpResultResponse'>
export type RsvpShip = ApiResponse<'RsvpShipResponse'>
export type RsvpPick = ApiRequest<'RsvpPickRequest'>
export type RsvpSubmit = ApiRequest<'RsvpSubmitRequest'>

// Tasks (/api/tasks)
export type TaskItem = ApiResponse<'TaskResponse'>
export type TaskPerson = ApiResponse<'PersonResponse'>
export type TaskDetail = ApiResponse<'TaskDetailResponse'>
export type TaskComment = ApiResponse<'TaskCommentResponse'>
export type TaskRestock = ApiResponse<'RestockResponse'>
export type MyTasks = ApiResponse<'MyTasksResponse'>
export type TaskCount = ApiResponse<'TaskCountResponse'>
export type TaskCreate = ApiRequest<'TaskCreateRequest'>
export type TaskAssignees = ApiResponse<'AssigneesResponse'>
export type TaskAssigneePerson = ApiResponse<'AssigneePersonResponse'>
export type TaskRuleSetting = ApiResponse<'RuleSettingResponse'>
export type TaskRuleSettingPatch = ApiRequest<'RuleSettingPatch'>
export type TaskPreferences = ApiResponse<'TaskPreferencesResponse'>
export type TaskPreferencesPatch = ApiRequest<'TaskPreferencesPatch'>
export type TaskDigest = ApiResponse<'DigestSettingsResponse'>
export type TaskDigestPatch = ApiRequest<'DigestSettingsPatch'>

// ESI health (Manage › ESI health, and a corporation's director token)
export type EsiHealthCorporation = ApiResponse<'CorporationHealthResponse'>
export type EsiHealthPilot = ApiResponse<'PilotHealthResponse'>
export type EsiScopeRollout = ApiResponse<'ScopeRolloutResponse'>
export type EsiScopeRolloutPatch = ApiRequest<'ScopeRolloutPatch'>
export type EsiMessageResult = ApiResponse<'MessageResponse'>
export type DirectorToken = ApiResponse<'DirectorTokenResponse'>

// Structure browser (/api/structures/locations)
export type StructureLocationCard = ApiResponse<'LocationCard'>
export type StructureLocationList = ApiResponse<'LocationList'>
export type StructureLocationDetail = ApiResponse<'LocationDetail'>
export type StructureLocationModule = ApiResponse<'LocationModule'>
export type StructureLocationChange = ApiResponse<'LocationChangeEntry'>
export type StructureLocationPatch = ApiRequest<'LocationPatch'>
export type StructureLocationParse = ApiResponse<'LocationParseResult'>
export type StructureLocationDocked = ApiResponse<'LocationDocked'>
export type StructureLocationSubmissionRequest = ApiRequest<'LocationSubmissionRequest'>
export type StructureLocationSubmission = ApiResponse<'LocationSubmissionRow'>
export type StructureLocationManage = ApiResponse<'LocationManage'>
export type StructureTaxRequest = ApiResponse<'LocationTaxRequestRow'>
export type StructureTaxChange = ApiResponse<'LocationTaxChange'>
export type StructureTaxRequestBody = ApiRequest<'LocationTaxRequestBody'>
export type StructureLocationRetired = ApiResponse<'LocationRetired'>
export type StructureLocationService = ApiResponse<'LocationService'>
export type StructureRigBonus = ApiResponse<'RigBonus'>
export type StructureLocationHoldings = ApiResponse<'LocationHoldings'>
export type StagingLocation = ApiResponse<'StagingLocation'>
export type Stagings = ApiResponse<'Stagings'>
export type StructureLocationUsers = ApiResponse<'LocationUsers'>
export type UniverseStructure = ApiResponse<'UniverseStructure'>
export type UniverseStructureTarget = ApiRequest<'StructureTargetRequest'>
export type UniverseStructureCondition = ApiRequest<'StructureConditionRequest'>
export type UniverseStructureList = ApiResponse<'UniverseStructureList'>
export type UniverseStructureMatch = ApiResponse<'StructureMatchResponse'>
export type UniverseStructureReport = ApiRequest<'StructureReportRequest'>
export type UniverseTimer = ApiResponse<'UniverseTimer'>
export type UniverseTimerList = ApiResponse<'UniverseTimerList'>
export type UniverseMoon = ApiResponse<'UniverseMoon'>
export type UniverseMoonChoice = ApiResponse<'MoonChoice'>
export type UniverseMoonChoiceList = ApiResponse<'MoonChoiceList'>
export type MoonProfit = ApiResponse<'MoonProfit'>
export type MoonMetenoxKill = ApiResponse<'MoonMetenoxKill'>
export type UniverseMoonList = ApiResponse<'UniverseMoonList'>
export type JumpShips = ApiResponse<'JumpShipsResponse'>
export type JumpOwnedShip = ApiResponse<'JumpOwnedShip'>
export type JumpRoute = ApiResponse<'JumpRouteResponse'>
export type JumpPlan = ApiResponse<'JumpPlan'>
export type JumpStop = ApiResponse<'JumpStop'>
export type JumpOtherSystem = ApiResponse<'JumpOtherSystem'>
export type JumpKiller = ApiResponse<'JumpKiller'>
export type JumpCynoPilot = ApiResponse<'JumpCynoPilot'>
export type JumpAskRequest = ApiRequest<'CynoAskRequest'>
export type UniverseMoonReport = ApiResponse<'MoonParsingResult'>

// Fleet voice (Mumble): /voice and the fleet Settings voice section
export type VoiceStatus = ApiResponse<'VoiceStatusResponse'>
export type VoiceConnect = ApiResponse<'VoiceConnectResponse'>
export type VoiceCertificate = ApiResponse<'VoiceCertificateResponse'>
export type VoiceFleet = ApiResponse<'VoiceFleetResponse'>
export type FleetVoiceOption = ApiResponse<'FleetVoiceOptionResponse'>
/** A campaign an allied FC schedules fleets for (docs/campaigns/ally-fleets.md). */
export type FleetCampaignHost = ApiResponse<'FleetCampaignHostResponse'>
export type DepartureGroup = ApiResponse<'DepartureGroupResponse'>
export type DepartureAnswer = ApiRequest<'DepartureAnswerRequest'>
export type HistoryEntry = ApiResponse<'HistoryEntryResponse'>
export type FlaggedJoin = ApiResponse<'FlaggedJoinResponse'>
export type ExitSurveyForm = ApiResponse<'ExitSurveyFormResponse'>

export type CapitalTargets = ApiResponse<'TargetListResponse'>
export type CapitalTarget = ApiResponse<'TargetSchema'>
export type CapitalPilotList = ApiResponse<'PilotListResponse'>
export type CapitalPilot = ApiResponse<'PilotSchema'>
export type CapitalCheck = ApiResponse<'CheckResponse'>

// Battle reports at /brs (#3570).
export type BattleReport = ApiResponse<'BattleReportResponse'>
export type BattleReportSide = ApiResponse<'BattleReportSide'>
export type BattleReportListItem = ApiResponse<'BattleReportListItem'>
export type BattleReportCreate = ApiRequest<'BattleReportCreateRequest'>
export type BattleReportPatch = ApiRequest<'BattleReportPatchRequest'>

// Member media publishing (#3607): /api/publishing
export type PublishingStatus = ApiResponse<'StatusOut'>
export type PublishingSubmissionRequest = ApiRequest<'SubmissionIn'>
export type PublishingSubmissionCreated = ApiResponse<'SubmissionCreatedOut'>
export type PublishingUploadTarget = ApiResponse<'UploadTargetOut'>
export type PublishingSubmission = ApiResponse<'SubmissionOut'>
export type PublishingApprovalItem = ApiResponse<'ApprovalItemOut'>
export type PublishingReview = ApiResponse<'ReviewOut'>
export type PublishingCopy = ApiRequest<'CopyIn'>
export type PublishingDone = ApiResponse<'DoneOut'>
export type PublishingSetup = ApiResponse<'SetupOut'>
export type PublishingSetupStep = ApiResponse<'SetupStepOut'>
export type PublishingSetupTest = ApiResponse<'SetupTestOut'>
export type PublishingStory = ApiResponse<'StoryOut'>
export type PublishingStoryChannel = ApiResponse<'StoryChannelOut'>
export type PublishingStoryApproval = ApiRequest<'StoryApproveIn'>
export type PublishingStoryDone = ApiResponse<'StoryDoneOut'>
export type PublishingTikTokCreator = ApiResponse<'TikTokCreatorOut'>
export type PublishingSchedule = ApiResponse<'ScheduleOut'>
export type PublishingScheduleEntry = ApiResponse<'ScheduleEntryOut'>
export type PublishingOut = ApiResponse<'OutOut'>
export type PublishingOutStory = ApiResponse<'OutStoryOut'>

export type ManageDeliveryLocation = ApiResponse<'ManageLocationResponse'>
export type ManageDeliveryLocationAdd = ApiRequest<'ManageLocationAdd'>
export type ManageDeliveryLocationPatch = ApiRequest<'ManageLocationPatch'>
export type ManageProduct = ApiResponse<'ManageProductResponse'>
export type ManageProductList = ApiResponse<'ManageProductList'>

export type FittingAdmin = ApiResponse<'FittingAdminResponse'>
export type FittingAdminBody = ApiRequest<'FittingAdminBody'>
export type RetiredItem = ApiResponse<'RetiredItemResponse'>
export type HistoryVersion = ApiResponse<'HistoryVersionResponse'>
export type DoctrineAdminBody = ApiRequest<'DoctrineAdminBody'>
export type DoctrineProposalBody = ApiRequest<'DoctrineProposalBody'>
export type RefitProposalBody = ApiRequest<'RefitProposalBody'>
export type SubstitutionProposalBody = ApiRequest<'SubstitutionProposalBody'>
export type SkillOverridesBody = ApiRequest<'SkillOverridesBody'>
export type RestockCount = ApiResponse<'RestockCountResponse'>

// Market seeding (/api/market/seeding)
export type SeedingMarket = ApiResponse<'SeedingMarket'>
export type SeedingItems = ApiResponse<'SeedingItemsResponse'>
export type SeedingItem = SeedingItems['items'][number]
export type SeedingItemDetail = ApiResponse<'SeedingItemDetail'>
export type SeedingFits = ApiResponse<'SeedingFitsResponse'>
export type SeedingFit = SeedingFits['fits'][number]
export type SeedingFitDetail = ApiResponse<'SeedingFitDetail'>
export type SeedingReport = ApiResponse<'SeedingReportResponse'>
export type SeedingOrder = ApiResponse<'SeedingOrder'>
export type SeedingQuote = ApiResponse<'SeedingQuoteResponse'>
export type SeedingQuoteBody = ApiRequest<'SeedingQuoteRequest'>
export type SeedingOrderBody = ApiRequest<'SaveSeedingOrderRequest'>
export type SeedingOrderSaved = ApiResponse<'SaveSeedingOrderResponse'>
export type SeedingOrderPatch = ApiRequest<'PatchSeedingOrderRequest'>
export type SeedingChance = SeedingQuote['lines'][number]['chance']
export type SeedingHaul = SeedingOrderBody['haul']
export type SeedingMarketKey = SeedingMarket['key']

// Bringing a corporation into Associates (/api/applications/associates)
export type AssociateRequest = ApiResponse<'AssociateRequestResponse'>
export type AssociateCorporation = ApiResponse<'AssociateCorporationResponse'>
export type AssociateChecks = ApiResponse<'AssociateChecksResponse'>
export type AssociateActionBody = ApiRequest<'AssociateActionRequest'>

// Affiliations: where we stand with other groups (/api/intel/standings)
export type IntelStandings = ApiResponse<'StandingsResponse'>
export type IntelStandingGroup = IntelStandings['groups'][number]
export type IntelStartingCampaign = NonNullable<IntelStandings['campaign']>
export type IntelStandingValue = IntelStandingGroup['standing']
export type IntelStandingResult = ApiResponse<'StandingSearchResult'>
export type IntelStandingGroupPage = ApiResponse<'GroupPageResponse'>
export type IntelStandingBody = ApiRequest<'StandingRequest'>
export type IntelRecord = ApiResponse<'RecordOut'>
export type IntelRecordKind = IntelRecord['kind']
export type IntelRecordAudience = IntelRecord['audience']
export type IntelRecordBody = ApiRequest<'RecordRequest'>
export type IntelRecordPatch = ApiRequest<'RecordFields'>
export type IntelKnownStructure = ApiResponse<'KnownStructure'>
export type IntelFliesWith = ApiResponse<'FliesWith'>
export type IntelFightsIn = ApiResponse<'FightsIn'>
export type IntelRecommendations = ApiResponse<'Recommendations'>
export type IntelRecommendation = ApiResponse<'Recommendation'>
export type IntelRecommendationBody = ApiRequest<'RecommendationRequest'>
export type IntelVerdict = IntelRecommendationBody['verdict']

// Stamps and positions (/api/achievements)
export type PilotAchievements = ApiResponse<'PilotAchievements'>
export type PilotPosition = ApiResponse<'PilotPosition'>
export type PilotDeploymentDetail = ApiResponse<'PilotDeploymentDetail'>

/** Assets nobody uses (docs/idle-assets.md). */
export type IdleAssets = ApiResponse<'IdleAssetsResponse'>
export type AssetHangar = ApiResponse<'AssetHangar'>
export type AssetToBring = ApiResponse<'AssetToBring'>
export type NeededAsset = ApiResponse<'NeededAsset'>
export type NeededAssetsContract = ApiResponse<'NeededAssetsContract'>
export type AssetAsk = ApiResponse<'AssetAskRow'>
export type AssetsAccess = ApiResponse<'AssetsAccessResponse'>
export type AssetsOverview = ApiResponse<'AssetsOverviewResponse'>
export type AssetGroup = ApiResponse<'AssetGroup'>
export type AssetsCharacter = ApiResponse<'AssetsCharacter'>
export type AssetReason = ApiResponse<'AssetReasonRow'>['reason']
export type AssetShips = ApiResponse<'AssetShipsResponse'>
export type AssetShip = ApiResponse<'AssetShipRow'>
export type ShipsToAsk = ApiResponse<'ShipsToAskResponse'>
export type NeededItems = ApiResponse<'NeededItemsResponse'>
export type AssetStaging = ApiResponse<'AssetStaging'>
export type AssetPilot = ApiResponse<'AssetPilot'>
export type AssetAskRequest = ApiRequest<'AssetAskRequest'>
export type AssetAskResult = ApiResponse<'AssetAskResponse'>
export type AssetAnswer = ApiRequest<'AssetAskAnswerRequest'>['answer']
export type AssetOrganizer = ApiResponse<'AssetOrganizerRow'>
export type AssetOffer = ApiResponse<'AssetOffer'>
export type AssetSaleContract = ApiResponse<'AssetSaleContract'>
export type Exports = ApiResponse<'ExportsResponse'>
export type ExportStation = ApiResponse<'ExportStation'>
export type ExportOfferSummary = ApiResponse<'ExportOfferSummary'>
export type ExportOffer = ApiResponse<'ExportOfferResponse'>
export type ExportOfferRequest = ApiRequest<'ExportOfferRequest'>

/** A named link to the corporation quiz, and what came of it. */
export type NamedLink = ApiResponse<'NamedLink'>
export type NamedLinkRequest = ApiRequest<'NamedLinkRequest'>
