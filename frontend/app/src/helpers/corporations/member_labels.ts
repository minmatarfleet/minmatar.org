import type { i18n } from '@helpers/i18n'
import { readd_label } from '@helpers/esi_health'
import { SHORT_AMOUNT, format_compact, format_isk } from '@helpers/numbers'
import { format_standing } from '@helpers/standings'
import {
    corporation_member_attention,
    corporation_member_characters,
    corporation_member_lowest_standing,
    corporation_member_primary,
    days_since,
    tenure_parts,
} from '@helpers/corporations/detail'
import type { CorporationMemberRow, MemberAttentionGroup, MemberSortMetric } from '@helpers/corporations/detail'

type Translate = ReturnType<typeof i18n>['t']

export interface MemberFigure {
    text:   string
    sub?:   string
    /** `stale` is muted (nothing lately), `warn` needs someone to act. */
    tone?:  'stale' | 'warn'
}

export interface MemberNote {
    text:   string
    tone:   'good' | 'warn' | 'muted'
}

const NOTHING = '—'
const STALE_DAYS = 14

/** The words of the corporation Members tab, shared by its list, Needs attention and the opened pilot. */
export function member_labels(t: Translate, now: Date = new Date()) {
    function status(code: string | null): string {
        switch (code) {
            case 'active': return t('corporations.detail.status_active')
            case 'trial': return t('corporations.detail.status_trial')
            case 'on_leave': return t('corporations.detail.status_on_leave')
            case 'alumni': return t('corporations.detail.status_alumni')
            default: return t('corporations.detail.status_none')
        }
    }

    function sort(metric: MemberSortMetric): string {
        switch (metric) {
            case 'fleets': return t('corporations.members.sort_fleets')
            case 'kills': return t('corporations.members.sort_kills')
            case 'voice': return t('corporations.members.sort_voice')
            case 'timezone': return t('corporations.members.sort_timezone')
            case 'name': return t('corporations.members.sort_name')
            case 'status': return t('corporations.members.sort_status')
            case 'joined': return t('corporations.members.sort_joined')
            case 'last': return t('corporations.members.sort_last')
            case 'mined': return t('corporations.members.sort_mined')
            case 'buyback': return t('corporations.members.sort_buyback')
            case 'last_mined': return t('corporations.members.sort_last_mined')
            case 'mining_fleets': return t('corporations.members.sort_mining_fleets')
            case 'last_active': return t('corporations.members.sort_last_active')
            default: {
                const unexpected: never = metric
                return unexpected
            }
        }
    }

    /** What High to low means for a sort: dates run from the newest, names from A. */
    function directions(metric: MemberSortMetric): { desc: string, asc: string } {
        switch (metric) {
            case 'name':
                return { asc: t('corporations.members.dir_a_to_z'), desc: t('corporations.members.dir_z_to_a') }
            case 'status':
                return { asc: t('corporations.members.dir_trials_first'), desc: t('corporations.members.dir_trials_last') }
            case 'timezone':
                return { asc: t('corporations.members.dir_us_to_au'), desc: t('corporations.members.dir_au_to_us') }
            case 'joined':
                return { desc: t('corporations.members.dir_longest'), asc: t('corporations.members.dir_shortest') }
            case 'last':
            case 'last_mined':
            case 'last_active':
                return { desc: t('corporations.members.dir_newest'), asc: t('corporations.members.dir_oldest') }
            default:
                return { desc: t('corporations.members.dir_high'), asc: t('corporations.members.dir_low') }
        }
    }

    function column(metric: MemberSortMetric): string {
        switch (metric) {
            case 'fleets': return t('corporations.members.fleets_90')
            case 'mined': return t('corporations.members.mined_90')
            case 'last': return t('corporations.members.last_fleet')
            case 'kills': return t('corporations.members.kills')
            case 'voice': return t('corporations.members.voice')
            case 'status': return t('corporations.members.status')
            case 'joined': return t('corporations.members.in_corp')
            case 'timezone': return t('corporations.detail.timezone')
            case 'buyback': return t('corporations.members.buyback')
            case 'last_mined': return t('corporations.members.last_mined')
            case 'mining_fleets': return t('corporations.members.mining_fleets')
            case 'last_active': return t('corporations.members.last_active')
            case 'name': return t('corporations.members.pilot')
            default: {
                const unexpected: never = metric
                return unexpected
            }
        }
    }

    function tenure(iso: string | null): string {
        const parts = tenure_parts(iso, now)
        if (!parts)
            return NOTHING
        const { years, months, days } = parts
        return [
            years > 0 && t('corporations.members.tenure_y').replace('~N', String(years)),
            months > 0 && t('corporations.members.tenure_mo').replace('~N', String(months)),
            (days > 0 || (years === 0 && months === 0)) && t('corporations.members.tenure_d').replace('~N', String(days)),
        ].filter(Boolean).join(' ')
    }

    function days_ago(days: number): string {
        if (days === 0)
            return t('corporations.members.today')
        if (days === 1)
            return t('corporations.members.yesterday')
        return t('corporations.members.days_ago').replace('~COUNT', String(days))
    }

    function last(iso: string | null): MemberFigure {
        const days = days_since(iso, now)
        if (days === null || days > 90)
            return { text: t('corporations.members.not_in_90'), tone: 'stale' }
        return { text: days_ago(days), tone: days > STALE_DAYS ? 'stale' : undefined }
    }

    function contracts(count: number): string {
        return t(count === 1 ? 'corporations.members.contracts_one' : 'corporations.members.contracts').replace('~COUNT', String(count))
    }

    /** One figure of a pilot, as the list and the opened pilot write it. Figures that are null aren't known (yet), so "—", never 0. */
    function figure(row: CorporationMemberRow, metric: MemberSortMetric): MemberFigure {
        switch (metric) {
            case 'fleets': return { text: row.fleets_90d.toLocaleString('en') }
            case 'kills': return { text: row.kills_90d.toLocaleString('en') }
            case 'voice': return { text: row.linked ? t('corporations.members.hours').replace('~N', Math.round(row.voice_hours_90d).toLocaleString('en')) : NOTHING }
            case 'status': return { text: status(row.community_status) }
            case 'joined': return { text: tenure(row.corp_joined_at) }
            case 'timezone': return { text: row.timezone?.brackets?.join(' ') || NOTHING }
            case 'last': return last(row.last_fleet_at)
            case 'last_active': return last(row.last_active_at)
            case 'mined': return { text: row.mined_m3_90d === null ? NOTHING : t('corporations.members.m3').replace('~M3', format_compact(row.mined_m3_90d, SHORT_AMOUNT)) }
            case 'last_mined':
                if (row.linked && !row.mining_scope)
                    return { text: t('corporations.members.no_mining_access'), tone: 'warn' }
                return row.mining_days_90d === null && !row.last_mined_at ? { text: NOTHING } : last(row.last_mined_at)
            case 'mining_fleets': return { text: String(row.mining_fleets_90d ?? NOTHING) }
            case 'buyback': {
                if (row.buyback_isk_90d === null)
                    return { text: NOTHING }
                const count = row.buyback_contracts_90d ?? 0
                return {
                    text: row.buyback_isk_90d > 0 ? format_isk(row.buyback_isk_90d) : '0',
                    sub: count > 0 ? contracts(count) : undefined,
                }
            }
            case 'name': return { text: corporation_member_primary(row).character_name }
            default: {
                const unexpected: never = metric
                return unexpected
            }
        }
    }

    /** The line under a name: only what is notable. */
    function note(row: CorporationMemberRow): MemberNote | null {
        switch (corporation_member_attention(row)) {
            case 'trial_ready': return { text: t('corporations.members.attention_trial_ready'), tone: 'good' }
            case 'esi_suspended': return {
                text: row.readd_count > 0 ? readd_label(t, row.needs_readd, row.readd_count) : t('corporations.members.attention_esi_suspended'),
                tone: 'warn',
            }
            case 'no_account': return { text: t('corporations.members.attention_no_account'), tone: 'warn' }
            case 'token_missing': return { text: t('corporations.members.attention_token_missing'), tone: 'warn' }
            default:
        }
        switch (row.community_status) {
            case 'trial': return { text: t('corporations.members.on_trial'), tone: 'muted' }
            case 'on_leave':
            case 'alumni': return { text: status(row.community_status), tone: 'muted' }
            default: return null
        }
    }

    // The row goes by the pilot's main, so that one is "Main" and the others go by name.
    function character_name(row: CorporationMemberRow, character: { character_id: number, character_name: string }): string {
        return character.character_id === corporation_member_primary(row).character_id
            ? t('corporations.members.main')
            : character.character_name
    }

    function attention_group(group: MemberAttentionGroup): string {
        switch (group) {
            case 'ready': return t('corporations.members.view_ready')
            case 'unlinked': return t('corporations.members.view_unlinked')
            case 'esi': return t('corporations.members.view_esi')
            case 'standing': return t('corporations.members.view_standing')
            case 'no_mining': return t('corporations.members.view_no_mining')
            default: {
                const unexpected: never = group
                return unexpected
            }
        }
    }

    /** What is wrong with a pilot, for the Needs attention group they are listed in. */
    function problem(row: CorporationMemberRow, group: MemberAttentionGroup): string {
        switch (group) {
            case 'ready':
                return t('corporations.members.problem_ready')
                    .replace('~FLEETS', row.fleets_90d.toLocaleString('en'))
                    .replace('~KILLS', row.kills_90d.toLocaleString('en'))
            case 'unlinked': return t('corporations.members.attention_no_account')
            case 'esi': {
                const broken = [
                    ...(row.needs_readd || row.esi_suspended ? [row] : []),
                    ...row.alts.filter((alt) => alt.needs_readd || alt.esi_suspended),
                ]
                return broken.map((character) => character_name(row, character)).join(', ')
                    || readd_label(t, row.needs_readd, Math.max(1, row.readd_count))
            }
            case 'standing': {
                const lowest = corporation_member_lowest_standing(row) ?? 0
                const character = [row, ...row.alts].find((one) => one.minmatar_standing === lowest) ?? row
                return t('corporations.members.lowest_standing')
                    .replace('{name}', character_name(row, character))
                    .replace('{value}', format_standing(lowest))
            }
            case 'no_mining': return t('corporations.members.problem_no_mining')
            default: {
                const unexpected: never = group
                return unexpected
            }
        }
    }

    function character_count(row: CorporationMemberRow): number {
        return 1 + (row.hidden_character_count || corporation_member_characters(row).length)
    }

    return { status, sort, directions, column, tenure, days_ago, figure, note, attention_group, problem, character_count }
}

export type MemberLabels = ReturnType<typeof member_labels>

/** Heights of the weekly bars, in percent of the pilot's best week. */
export function week_bars(weeks: number[]): number[] {
    const peak = Math.max(...weeks, 0)
    return peak > 0 ? weeks.map((week) => (week > 0 ? Math.max(12, Math.round((week / peak) * 100)) : 0)) : []
}
