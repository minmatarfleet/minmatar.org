import { eve_day, eve_day_short, eve_time_text } from '@helpers/date'
import manage_screens from '@json/manage_screens.json'
import type { ManageQueue, ManageSummary } from '@dtypes/api.minmatar.org'
import { can, feature_allows, legacy_superuser, type GateContext, type GateKey } from '@helpers/gates'

/**
 * Admin's registry (src/json/manage_screens.json): every settings screen
 * with its area (`group`), route and the gate its page opens with, plus the
 * queues Admin counts. The backend decides access from its copy
 * (backend/manage_hub/screens.py); its tests fail when the two drift.
 */

export type ManageGroupKey = 
    | 'corporations' | 'tribes' | 'fleets' | 'ships' | 'market'
    | 'industry' | 'learning' | 'content' | 'pilots' | 'site'
export type ManageScreenKey =
    | 'task_rules' | 'weekly_dm'
    | 'campaigns' | 'payout_codes' | 'npsi_feeds' | 'structure_timers'
    | 'market_hubs' | 'buyback' | 'freight_routes' | 'lp_desk'
    | 'help_tickets' | 'post_tags' | 'reddit' | 'creators'
    | 'guides' | 'certificates' | 'onboarding' | 'skillsets' | 'mentors'
    | 'doctrines' | 'srp_amounts'
    | 'tribes' | 'surveys' | 'esi_health' | 'media'
    | 'affiliation_types' | 'industry_settings' | 'assistants' | 'discord_servers'
export type ManageQueueKey = 'doctrine_changes' | 'reddit_posts' | 'payout_codes' | 'npsi_feeds'

export interface ManageScreenDefinition {
    key:    ManageScreenKey;
    group:  ManageGroupKey;
    path:   string;
    /** The site gate the page opens with. */
    gate?:  GateKey;
    /** Or the backend check the page asks the API for. */
    check?: 'lp_desk' | 'assistants' | 'discord_servers';
}

export interface ManageQueueDefinition {
    key:    ManageQueueKey;
    screen: ManageScreenKey;
    tone?:  'warn';
}

export const MANAGE_GROUPS = manage_screens.groups as ManageGroupKey[]
export const MANAGE_SCREENS = manage_screens.screens as ManageScreenDefinition[]
export const MANAGE_QUEUES = manage_screens.queues as ManageQueueDefinition[]

export function manage_screen(key: string): ManageScreenDefinition | undefined {
    return MANAGE_SCREENS.find((screen) => screen.key === key)
}

/**
 * What the API checks behind a page without a site gate: the LP desk's feature
 * (industry/endpoints/loyalty/auth_helpers.py), and superusers only for
 * Assistants (manage_hub/assistants_router.py) and Discord servers
 * (manage_hub/discord_servers_router.py).
 */
const CHECKS: Record<NonNullable<ManageScreenDefinition['check']>, (gates: GateContext) => boolean> = {
    lp_desk: (gates) => gates.features.includes('industry.loyalty.manage'),
    assistants: legacy_superuser,
    discord_servers: legacy_superuser,
}

/**
 * The screens the user can open, in registry order. Decided from the gates
 * the page already loaded, so the sidebar can ask on every page without an
 * API call. Each page still checks its own gate.
 */
export function reachable_manage_screens(gates: GateContext): ManageScreenDefinition[] {
    if (!gates.user_id) return []

    return MANAGE_SCREENS.filter((screen) => {
        if (screen.check)
            return CHECKS[screen.check](gates)
        // Custom gate (helpers/doctrine_editor.ts): superuser or the feature.
        if (screen.gate === 'fittings.doctrine.edit')
            return (gates.gate_source !== 'features' && legacy_superuser(gates))
                || feature_allows(gates, screen.gate)
        return screen.gate ? can(gates, screen.gate) : false
    })
}

/** The id of a SettingsSection's summary span, for SectionSummary's hx-swap-oob. */
export function section_summary_id(section_id: string): string {
    return `${section_id}-summary`
}

/** Queues with something waiting, in registry order. */
export function waiting_queues(summary: ManageSummary | null): ManageQueue[] {
    return (summary?.queues ?? []).filter((queue) => queue.count > 0)
}

/** "3 h", "1 d": how long ago, in the largest whole unit (minutes up to an hour). */
export function age_parts(iso: string | null | undefined, now: Date = new Date()): { value: number, unit: 'minutes' | 'hours' | 'days' } | null {
    if (!iso) return null
    const ms = now.getTime() - new Date(iso).getTime()
    if (Number.isNaN(ms)) return null
    const minutes = Math.max(0, Math.floor(ms / 60_000))
    if (minutes < 60) return { value: Math.max(1, minutes), unit: 'minutes' }
    const hours = Math.floor(minutes / 60)
    if (hours < 24) return { value: hours, unit: 'hours' }
    return { value: Math.floor(hours / 24), unit: 'days' }
}

/** "19:00 EVE" when today, "Sat 31 Oct" otherwise. */
export const eve_short_time = (iso: string | null | undefined, lang: string, now: Date = new Date()): string =>
    !iso || Number.isNaN(new Date(iso).getTime()) ? '' :
    eve_day(iso) === eve_day(now) ? eve_time_text(iso) : eve_day_short(lang, iso, now)
