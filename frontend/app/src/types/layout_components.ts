import type { FleetRoleSlug } from '@/data/fleet-roles/types'
import type { DoctrineVariant } from '@helpers/doctrine_variants'
import type { CapitalClass, CapitalOrder } from '@helpers/doctrine_groups'

export type Locales = 'en'
export type ButtonColors = 'fleet-red' | 'alliance-blue' | 'militia-purple' | 'green' | 'transparent'
export type ButtonSizes = 'sm' | 'lg'
/** Button emphasis: one `primary` per view, `danger` for destructive actions, `tertiary` for text-like actions. */
export type ButtonVariants = 'primary' | 'secondary' | 'tertiary' | 'danger'
/** Desktop widths of a pop-up: 512, 704 and 960px. The only three. */
export type DialogWidths = 'small' | 'medium' | 'large'
export type BadgeColors = 'fleet-red' | 'alliance-blue' | 'militia-purple' | 'green' | 'fleet-yellow'
export type TagColors = 'fleet-red' | 'alliance-blue' | 'militia-purple' | 'green' | 'fleet-yellow' | 'security-status-1' | 'security-status-point-9' | 'security-status-point-8' | 'security-status-point-7' | 'security-status-point-6' | 'security-status-point-5' | 'security-status-point-4' | 'security-status-point-3' | 'security-status-point-2' | 'security-status-point-1' | 'security-status-null'
export type FlexInlineJustify = 'center' | 'flex-start' | 'flex-end' | 'space-around' | 'space-between'

export interface BreadcrumbLinkProps {
    accumulated_path:   string;
    page_title:         string;
}

/** A sibling page in a PageHeading's tab row. */

export interface PageHeadingTab {
    id:         string;
    label:      string;
    href:       string;
    /** Small text after the label, e.g. a count. */
    meta?:      string;
    /** A dot before `meta`: `attention` (something to do) or `live`. */
    flag?:      'attention' | 'live';
    /** Drawn as an icon at the end of the row: the group's settings. */
    icon?:      'cog';
}

export type EvEImageServiceSize = 32 | 64 | 128 | 256 | 512 | 1024
export type ImageSize = 16 | 24 | 32 | 40 | 64 | 128 | 256 | 512 | 1024
export type StructureSlots = 'High Power Slots' | 'Medium Power Slots' | 'Low Power Slots' | 'Rig Slots' | 'Service Slots' | 'Charges'
export type CharacterRaces = 'caldari' | 'minmatar' | 'amarr' | 'gallente' | 'unknown'
export type spaces = '0' | '1px' | '2px' | 'var(--component-block-gap)' | 'var(--space-3xs)' | 'var(--space-2xs)' | 'var(--space-xs)' 
| 'var(--space-s)' | 'var(--space-m)' | 'var(--space-l)' | 'var(--space-xl)' | 'var(--space-2xl)' | 'var(--space-3xl)' 
| 'var(--space-3xs-2xs)' | 'var(--space-2xs-xs)' | 'var(--space-xs-s)' | 'var(--space-s-m)' | 'var(--space-m-l)' 
| 'var(--space-l-xl)' | 'var(--space-xl-2xl)' | 'var(--space-2xl-3xl)' | 'var(--space-s-l)'

export function is_of_structure_slots_type(value: string): value is StructureSlots {
    return [ 'High Power Slots', 'Medium Power Slots', 'Low Power Slots', 'Rig Slots', 'Service Slots', 'Charges' ].includes(value);
}

export interface FittingItem {
    fitting_name:   string;
    fitting_type:   string;
    /** Canonical tags from API (slugs); used for filters and subtitles. */
    tags?:          string[];
    /** Where the fit is listed, and how it is flown: both from its tags. */
    areas?:         string[];
    style?:         string | null;
    ship_type:      string;
    ship_name:      string;
    ship_id:        number;
    id:             number;
    eft_format:     string;
    ship_meta?:     string;
    is_structure?:  boolean;
    /** In a doctrine: the Fleet Roles guide it is under; null for Capitals and Alts. */
    doctrine_role?: FleetRoleSlug | null;
    /** In a doctrine: dread, carrier or FAX, and the one of its class to bring first or next. */
    capital_class?: CapitalClass | null;
    capital_order?: CapitalOrder | null;
    /** In a doctrine: one of the fits academy pilots fly, and whether nobody else does. */
    academy?:       boolean;
    academy_only?:  boolean;
    /** In a doctrine with a Navy variant: the variants it is in. */
    variants?:      DoctrineVariant[];
}

export interface Fit {
    image: string;
    alt:   string;
    name:  string;
    href?: string;
}

export interface Tag {
    name:        string;
    color:       string;
    description: string;
}

export interface ItemListItem {
    image:  string;
    name:   string;
    alt:    string;
}

export interface Fittable {
    name:   string;
    amount: number;
    image:  string;
}

export interface StructureFittable {
    name:   string;
    amount: number;
    image:  string;
    slot:   StructureSlots;
}

export interface FittingGroups {
    name:       string;
    fittables:  Fittable[];
}

export interface Structure {
    timer:          string;
    id:             number;
    type:           string;
    name:           string;
    system:         string;
    region:         string;
    constellation:  string;
    alliance_id:    number;
    alliance:       string;
    fitting?:       string;
}

export interface Pilot {
    name: string;
    id:   number;
}

export type roles = 'pilot' | 'director' | 'administrator'

export interface CorporationListData {
    id:             number;
    name:           string;
    members_count:  number;
    corporation_id: number;
}

export interface AllianceListData {
    id:             number;
    name:           string;
    members_count:  number;
    alliance_id:    number;
}

export interface Alert {
    title:          string;
    content:        string;
    partial?:       string;
    hx?:            HXDialogOptions;
}

export type RequestType = 'get' | 'post' | 'put' | 'patch' | 'delete'

export interface HXDialogOptions {
    method?:    RequestType;
    url?:       string;
    target?:    string;
    swap?:      string;
}

/** One step of the /voice setup bar (VoiceProgress). `x_done` / `x_now` are Alpine expressions. */
export interface VoiceProgressStep {
    label:          string;
    state?:         'done' | 'now' | 'todo';
    x_done?:        string;
    x_now?:         string;
}

export interface PageCoverOptions {
    image:          string;
    image_990:      string;
    video?:         string;
    video_thumb?:   string;
    alt?:           string;
    animated?:      boolean;
    scrollable?:    boolean;
    overlay?:       boolean;
    full_screen?:   boolean;
    /** Deprecated: a cover is as wide as the page. */
    align?:         'right' | 'left',
}

export interface PageYTVideoOptions {
    id:        string;
    title:     string;
    credits?:  VideoWidgetCredits;
}

export interface PageVideoOptions {
    url:        string;
    credits?:   VideoWidgetCredits;
}

export interface ViewportComponents {   
	alert_dialog?:			boolean;
	confirm_dialog?:		boolean;
	modal?:		            boolean;
	personas_finder?:		boolean;
	corporation_finder?:	boolean;
	alliance_finder?:		boolean;
}

export interface CorporationApplications {
    corporation_id:         number;
    corporation_name:       string;
    applications:           ApplicationBasic[];
}

export interface ApplicationBasic {
    id:                     number;
    applied_corporation:    number;
    character_id:           number;
    character_name:         string;
    corporation_id:         number;
    corporation_name:       string;
    status:                 CorporationStatusType;
    /** When the application was made and last changed (decided, for a processed one). */
    created_at?:            string | null;
    updated_at?:            string | null;
}

export interface Application {
    id:                     number;
    applied_corporation:    number;
    character_name:         string;
    corporation_id:         number;
    corporation_name:       string;
    description:            string;
    status:                 CorporationStatusType;
}

export interface ApplicationDetail {
    id:                     number;
    applied_corporation:    number;
    character_id:           number;
    character_name:         string;
    corporation_id:         number;
    corporation_name:       string;
    description:            string;
    created_at:             Date;
    updated_at:             Date;
    status:                 CorporationStatusType;
    alts:                   CharacterBasic[];
    /** Reviewers only (#3539). */
    rejection_reason?:      string | null;
    rejection_note?:        string | null;
}

export interface CorporationMembers {
    corporation_id:     number;
    corporation_name:   string;
    type:               CorporationType;
    members:            CharacterKind[];
    active:             boolean;
}

export interface MainCharacters {
    character_id:       number;
    character_name:     string;
    corporation_id:     number;
    corporation_name:   string;
    registered:         boolean;
    alts:               CharacterKind[];
}

export interface CharacterKind {
    character_id:       number;
    character_name:     string;
    corporation_id?:    number;
    corporation_name?:  string;
    registered:         boolean;
    exempt:             boolean;
    is_main:            boolean;
    main_character?:    CharacterBasic;
}

export type GroupStatus = 'available' | 'requested' | 'confirmed' | 'denied' |'error' | 'unauth'
export type CorporationStatusType = 'available' | 'pending' | 'accepted' | 'rejected' |'error' | 'unauth'
export type CorporationType = 'alliance' | 'associate' | 'militia' | 'public'

export interface CorporationObject {
    corporation_id:         number;
    corporation_name:       string;
    alliance_id:            number | null;
    alliance_name:          string | null,
    active:                 boolean;
    trial?:                 boolean;
    corporation_type:       CorporationType;
    status?:                CorporationStatusType;
    application_updated?:   Date;
    /** A few words under the name on its slide ("Casual PvP"). */
    tagline?:               string;
    introduction?:          string | null;
    biography?:             string | null;
    executor_notes?:        string | null;
    timezones?:             string[] | null;
    /** The regions named in timezones (US, EU, AU), most pilots first. */
    prime_timezones?:       string[];
    requirements?:          string[] | null;
    open_application_corporation_name?: string;
    /** Pilots in the corporation, from ESI; null until it has been fetched. */
    member_count?:          number | null;
    /** When the site first saw it. */
    created_at?:            string | null;
}

export interface CorporationBasic {
    id:     number;
    name:   string;
}

export interface GroupRequestUI {
    request_id:         number;
    approved:           null | boolean;
    character_id:       number;
    character_name:     string;
    corporation_id:     number;
    corporation_name:   string;
    group_id:           number;
    group_name:         string;
    group_image:        string | null;
    description:        string | null;
}

export interface ErrorRefetchParams {
    partial:    string;
    error:      Error;
    delay:      number;
    target?:    string,
}

export interface CharacterBasic {
    character_id:       number;
    character_name:     string;
    corporation?:       CorporationBasic;
}

export type GroupRequestAction = 'accept' | 'deny' | 'transfer'

export type BadgeSize = 'xs' | 'sm' | 'lg'

export interface CorporationBadgeProps {
    id:             number;
    name?:          string;
    size?:          BadgeSize;
    description?:   string;
}

export interface AllianceBadgeProps {
    id:     number;
    name?:  string;
    size?:  BadgeSize;
}

export interface CorporationHistoryItem {
    corporation_id:         number;
    membership_time_text?:  string;
}

export interface SkillsUI {
    skill_name:     string;
    skill_level:    number;
}

export interface SkillsetMissingSkillUI {
    skillsets: Skillset;
    character: CharacterBasic;
}

export interface VideoWidgetCredits {
    character_id?:  number;
    character_name: string;
}

export interface AssetUI {
    id:     number;
    name:   string;
    count:  number;
}

export interface AssetLocationItemUI {
    location_name:  string;
    assets_count:   number;
}

export interface SkillsetsUI {
    character_id:   number;
    character_name: string;
    skillsets:      Skillset[];
}

export interface Skillset {
    name:           string;
    progress:       number;
    missing_skills: MissingSkill[];
}

export interface MissingSkill {
    skill_name:  string;
    skill_level: number;
}

export interface AssetsUI {
    character_id:   number;
    character_name: string;
    locations:      AssetsLocation[];
    location_icons: AssetsLocationIcons[];
}

export interface AssetsLocation {
    location_name:  string;
    assets:         AssetGroup[];
}

export interface AssetsLocationIcons {
    location_name:  string;
    assets:         Asset[];
}

export interface Asset {
    id:     number;
    name:   string;
}

export interface AssetGroup {
    id:     number;
    name:   string;
    count:  number;
}

export interface MemberUI {
    user_id?:           number;
    character_id:       number;
    character_name:     string;
    corporation_id:     number;
    corporation_name:   string;
}

export interface SelectOptions {
    value?:     string | number;
    label:      string;
    image?:     string;
    subtitle?:  string;
}

export interface PageFinderUI {
    slug:           string;
    alt?:           string;
    path:           string;
    icon?:          string;
    description?:   string;
    publish:        boolean;
    /** `false` keeps a path that only redirects out of sitemap.xml. */
    sitemap?:       boolean;
    /** `false` for a page only you can use, or a management page: no share icon beside its title. */
    share?:         boolean;
    permissions?:   Permissions;
}

export interface Permissions {
    group_officer?: boolean;
    team_director?: boolean;
    superuser?:     boolean;
    auth?:          boolean;
    /** Key in src/json/feature_gates.json */
    gate?:          string;
}

export type MetaGroupType = 'Tech I' | 'Tech II' | 'Storyline' | 'Faction' | 'Officer' | 'Deadspace' | 'Tech III'
                            | 'Abyssal' | 'Premium' | 'Limited Time' | 'Structure Faction' | 'Structure Tech II' | 'Structure Tech I'

export type ShipsSlots = 'High Slots' | 'Medium Slots' | 'Low Slots' | 'Rig Slots' | 'Subsystem Slots' | 'Service Slots'
export interface Module {
    id:             number;
    name:           string;
    meta_name:      MetaGroupType;
    module_type:    string;
    slot_name:      string;
    /** Fitted but not running ("/offline" in EFT). */
    offline?:       boolean;
}

export interface ShipFittingCapabilities {
    high_slots?:        number;
    med_slots?:         number;
    low_slots?:         number;
    rig_slots?:         number;
    subsystem_slots?:   number;
    service_slots?:     number;
    pg_output?:         number;
    cpu_output?:        number;
    launchers?:         number;
    turrets?:           number;
}

export interface CargoItem {
    id:         number;
    name:       string;
    amount?:    number;
    /** A fitted module that isn't running ("/offline" in EFT). */
    offline?:   boolean;
}

export interface ShipFitting {
    name:               string;
    ship_name:          string;
    capabilities:       ShipFittingCapabilities;
    low_slots?:         Module[];
    med_slots?:         Module[];
    high_slots?:        Module[];
    rig_slots?:         Module[];
    subsystem_slots?:   Module[];
    service_slots?:     Module[];
    drones?:            CargoItem[];
    cargohold?:         CargoItem[];
}

export type ShipsMetaType = 'Tech I' | 'Tech II' | 'Faction' | 'Tech III'

/** A ship hull a pilot can bring off doctrine. */
export interface ShipHull {
    type_id:    number;
    name:       string;
}

export interface ShipInfo {
    name:    string;
    type:    string;
    race:    string;
    meta:    ShipsMetaType;
    /** An Upwell structure: it takes a fit, but no pilot flies it. */
    is_structure?: boolean;
}

export interface ShipType {
    ship_id:    number;
    type:       string;
}

export interface ShipMeta {
    ship_id:    number;
    meta:       string;
}

export interface Fitting {
    id:             number;
    name:           string;
    ship_id:        number;
    description:    string;
    created_at:     Date;
    updated_at:     Date;
    eft_format:     string;
    latest_version: string;
}

export interface DoctrineType {
    id:                     number;
    name:                   string;
    type:                   DoctrineTypes;
    created_at:             Date;
    updated_at:             Date;
    description:            string;
    primary_fittings:       FittingItem[];
    secondary_fittings:     FittingItem[];
    support_fittings:       FittingItem[];
    utility_fittings:       FittingItem[];
    alts_fittings?:         FittingItem[];
    capitals_fittings:      FittingItem[];
    location_ids:           number[];
    /** Navy and Open (@helpers/doctrine_variants). */
    navy_variant?:          boolean;
    default_variant?:       DoctrineVariant | null;
    staging_variants?:      Doctrine['staging_variants'];
    retired?:               boolean;
}

export interface HeroFittings extends FittingItem {
    contracts_count?:   number;
}

export type FittingGroupKey = 'cargo' | 'minimum_pod' | 'recommended_pod'

export interface FittingGroup {
    key?:       FittingGroupKey;
    name:       string;
    modules:    CargoItem[];
}

export const stagings = [ 'amamake', 'watermellon', 'amarr' ] as const
export type StagingType = typeof stagings[number]

import type { Doctrine, FleetTypes } from '@dtypes/api.minmatar.org'

export interface FleetItem {
    id:                             number;
    type?:                          FleetTypes;
    audience:                       string;
    members_count?:                 number;
    description?:                   string;
    objective?:                     string;
    doctrine_id:                    number;
    start_time:                     Date;
    fleet_commander_id:             number;
    fleet_commander_name:           string;
    /** The FC's other character running the fleet in game; null on the main. */
    fleet_commander_alt_id?:        number | null;
    fleet_commander_alt_name?:      string | null;
    fleet_commander_fleet_count?:   number;
    corporation_id?:                number;
    corporation_name?:                string;
    location?:                      string;
    tracking?:                      Tracking;
    status?:                        TrackingStatus;
    /** When it was cancelled (ISO); null unless it is. */
    cancelled_at?:                  string | null;
    campaign_slug?:                 string | null;
    campaign_name?:                 string | null;
    aar_link?:                      string | null;
    /** The tribe group hosting the fleet; null for alliance fleets. */
    host_group?:                    TribeGroupRefUI | null;
    open_to_alliance?:              boolean;
    on_schedule?:                   boolean;
    /** Whether the fleet tracked its pilots' mining. */
    track_mining?:                  boolean;
}

import type { TrackingStatus } from '@dtypes/api.minmatar.org'

export interface FleetUI {
    id:                     number;
    type:                   FleetTypes;
    description:            string;
    objective:              string;
    start_time:             Date;
    fleet_commander_id:     number;
    fleet_commander_name:   string;
    /** The FC's other character running the fleet in game; null on the main. */
    fleet_commander_alt_id?:    number | null;
    fleet_commander_alt_name?:  string | null;
    location:               string;
    doctrine:               DoctrineType;
    /** The fleet's doctrine id, set even when its doctrine failed to load. */
    doctrine_id?:           number | null;
    /** Navy or Open; null when its doctrine has no Navy variant. */
    doctrine_variant?:      DoctrineVariant | null;
    location_id?:           number | null;
    tracking:               Tracking;
    audience:               string;
    disable_motd:           boolean;
    hide_volunteers:        boolean;
    track_mining?:          boolean;
    status?:                TrackingStatus;
    /** When it was cancelled (ISO); null unless it is. */
    cancelled_at?:          string | null;
    aar_link:               string;
    roam_report_url?:       string;
    /** The #aars forum, where the FC writes the AAR. */
    aar_forum_url?:         string;
    voice_option_id?:       number | null;
    uses_mumble?:           boolean;
    voice_channel_id?:      string | null;
    mumble_open?:           boolean;
    campaign_id?:           number | null;
    campaign_slug?:         string | null;
    campaign_name?:         string | null;
    /** The tribe group hosting the fleet; null for alliance fleets. */
    host_group?:            TribeGroupRefUI | null;
    open_to_alliance?:      boolean;
    on_schedule?:           boolean;
    /** Scheduled by an allied FC for its campaign (docs/campaigns/ally-fleets.md). */
    ally_fleet?:       boolean;
    /** The viewer may copy this fleet to a new date (from the API). */
    can_copy?:              boolean;
    /** The viewer may edit and cancel it (from the API: group and campaign managers too). */
    can_manage?:            boolean;
    /** False for an allied fleet its campaign doesn't cover for SRP. */
    srp_covered?:           boolean;
    /** A private fleet (docs/fleets/private-fleets.md). */
    invite_only?:           boolean;
    declassified_at?:       string | null;
    /** The viewer's invite: "pending", "in" or "out"; null if not invited. */
    my_invite_answer?:      string | null;
    my_invite_wave?:        number | null;
    /** Why the viewer was invited: first_week, more_fleets, pilot, tribe_group, corporation. */
    my_invite_source?:      string | null;
    /** The FC (and on a private fleet, Strategic FCs) see the Invites tab. */
    can_manage_invites?:    boolean;
    /** The private coordination thread, for pilots who are in and managers. */
    discord_thread_url?:    string | null;
}

export interface Tracking {
    id:             number;
    start_time:     Date;
    end_time:       Date | null;
    is_registered:  boolean;
    is_free_move?:  boolean;
    has_motd?:      boolean;
}

export interface FleetCompositionUI {
    ship_type_id:   number;
    ship_type_name: string;
    members:        CharacterBasic[]
}

export interface FleetRadarUI {
    solar_system_id:    number;
    solar_system_name:  string;
    start_type_id:      number;
    jumps:              number;
    members:            CharacterBasic[]
}

export interface NotificationSubscription {
    id:             number;
    subscription:   string;
}

export interface StructureTimerUI {
    id:                 number;
    name:               string;
    state:              string;
    timer:              string;
    system_name:        string;
    alliance_id:        number;
    alliance_name:      string | null;
    corporation_name:   string | null;
    structure_id:       number | null;
    structure_type:     string;
    structure_type_id:  number;
    verified:           boolean;
    /** When the structure has repaired after its timer ends (null from an older backend). */
    repair_ends:        string | null;
}

export type MemberStatus = 'registered' | 'unregistered'

export type DoctrineTypes = typeof doctrine_types[number]

export const doctrine_types = [
    'experimental',
    'non_strategic',
    'strategic',
    'capital',
] as const

export interface SystemCardInfo {
    system_name:            string;
    system_id:              number;
    sun_type_id:            number;
    distance_yl:            number;
    region_name:            string;
    constellation_name:     string;
    security:               number;
    moons_count?:           number;
    progress?:              number;
}

export interface MoonBasic {
    id:         number;
    name:       string;
    system_id?: number;
}

export interface PlanetBasic {
    id:         number;
    name:       string;
    type_id:    number;
}

export interface MoonUI {
    id:                 number;
    name:               string;
    scanned:            boolean;
    monthly_revenue?:   number;
}

export interface PlanetMoonsUI {
    id:         number;
    name:       string;
    type_id:    number;
    scanned:    number;
    moons?:     MoonUI[];
}

/** One item of a ContentFeature: a post, a report or any page the ContentViewer can show. */
export interface ContentFeatureItem {
    kicker:             string;
    title:              string;
    href:               string;
    image:              string;
    /** A smaller image for the up-next row; falls back to `image`. */
    thumb?:             string;
    /** Opens this post in the ContentViewer. */
    post_id?:           number;
}

export interface PostListUI {
    post_id:            number;
    title:              string;
    state:              string;
    slug:               string;
    date_posted:        string;
    user_id:            number;
    author:             CharacterBasic;
    tags:               string[];
    /** The first image in the post body; cards show the author when there is none. */
    image?:             string;
    /** The image's own size in pixels, once the backend has read it. */
    image_width?:       number;
    image_height?:      number;
    /** The tribe group a group post is published as; null or absent for alliance posts. */
    host_group?:        TribeGroupRefUI | null;
    members_only?:      boolean;
}

export interface PostUI {
    post_id:            number;
    state:              string;
    title:              string;
    slug:               string;
    date_posted:        string;
    user_id:            number;
    excerpt:            string;
    content:            string;
    author:             CharacterBasic;
    tags:               string[];
    host_group?:        TribeGroupRefUI | null;
    members_only?:      boolean;
}

export interface CombatLogAnalysis {
    id:                     number;
    logged_events:          number;
    damage_done:            number;
    damage_taken:           number;
    start:                  Date;
    end:                    Date;
    enemies:                Damage[];
    weapons:                Damage[];
    timeline:               string[];
    damage_in:              number[];
    damage_out:             number[];
    reps_out:               number[];
    character_name:         string;
    armor_repaired:         number;
    shield_repaired:        number;
    fitting?:               Fitting;
    fleet_id?:              number;
    max_from?:              CombatLogMaxUI;
    max_to?:                CombatLogMaxUI;
    repairs:                RepairsUI[];
    repairs_modules:        RepairsUI[];
}

import type { RepairTypes } from '@dtypes/api.minmatar.org'

export interface RepairsUI {
    name:               string;
    rep_type:           RepairTypes;
    cycles:             number;
    amount_repaired:    number;
    max_cycle:          number;
    avg_cycle:          number;
    effective_reps:     number;
    item_id:            number;
}

export interface CombatLogMaxUI {
    damage:         number;
    entity:         string;
    weapon:         string;
    outcome:        string;
}

export interface FleetCombatLog {
    id:             number;
    uploaded_at:    Date;
    user_id:        number;
    logger:         CharacterBasic;
    character_name: string;
    system_name:    string;
}

export interface Damage {
    name:           string;
    item_type:      number;
    total_from:     number;
    dps_from:       number;
    volleys_from:   number;
    max_from:       number;
    total_to:       number;
    dps_to:         number;
    volleys_to:     number;
    max_to:         number;
}

import type { SRPStatus, SRPCategory, SrpFitCheck } from '@dtypes/api.minmatar.org'

export interface SRPUI {
    id:                         number;
    fleet_id:                   number;
    combat_log_id:              number;
    not_tracked_in_fleet:       boolean;
    external_killmail_link:     string;
    status:                     SRPStatus;
    character_id:               number;
    character_name:             string;
    primary_character_id:       number;
    primary_character_name:     string;
    ship_type_id:               number;
    ship_name:                  string;
    killmail_id:                number;
    amount:                     number;
    is_corp_ship:               boolean;
    corporation_id:             number;
    corporation_name:           string;
    comments:                   string;
    category:                   SRPCategory;
    ship_type:                  string;
    /** The fleet's start time, so a fleet group can be titled by its date; unset for older backends. */
    fleet_start_time?:          string | null;
    /** Checked when the claim was submitted; null on claims from before December 2026. */
    killmail_time?:             string | null;
    solar_system_name?:         string;
    fit_check?:                 SrpFitCheck | null;
    /** When the SRP team marked it paid, and who did (only they are told). */
    paid_at?:                   string | null;
    paid_by_name?:              string | null;
}

export interface FleetSRPUI {
    fleet_id:   number;
    srps:       SRPUI[];
}

export interface Posts {
    total:      number;
    chunk:      PostListUI[];
}

/** A page on Account > Referrals. */
export interface ReferralLinkStatsUI {
    title:      string;
    /** What it is ("Fit"); left out when the title already is that. */
    type?:      string;
    count:      number;
    target?:    string;
}

export interface FleetTrackingTexts {
    fleet_end_eve_time_text:    string;
    fleet_duration_text:        string;
    fleet_tracking_hint:        string;
}

import type { SummaryCharacter, CharacterErrors } from '@dtypes/api.minmatar.org'

export interface CharacterErrorUI {
    character?:         SummaryCharacter,
    error:              CharacterErrors;
}

export const fleet_roles = ['logi_anchor', 'cyno', 'links'] as const
export type FleetRoles = typeof fleet_roles[number]

export const fleet_roles_subtypes = ['ehp', 'info', 'skirmish'] as const
export type FleetRolesSubtypes = typeof fleet_roles_subtypes[number]

import type { BaseLocation, RootItem, Producer } from '@dtypes/api.minmatar.org'
export interface IndustryOrderUI {
    id:                 number;
    created_at:         string;
    needed_by:          string;
    fulfilled_at:       string | null;
    public_short_code:  string;
    character_id:       number | null;
    character_name:     string;
    location:           BaseLocation | null;
    items:              RootItem[];
    assigned_to:        Producer[];
}

export interface OrderLocation extends BaseLocation {
    orders:     IndustryOrderUI[];
}

import type { FreightContract } from '@dtypes/api.minmatar.org'

export interface FreightContractLocationDestination {
    location_name:  string;
    contracts:      FreightContract[];
}

import type { ColonyEntry } from '@dtypes/api.minmatar.org'

export interface ColonyPlanet {
    planet_id:          number;
    planet_name:        string;
    planet_type:        string;
    planet_type_id:     number;
    colonies:           ColonyEntry[];
}

import type { OrderAssignment } from '@dtypes/api.minmatar.org'

export interface Pages {
    accumulated_path:   string;
    page_title:         string;
    available:          boolean;
    reason?:            string;
}

import type { BuybackAcceptedItem } from '@dtypes/api.minmatar.org'
export interface DisplayItem {
    type_id: number
    name: string
    variants?: { type_id: number; name: string; quantity?: number }[]
    /** How much is in stock, on the Buy tab. */
    quantity?: number
    isk_value?: number | null
    in_demand?: boolean
    /** On the Sell tab: what was ordered that needs it, most ordered first. */
    demand_products?: { type_id: number; name: string; quantity: number; is_ship: boolean }[]
}
// Discord preview: the payload shape the bot sends (fleet ping) and the
// event card Discord shows under an event announcement.
export interface DiscordPreviewButtonUI {
    label:      string;
    url?:       string;
    disabled?:  boolean;
}

export interface DiscordPreviewPayloadUI {
    content?:       string | null;
    embeds?:        {
        title?:         string;
        description?:   string;
        author?:        { name?: string; icon_url?: string };
        footer?:        { text?: string };
    }[];
    components?:    { components?: DiscordPreviewButtonUI[] }[];
}

export interface DiscordPreviewEventUI {
    title:              string;
    when_label:         string;
    where_label:        string;
    recurrence_label?:  string | null;
    cover_url?:         string | null;
    interested_count?:  number;
}

/* Tribe publishing: view models for the shared blocks (not API shapes). */

/** A tribe group as other items refer to it. */
export interface TribeGroupRefUI {
    id:             number;
    code:           string;
    name:           string;
    tribe_id:       number;
    tribe_name:     string;
}

/** A group reference that also carries the crest the page chose for it. */
export interface TribeGroupCrestUI extends TribeGroupRefUI {
    crest_url?:     string;
}

export type TribeVisibility = 'members_only' | 'open'

export interface HostOptionUI {
    value:          string;
    label:          string;
    sub?:           string;
    image_url:      string;
}

export interface PostTileUI {
    id:                     number;
    title:                  string;
    excerpt:                string;
    image_url:              string | null;
    href:                   string;
    author_character_id:    number;
    author_character_name:  string;
    /** ISO date. */
    date:                   string;
    members_only:           boolean;
    /** The post belongs to a pilot and was tagged with this group, rather than published by it. */
    tagged:                 boolean;
}

export type TribeEventWhereKind = 'stage' | 'voice' | 'place'
export type TribeEventStatus = 'scheduled' | 'cancelled' | 'completed'

export interface TribeEventRowUI {
    id:                     number;
    title:                  string;
    cover_url:              string | null;
    /** ISO time; null while the date is not set. */
    starts_at:              string | null;
    ends_at:                string | null;
    where_kind:             TribeEventWhereKind;
    where_label:            string;
    recurrence_label:       string | null;
    status:                 TribeEventStatus;
    interested_count:       number;
    discord_event_url:      string | null;
    edit_href:              string | null;
}

export interface DiscordChannelUI {
    id:             string;
    name:           string;
    type:           'text' | 'voice' | 'stage';
}

/** One pilot row on a battle report side (FleetBattlePilotRow). */
export interface BattlePilotRow {
    character_id:       number;
    name:               string;
    icon_type_id:       number | null;
    ship:               string;
    /** The main hull's killmail, when it was lost. */
    killmail_id:        number | null;
    pod_killmail_id:    number | null;
    pod_title:          string;
    lost:               boolean;
    loss:               string;
    /** "2 hulls" when more than one was lost. */
    loss_note:          string;
    damage:             string;
    share:              string;
    damage_top:         boolean;
    kills:              number;
    kills_top:          boolean;
    corporation_id:     number | null;
    corporation_name:   string;
    alliance_id:        number | null;
    alliance_name:      string;
    /** The other hulls they flew, shown as icons after the ship name. */
    extras:             BattlePilotHull[];
    /** Every hull they flew, in the order they first flew it (FleetBattlePilotRow `reships`). */
    chain:              BattlePilotHull[];
}

/** A hull a pilot flew: its name (and ISK, when lost) is the title. */
export interface BattlePilotHull {
    type_id:            number;
    title:              string;
    lost:               boolean;
    killmail_id:        number | null;
}

// Manage screens kit (components/blocks/manage)

/** A ViewChips filter chip: one value of the list's view param. */
export interface ManageViewChip {
    value:      string;
    label:      string;
    count?:     number;
}

/** A ManageTable column header. */
export interface ManageColumn {
    label:      string;
    /** num: right-aligned numbers; act: a narrow actions column. */
    align?:     'start' | 'num' | 'act';
    /** false hides the column at phone width (≤48rem). Give its cells class "is-wide" too. */
    phone?:     boolean;
    /** The sorted column's direction (aria-sort). */
    sort?:      'ascending' | 'descending';
    /** Visually hidden header text (a checkbox column). */
    hidden?:    boolean;
}

/** The entity an EntityPicker starts with (from the row being edited). */
export interface ManageEntityValue {
    id:         string | number;
    name:       string;
    icon_url?:  string | null;
}

/**
 * What the viewer can do with one chief seat on the Members tab:
 * `appoint`/`change` (the tribe chief or a structure manager), `volunteer`
 * (a member of 30+ days), `waiting` (their offer is in), `locked` (a member
 * short of 30 days), or `none`.
 */
export type TribeChiefSeatAction = 'appoint' | 'change' | 'volunteer' | 'waiting' | 'locked' | 'none'

/** One card in the Members tab's Chiefs section: a chief, or an open seat. */
export interface TribeChiefSeatCard {
    /** Unique in the section, for element ids. */
    key:                string;
    /** The chief's home timezone (USTZ); empty when unknown or the seat is open. */
    label:              string;
    /** Every timezone the chief plays in, home first. */
    timezones:          string[];
    /** Names the chief to swap or remove. */
    user_id:            number | null;
    chief:              { character_id: number; character_name: string } | null;
    action:             TribeChiefSeatAction;
    /** Waiting offers, shown to whoever seats chiefs. */
    offer_count:        number;
    /** ISO date-time a member short of 30 days may volunteer from. */
    volunteer_from:     string | null;
}

/** One numbered step in a structure dialog's step strip (StructureSteps). */
export interface StructureStep {
    label:  string;
    note:   string;
}

/** A "how to get this from EVE" topic shown under a structure or timer dialog step (StructureHowTo). */
export type StructureHowToTopic = 'name' | 'owner' | 'reinforce' | 'fitting' | 'selected_item' | 'timer_owner'

/** One card of a landing page (LandingCards). */
export interface LandingCardData {
    title:      string;
    line:       string;
    href:       string;
    picture:    string;
    /** Dims the picture to match the others: about 0.35 for a bright one, 0.85 for a dark one. */
    brightness: number;
}

/** One line of an in-game contract, in the order EVE asks for it (ContractFields). */
export interface ContractField {
    key:            string;
    label:          string;
    value:          string;
    /** What Copy puts on the clipboard; none for a field you pick, not type. */
    copy?:          string;
    /** Shows this pilot's portrait before the value. */
    character_id?:  number;
}

/** One choice of a FilterSet. */
export interface FilterOption {
    value:      string;
    label:      string;
    count?:     number;
    /** A square of this CSS colour before the label, when the filters are also a chart's key. */
    colour?:    string;
    /** A small picture before the label. */
    icon?:      string;
}

/** Choices under a heading of their own, in a FilterMenu and in the phone's drawer. */
export interface FilterGroup {
    label:          string;
    /** The heading in the drawer, where the menu's own name isn't there to read it with ("Production rigs"). */
    drawer_label?:  string;
    options:        FilterOption[];
}

/** One question a list can be filtered by, over the Alpine state of the page around it. */
export interface FilterSet {
    label:      string;
    /** The Alpine property that holds the pick: a string, or an array with `multiple`. */
    model:      string;
    multiple?:  boolean;
    /** The value that filters nothing. Leave it out when one choice is always on. */
    none?:      string;
    /** The pick the page opens with. */
    picked?:    string | string[];
    options?:   FilterOption[];
    groups?:    FilterGroup[];
    /** An Alpine object of live numbers by value. In a menu, a choice whose number is 0 is left out. */
    counts?:    string;
    /** What its menu says with nothing picked, when that isn't `label` ("All locations"). */
    menu_label?: string;
    /** Too many choices for the drawer's boxes: a native menu there. */
    drawer_select?: boolean;
    /** Alpine to run after a pick. */
    change?:    string;
}
