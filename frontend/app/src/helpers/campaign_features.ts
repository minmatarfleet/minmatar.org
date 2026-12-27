/** Which parts of a campaign page show: the feature switches and the tabs they give. */
import type { CampaignDetail, CampaignFeatures, CampaignKind, CampaignStructure } from '@dtypes/api.minmatar.org'

/** In the order the Settings tab lists them (backend `CAMPAIGN_FEATURES`). */
export const CAMPAIGN_FEATURES = [
    'weekly_progress',
    'structures',
    'timers',
    'theater',
    'fleets',
    'destruction',
    'pilots',
] as const

export type CampaignFeature = typeof CAMPAIGN_FEATURES[number]

export type CampaignTab =
    | 'overview'
    | 'structures'
    | 'timers'
    | 'systems'
    | 'fleets'
    | 'people'
    | 'battles'
    | 'activity'
    | 'pilots'
    | 'discord'
    | 'roles'
    | 'settings'

export interface CampaignTabsOptions {
    kind:           CampaignKind;
    features:       CampaignFeatures;
    /** Systems or areas are attached: a strategic campaign shows Theater only then. */
    has_systems:    boolean;
    can_manage:     boolean;
    /** Before the start nothing is counted yet: no Battles, Activity, Pilots or You. */
    before_start?:  boolean;
    /** The coordinator view (an invite or a campaign role): the parts shared with them, added to their base tabs. */
    coordinator_scopes?: string[] | null;
    /**
     * In the coordinator view, reads the campaign as a member does (the campaigns
     * feature, or its Ally side) and it is disclosed: their base is the member
     * tabs. Otherwise their base is what the public sees.
     */
    reads_as_member?: boolean;
    /** A holder of a campaign role who is not a manager: the Roles tab (managers find Roles under Settings). */
    has_roles?:     boolean;
    /** Links their own Discord server (Coordinator, IT, invited coordinator): the Discord tab. */
    can_link_discord?: boolean;
    /** Outside the alliance and the campaign (signed out included): Overview and Battles only. */
    is_public?:     boolean;
}

/** Every tab in the order a campaign shows them. */
const TAB_ORDER: CampaignTab[] = [
    'overview', 'structures', 'timers', 'systems', 'fleets', 'people', 'battles',
    'activity', 'pilots', 'roles', 'discord', 'settings',
]

/** What everyone sees, signed out included: Overview, and Battles once the campaign has them. */
function public_tabs(features: CampaignFeatures, before_start: boolean): CampaignTab[] {
    return features.destruction && !before_start ? ['overview', 'battles'] : ['overview']
}

/** The tabs a member (or ally) reads the campaign with. */
function member_tabs({ kind, features, has_systems, can_manage, before_start = false, has_roles = false }: CampaignTabsOptions): CampaignTab[] {
    const is_strategic = kind === 'strategic'
    const tabs: CampaignTab[] = ['overview']
    if (features.structures) tabs.push('structures')
    if (features.timers) tabs.push('timers')
    if (features.theater && (has_systems || !is_strategic)) tabs.push('systems')
    if (features.fleets) tabs.push('fleets')
    // Diplomats for everyone; the API adds coordinators and FCs for members.
    tabs.push('people')
    if (!before_start) {
        if (features.destruction) tabs.push('battles')
        if (!(features.destruction && is_strategic)) tabs.push('activity')
        if (features.pilots) tabs.push('pilots')
    }
    if (has_roles && !can_manage) tabs.push('roles')
    if (can_manage) tabs.push('settings')
    return tabs
}

/**
 * The tabs a campaign shows, in order. Every viewer starts from a base:
 * the public sees Overview and Battles; members and allies see the member
 * tabs, where each switch shows or hides its tab, Activity (the kill feed)
 * gives way to Battles on a strategic campaign, and the `destruction`
 * switch gives Battles. A role or an invite (the coordinator view) only
 * adds to that base: the Structures, Timers and Fleets shared with them,
 * Roles and their Discord. Managers add Settings.
 */
export function campaign_tabs(options: CampaignTabsOptions): CampaignTab[] {
    const { features, before_start = false, coordinator_scopes = null, reads_as_member = false, has_roles = false, can_link_discord = false, is_public = false } = options
    if (is_public) return public_tabs(features, before_start)
    if (!coordinator_scopes) return member_tabs(options)

    const tabs = new Set<CampaignTab>(reads_as_member ? member_tabs(options) : public_tabs(features, before_start))
    if (features.structures && coordinator_scopes.includes('structures')) tabs.add('structures')
    if (features.timers && coordinator_scopes.includes('timers')) tabs.add('timers')
    if (features.fleets && coordinator_scopes.includes('fleets')) tabs.add('fleets')
    if (has_roles) tabs.add('roles')
    if (can_link_discord) tabs.add('discord')
    return TAB_ORDER.filter((tab) => tabs.has(tab))
}

/** Hashes that open a tab of a campaign's page and one thing in it, e.g. `#timer-12`. */
export const CAMPAIGN_HASH_ALIASES = { 'campaign-system-': 'systems', 'battles-': 'battles', 'timer-': 'timers' }

/** The tabs of a campaign's page, as this viewer sees them. */
export function campaign_page_tabs(
    campaign: CampaignDetail,
    { can_manage, before_start = false, can_view_campaigns = false }: { can_manage: boolean; before_start?: boolean; can_view_campaigns?: boolean },
): CampaignTab[] {
    return campaign_tabs({
        kind: campaign.kind || 'strategic',
        features: campaign.features,
        has_systems: campaign.systems.length > 0 || (campaign.areas ?? []).length > 0,
        can_manage,
        before_start,
        coordinator_scopes: campaign.viewer_role === 'coordinator' ? campaign.coordinator_scopes : null,
        reads_as_member: (can_view_campaigns || campaign.viewer_ally === true) && !campaign.undisclosed,
        has_roles: (campaign.viewer_roles ?? []).length > 0,
        can_link_discord: (campaign.can_edit ?? []).includes('discord'),
        /** Outside the alliance and the campaign: the API sends only what Overview and Battles show. */
        is_public: campaign.redacted && !campaign.undisclosed,
    })
}

/**
 * A strategic campaign without weekly progress has only its destruction
 * totals for the hero above the tabs; they sit under the Overview's briefing
 * instead, and the hero is not shown.
 */
export function totals_in_overview(campaign: { kind: string; features?: Partial<CampaignFeatures> | null }): boolean {
    return campaign.kind === 'strategic' && !(campaign.features?.weekly_progress ?? true)
}

/** How many switches are on. */
export function features_on(features: CampaignFeatures): number {
    return CAMPAIGN_FEATURES.filter((feature) => features[feature]).length
}

const STATUS_ORDER: Record<string, number> = { reinforced: 0, anchored: 1, unanchored: 2, destroyed: 3 }

/** Reinforced first by next timer, then anchored, destroyed last (newest kill first). */
export function sort_campaign_structures(structures: CampaignStructure[]): CampaignStructure[] {
    const at = (iso: string | null) => (iso ? new Date(iso).getTime() : Number.POSITIVE_INFINITY)
    return [...structures].sort((a, b) =>
        (STATUS_ORDER[a.status] ?? 2) - (STATUS_ORDER[b.status] ?? 2)
        || (a.status === 'destroyed' ? at(b.destroyed_at) - at(a.destroyed_at) : at(a.timer_at) - at(b.timer_at))
        || a.name.localeCompare(b.name))
}
