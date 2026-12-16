/** Shared by the campaign battle card and the Battles tab. */
import { t_key } from '@helpers/i18n'
import type { CampaignBattle, CampaignBattleDay } from '@dtypes/api.minmatar.org'
import type { CampaignBattleFilters } from '@helpers/api.minmatar.org/campaigns'

type Translate = (key: any) => string

/** Where a battle's name links: its report, else br.evetools' related page. */
export function battle_href(battle: CampaignBattle): string {
    return battle.report_url || battle.brtools_url || ''
}

/** A battle over several systems links br.evetools once per system; one system keeps the single link. */
export function brtools_system_links(battle: CampaignBattle): CampaignBattle['brtools_links'] {
    return (battle.brtools_links ?? []).length > 1 ? battle.brtools_links : []
}

/** "+2 systems" for a battle over several systems, else "". */
export function more_systems_text(battle: CampaignBattle, t: Translate): string {
    const count = battle.other_system_names.length
    if (count === 0) return ''
    return (count === 1 ? t('campaigns.battles.more_system') : t('campaigns.battles.more_systems'))
        .replace('~COUNT', String(count))
}

/** What an added report still waits for, or "" once it counts. */
export function battle_report_status_text(battle: CampaignBattle, t: Translate): string {
    if (battle.source !== 'report') return ''
    switch (battle.report_status) {
        case 'pending': return t('campaigns.battles.status_pending')
        case 'needs_link': return t('campaigns.battles.status_needs_link')
        case 'unavailable': return t('campaigns.battles.status_unavailable')
        case 'failed': return t('campaigns.battles.status_failed')
        default: return ''
    }
}

/**
 * The Alpine call that asks before taking a report off, then posts
 * `op=remove_report` to the Battles partial and swaps it back. The dialog
 * shows the target as text, so the system name needs no escaping.
 */
export function remove_report_dialog_call(battle: CampaignBattle, t: Translate, partial_url: string, target: string): string {
    const name = battle.solar_system_name || t('campaigns.battles.report')
    const url = `${partial_url}&op=remove_report&battle_id=${battle.id}`
    return `show_destructive_confirm(${JSON.stringify({
        action_label: t('campaigns.battles.remove_title'),
        target: t('campaigns.battles.remove_target').replace('~NAME', name),
        consequence: t('campaigns.battles.remove_confirm'),
        cancel_label: t('campaigns.battles.keep_report'),
        hx: { method: 'post', url, target, swap: 'outerHTML' },
    })})`
}

// --- The Battles tab redesign ----------------------------------------------


/** Default (cards and full rows), Compact (one line a battle), Advanced (sidebar and day strip). */
export type BattleView = 'default' | 'compact' | 'advanced'
export const BATTLE_VIEWS: BattleView[] = ['default', 'compact', 'advanced']

const SHOWS = ['ours', 'third_party', 'all'] as const
const SIZES = ['all', 'medium', 'large', 'huge'] as const
const SORTS = ['newest', 'isk', 'pilots'] as const

/** The query keys the Battles tab keeps in the page URL. */
export const BATTLE_QUERY_KEYS = ['view', 'show', 'size', 'with_alliance', 'system', 'day', 'npsi', 'report', 'multi_system', 'sort']

function one_of<T extends string>(value: string | null, allowed: readonly T[], fallback: T): T {
    return (allowed as readonly string[]).includes(value ?? '') ? value as T : fallback
}

/** The view a URL asks for; Default when it names none we know. */
export function battle_view(params: URLSearchParams): BattleView {
    return one_of(params.get('view'), BATTLE_VIEWS, 'default')
}

/** The filters a URL asks for, unknown values dropped. */
export function battle_filters_from(params: URLSearchParams): CampaignBattleFilters {
    const day = params.get('day') ?? ''
    const system = parseInt(params.get('system') ?? '')
    return {
        show: one_of(params.get('show'), SHOWS, 'ours'),
        size: one_of(params.get('size'), SIZES, 'all'),
        with_alliance: params.getAll('with_alliance').map((value) => parseInt(value)).filter((value) => value > 0),
        system: system > 0 ? system : null,
        day: /^\d{4}-\d{2}-\d{2}$/.test(day) ? day : null,
        npsi: params.get('npsi') === 'true',
        report: params.get('report') === 'true',
        multi_system: params.get('multi_system') === 'true',
        sort: one_of(params.get('sort'), SORTS, 'newest'),
    }
}

/** Any filter narrowing the list beyond its defaults (the sort doesn't). */
export function has_filters(filters: CampaignBattleFilters): boolean {
    return (filters.show ?? 'ours') !== 'ours' || (filters.size ?? 'all') !== 'all'
        || (filters.with_alliance ?? []).length > 0 || Boolean(filters.system) || Boolean(filters.day)
        || Boolean(filters.npsi) || Boolean(filters.report) || Boolean(filters.multi_system)
}

/** `filters` with one alliance added, or taken off when it is already there. */
export function toggle_alliance(filters: CampaignBattleFilters, alliance_id: number): CampaignBattleFilters {
    const current = filters.with_alliance ?? []
    return {
        ...filters,
        with_alliance: current.includes(alliance_id)
            ? current.filter((value) => value !== alliance_id)
            : [...current, alliance_id],
    }
}

/** The EVE (UTC) date of a moment, YYYY-MM-DD. */
export function eve_day(iso: string | null | undefined): string {
    if (!iso) return ''
    const date = new Date(iso)
    return Number.isNaN(date.getTime()) ? '' : date.toISOString().slice(0, 10)
}

/** The EVE time of a moment, HH:MM. */
export function eve_time(iso: string | null | undefined): string {
    if (!iso) return '–'
    const date = new Date(iso)
    return Number.isNaN(date.getTime()) ? '–' : date.toISOString().slice(11, 16)
}

/** "SUN 13 DEC" for a day heading, in EVE time. */
export function day_heading(lang: string, day: string): string {
    const date = new Date(`${day}T00:00:00Z`)
    const part = (options: Intl.DateTimeFormatOptions) => date.toLocaleDateString(lang, { ...options, timeZone: 'UTC' })
    return `${part({ weekday: 'short' })} ${part({ day: 'numeric' })} ${part({ month: 'short' })}`
}

export interface BattleDaySummary {
    battles:                number;
    isk_ours:               number;
    third_party_battles:    number;
    isk_third_party:        number;
}

export interface BattleSection {
    /** An EVE date, or "undisclosed" for the battles before the campaign's start. */
    key:        string;
    /** False when an earlier page already printed this section's heading. */
    heading:    boolean;
    summary:    BattleDaySummary;
    battles:    CampaignBattle[];
}

export const UNDISCLOSED = 'undisclosed'

function section_key(battle: CampaignBattle): string {
    return battle.undisclosed_phase ? UNDISCLOSED : eve_day(battle.started_at)
}

function empty_summary(): BattleDaySummary {
    return { battles: 0, isk_ours: 0, third_party_battles: 0, isk_third_party: 0 }
}

/**
 * The list grouped by EVE day, newest first, as the Battles tab shows it:
 * each day with its totals (from the stats, so a page holding half a day
 * still shows the whole day's), the days with only third parties' battles
 * between them, and the battles before the campaign's start last, under
 * "Undisclosed phase".
 *
 * `undisclosed` is the Undisclosed phase's totals from the stats.
 *
 * Paging: `previous` is the last section the page before printed, so a day
 * split across two pages gets one heading; `first` and `last` say whether
 * this page starts or ends the list, which places the third-party-only days
 * newer than the first battle and older than the last.
 */
export function battle_sections(
    battles: CampaignBattle[],
    days: CampaignBattleDay[],
    { previous = '', first = true, last = true, undisclosed = null }: {
        previous?: string,
        first?: boolean,
        last?: boolean,
        undisclosed?: { battles: number, isk_ours: number } | null,
    } = {},
): BattleSection[] {
    const by_day = new Map(days.map((day) => [day.day, day]))
    const summary_of = (key: string): BattleDaySummary => {
        if (key === UNDISCLOSED) {
            // The whole phase's totals from the stats; this page's battles
            // only when the stats don't have them.
            if (undisclosed) return { ...empty_summary(), ...undisclosed }
            const found = battles.filter((battle) => battle.undisclosed_phase)
            return { ...empty_summary(), battles: found.length, isk_ours: found.reduce((sum, battle) => sum + battle.isk_ours, 0) }
        }
        const day = by_day.get(key)
        return day ? {
            battles: day.battles,
            isk_ours: day.isk_ours,
            third_party_battles: day.third_party_battles,
            isk_third_party: day.isk_third_party,
        } : empty_summary()
    }
    const lonely = days
        .filter((day) => day.battles === 0 && day.third_party_battles > 0)
        .map((day) => day.day)
        .sort()
        .reverse()

    const sections: BattleSection[] = []
    const add_lonely = (newer_than: string, older_than: string) => {
        for (const day of lonely) {
            if ((!newer_than || day < newer_than) && (!older_than || day > older_than))
                sections.push({ key: day, heading: true, summary: summary_of(day), battles: [] })
        }
    }

    let current = previous
    for (const battle of battles) {
        const key = section_key(battle)
        if (key !== current || sections.length === 0) {
            if (key === current) {
                // This page goes on with the day the page before ended on.
            } else if (key !== UNDISCLOSED) {
                const newer = current && current !== UNDISCLOSED ? current : ''
                if (newer || first) add_lonely(newer, key)
            } else if (current && current !== UNDISCLOSED) {
                add_lonely(current, '')
            }
            sections.push({ key, heading: key !== previous, summary: summary_of(key), battles: [] })
            current = key
        }
        sections[sections.length - 1].battles.push(battle)
    }
    if (last && current !== UNDISCLOSED) {
        if (current) add_lonely(current, '')
        else if (first) add_lonely('', '')
    }
    return sections
}

/** "outnumbered 2.7×", "outnumbering 5.2×" or "even": our side against theirs. */
export function pilot_odds(battle: CampaignBattle): { key: 'outnumbered' | 'outnumbering' | 'even', factor: number } {
    const ours = battle.our_pilot_count
    const theirs = battle.their_pilot_count
    if (!ours || !theirs) return { key: 'even', factor: 1 }
    if (theirs >= ours * 1.5) return { key: 'outnumbered', factor: Math.round((theirs / ours) * 10) / 10 }
    if (ours >= theirs * 1.5) return { key: 'outnumbering', factor: Math.round((ours / theirs) * 10) / 10 }
    return { key: 'even', factor: 1 }
}

/** Our share of the two sides' pilots, 0–100, for the blue and red bar. */
export function our_share(battle: CampaignBattle): number {
    const total = battle.our_pilot_count + battle.their_pilot_count
    return total ? Math.round((battle.our_pilot_count / total) * 100) : 50
}

export type BattleTag = 'not_us' | 'undisclosed' | 'mixed' | 'near' | 'npsi' | 'sides_unknown'

/** A battle's tags, in the order the tab shows them. */
export function battle_tags(battle: CampaignBattle): BattleTag[] {
    const tags: BattleTag[] = []
    if (battle.third_party) tags.push('not_us')
    if (battle.undisclosed_phase) tags.push('undisclosed')
    if (battle.mixed_sides && !battle.third_party) tags.push('mixed')
    if (battle.third_party && battle.near_battle) tags.push('near')
    if (battle.npsi && !battle.third_party) tags.push('npsi')
    if (!battle.sides_known && battle.source === 'report') tags.push('sides_unknown')
    return tags
}

/** A major battle: ISK we destroyed in the large tier or above. */
export function is_major(battle: CampaignBattle): boolean {
    return battle.size === 'large' || battle.size === 'huge'
}

/**
 * How full a battle's ISK bar is, 0–100: on a log scale from 100M to the
 * largest battle shown, so a 1B fight still reads beside a 100B one.
 */
export function isk_bar(isk: number, largest: number): number {
    const floor = 100_000_000
    if (isk <= 0 || largest <= 0) return 0
    if (largest <= floor) return Math.min(100, Math.round((isk / largest) * 100))
    const share = Math.log10(Math.max(isk, floor) / floor) / Math.log10(largest / floor)
    return Math.max(4, Math.min(100, Math.round(share * 100)))
}

export interface BrLink {
    system_name:    string;
    hour:           string;
    url:            string;
}

/** Every br.evetools link of a battle: each system, each hour it reached, in the order fighting reached them. */
export function br_links(battle: CampaignBattle): BrLink[] {
    const links: BrLink[] = []
    for (const system of battle.systems ?? []) {
        const hours = system.links?.length ? system.links : (system.brtools_url ? [{ hour: system.started_at ?? '', url: system.brtools_url }] : [])
        for (const link of hours)
            links.push({ system_name: system.solar_system_name, hour: link.hour, url: link.url })
    }
    if (links.length === 0 && battle.brtools_url)
        links.push({ system_name: battle.solar_system_name, hour: battle.started_at ?? '', url: battle.brtools_url })
    return links
}

/** "Next to our fight at 18:37" for a third party's battle beside ours, else "". */
export function near_text(battle: CampaignBattle, t: Translate): string {
    if (!battle.third_party || !battle.near_battle) return ''
    return t('campaigns.battles.near_line').replace('~TIME', eve_time(battle.near_battle.started_at))
}

/** One line a screen reader reads for a battle's header: where, sides, ISK and tags. */
export function battle_summary(battle: CampaignBattle, t: Translate, format: (isk: number) => string): string {
    const systems = [battle.solar_system_name, ...battle.other_system_names].filter(Boolean).join(', ')
    const sides = battle.sides_known
        ? t('campaigns.battles.sides_versus').replace('~OURS', String(battle.our_pilot_count)).replace('~THEIRS', String(battle.their_pilot_count))
        : t('campaigns.battles.sides_unknown')
    const tags = battle_tags(battle).map((tag) => t(t_key('campaigns.battles.tag.', tag)))
    return [systems, sides, `${format(battle.isk_ours)} ${t('campaigns.battles.we_destroyed')}`, ...tags].join(' · ')
}
