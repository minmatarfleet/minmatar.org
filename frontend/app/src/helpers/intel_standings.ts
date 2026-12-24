import type {
    IntelFliesWith,
    IntelKnownStructure,
    IntelRecord,
    IntelRecordAudience,
    IntelRecordKind,
    IntelRecordPatch,
    IntelStandingGroup,
    IntelStandingValue,
} from '@dtypes/api.minmatar.org'
import { eve_clock, eve_day_short, month_year } from '@helpers/date'
import { form_int, form_text } from '@helpers/manage_forms'
import { format_share } from '@helpers/intel_affiliations'
import { t_key, type TranslationKey } from '@helpers/i18n'

type Translate = (key: TranslationKey) => string

/** In the order the list shows them. */
export const STANDINGS: IntelStandingValue[] = ['friend', 'frenemy', 'developing', 'enemy', 'neutral']
export const RECORD_KINDS: IntelRecordKind[] = ['structure', 'staging', 'ship_cache', 'contact', 'note']
export const AUDIENCES: IntelRecordAudience[] = ['alliance', 'fleet_commanders', 'diplomats']
export const PURPOSES = ['main', 'capitals', 'militia', 'other'] as const

/** What can be added as a structure; the names are EVE's own. */
export const STRUCTURE_TYPES: { id: number, name: string }[] = [
    { id: 35834, name: 'Keepstar' },
    { id: 35833, name: 'Fortizar' },
    { id: 35832, name: 'Astrahus' },
    { id: 35827, name: 'Sotiyo' },
    { id: 35826, name: 'Azbel' },
    { id: 35825, name: 'Raitaru' },
    { id: 35836, name: 'Tatara' },
    { id: 35835, name: 'Athanor' },
    { id: 81826, name: 'Metenox Moon Drill' },
    { id: 81080, name: 'Orbital Skyhook' },
    { id: 2233, name: 'Customs Office' },
    { id: 85230, name: 'Mercenary Den' },
    { id: 35841, name: 'Ansiblex Jump Gate' },
    { id: 35840, name: 'Pharolux Cyno Beacon' },
    { id: 37534, name: 'Tenebrex Cyno Jammer' },
]

export const FORTIZAR = 35833
export const KEEPSTAR = 35834

const pick = <T extends string>(options: readonly T[], value: string | null | undefined): T | null =>
    options.find((option) => option === value) ?? null

export const parse_standing = (value: string | null | undefined) => pick(STANDINGS, value)
export const parse_record_kind = (value: string | null | undefined) => pick(RECORD_KINDS, value)

export const standing_group_path = (kind: string, id: number) => `/intel/affiliations/${kind}/${id}/`

/** The one line under a group's name: where they stage. */
export function staging_line(group: Pick<IntelStandingGroup, 'standing' | 'stagings'>, can_edit: boolean, t: Translate): string {
    const [first, second, ...rest] = group.stagings
    if (!first)
        // Only said to pilots who would see a staging if there was one.
        return group.standing === 'enemy' && can_edit ? t('intel.standings.staging_unknown') : ''
    if (!second) return t('intel.standings.stages_in').replace('~A', first)
    if (rest.length === 0) return t('intel.standings.stages_in_two').replace('~A', first).replace('~B', second)
    return t('intel.standings.stages_in_more').replace('~A', first).replace('~B', second).replace('~N', String(rest.length))
}

export const structures_line = (count: number, t: Translate): string =>
    count === 0 ? '' : count === 1 ? t('intel.standings.structure_one') : t('intel.standings.structure_count').replace('~N', String(count))

/** "40 Abaddon, 12 Damnation", and how many more hulls. */
export function ships_line(ships: IntelRecord['ships'], t: Translate, shown = 2): string {
    const line = ships.slice(0, shown).map((ship) => `${ship.count} ${ship.name}`).join(', ')
    const more = ships.slice(shown).reduce((sum, ship) => sum + ship.count, 0)
    return more > 0 ? t('intel.standings.ships_more').replace('~SHIPS', line).replace('~N', String(more)) : line
}

/** The ships back as the text they can be typed in. */
export const ships_text = (ships: IntelRecord['ships']): string => ships.map((ship) => `${ship.count} ${ship.name}`).join('\n')

/** "Pet", "Likely pet" while nobody has confirmed it. */
export function relation_label(row: Pick<IntelFliesWith, 'relation' | 'likely'>, t: Translate): string {
    const relation = t(t_key('intel.standings.relation.', row.relation))
    return row.likely ? t('intel.standings.relation.likely').replace('~RELATION', relation.toLowerCase()) : relation
}

/** "On 58% of the same kills since October 2026"; empty when it was added by hand. */
export function why_line(row: Pick<IntelFliesWith, 'share' | 'since'>, t: Translate, lang: string): string {
    if (row.share === null) return ''
    const share = format_share(row.share)
    return row.since
        ? t('intel.standings.why_since').replace('~SHARE', share).replace('~MONTH', month_year(row.since, lang))
        : t('intel.standings.why').replace('~SHARE', share)
}

/** "Armor timer, Dec 26 18:45", "Low power", or nothing. */
export function structure_state(row: Pick<IntelKnownStructure, 'state' | 'timer'>, t: Translate, lang: string): string {
    if (!row.state) return ''
    if (!row.timer) return t(t_key('intel.standings.state.', row.state))
    return t(t_key('intel.standings.timer.', row.state)).replace('~AT', `${eve_day_short(lang, row.timer)} ${eve_clock(row.timer)}`)
}

/** A reported structure is called "System - Name"; the system has its own line. */
export const structure_place = (row: Pick<IntelKnownStructure, 'place' | 'system_name'>): string =>
    row.place.startsWith(`${row.system_name} - `) ? row.place.slice(row.system_name.length + 3) : row.place

/** The form behind every Add and every change, as the API takes it. */
export function read_record_form(form: FormData): IntelRecordPatch {
    return {
        audience: pick(AUDIENCES, form_text(form, 'audience')) ?? 'fleet_commanders',
        system_id: form_int(form, 'system_id'),
        place: form_text(form, 'place'),
        type_id: form_int(form, 'type_id'),
        purpose: pick(PURPOSES, form_text(form, 'purpose')),
        ships: String(form.get('ships') ?? ''),
        text: form_text(form, 'text'),
        pilot: form_text(form, 'pilot'),
        role: form_text(form, 'role'),
        discord_name: form_text(form, 'discord_name'),
        our_pilot: form_text(form, 'our_pilot'),
    }
}

/** Who sees a new record unless the pilot picks someone else. */
export function default_audience(kind: IntelRecordKind, standing: IntelStandingValue | null): IntelRecordAudience {
    if (kind === 'contact') return 'diplomats'
    if (kind === 'structure') return 'alliance'
    if (kind === 'staging' && standing === 'friend') return 'alliance'
    return 'fleet_commanders'
}
