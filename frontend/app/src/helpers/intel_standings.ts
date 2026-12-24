import type {
    IntelFliesWith,
    IntelKnownStructure,
    IntelRecord,
    IntelRecordAudience,
    IntelRecordKind,
    IntelRecordPatch,
    IntelRecommendation,
    IntelVerdict,
    IntelStandingGroup,
    IntelStandingValue,
} from '@dtypes/api.minmatar.org'
import { semantic_list } from '@helpers/array'
import { eve_clock, eve_day_short, month_year } from '@helpers/date'
import { form_int, form_text } from '@helpers/manage_forms'
import { format_share } from '@helpers/intel_affiliations'
import { t_key, type TranslationKey } from '@helpers/i18n'

type Translate = (key: TranslationKey) => string

/** In the order the list shows them. */
export const STANDINGS: IntelStandingValue[] = ['friend', 'frenemy', 'developing', 'enemy', 'neutral']
export const RECORD_KINDS: IntelRecordKind[] = ['structure', 'staging', 'ship_cache', 'agreement', 'contact', 'note']
export const AUDIENCES: IntelRecordAudience[] = ['alliance', 'fleet_commanders', 'diplomats']
export const AGREEMENTS = ['non_aggression', 'non_interference', 'other'] as const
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

type Group = Pick<IntelRecord['groups'][number], 'kind' | 'id'>

/** A group as a form field: "alliance:99000001". */
export const group_ref = (group: { kind: string, id: number }): string => `${group.kind}:${group.id}`

export function parse_group_ref(value: string): Group | null {
    const match = /^(alliance|corporation):(\d{1,12})$/.exec(value)
    return match ? { kind: match[1] as Group['kind'], id: Number(match[2]) } : null
}

/** Everyone in an agreement but the group whose page it is on. */
export const other_groups = (record: Pick<IntelRecord, 'groups'>, group: { kind: string, id: number }) =>
    record.groups.filter((other) => group_ref(other) !== group_ref(group))

/** "Dec 27", with the year when it isn't this one. */
const last_day = (until: string, lang: string): string =>
    eve_day_short(lang, until, { year: !until.startsWith(String(new Date().getUTCFullYear())) })

export const until_line = (until: string | null, t: Translate, lang: string): string =>
    until ? t('intel.standings.until').replace('~DAY', last_day(until, lang)) : t('intel.standings.no_end')

/** "Non-aggression pact until Dec 27", one after the other. */
export const agreements_line = (agreements: IntelStandingGroup['agreements'], t: Translate, lang: string): string =>
    agreements.map(({ agreement, until }) => {
        const name = t(t_key('intel.standings.agreement.', agreement === 'other' ? 'other_line' : agreement))
        return until ? t('intel.standings.agreement_until').replace('~KIND', name).replace('~DAY', last_day(until, lang)) : name
    }).join(', ')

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

/** Under a group's name in the list: what we talk about, what we agreed or else where they stage, and their structures. */
export function group_lines(group: IntelStandingGroup, can_edit: boolean, t: Translate, lang: string): string[] {
    const talks = group.talking_about ? t('intel.standings.talking_about').replace('~TOPIC', () => group.talking_about) : ''
    const agreed = agreements_line(group.agreements, t, lang)
    return [talks, agreed, talks || agreed ? '' : staging_line(group, can_edit, t), structures_line(group.structures, t)].filter(Boolean)
}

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
        agreement: pick(AGREEMENTS, form_text(form, 'agreement')),
        blue: form.has('blue') ? form_text(form, 'blue') === 'yes' : null,
        until: form_text(form, 'until') || null,
        agreed_with: form_text(form, 'agreed_with'),
        pilot: form_text(form, 'pilot'),
        role: form_text(form, 'role'),
        discord_name: form_text(form, 'discord_name'),
        our_pilot: form_text(form, 'our_pilot'),
    }
}

/** Who sees a new record unless the pilot picks someone else. */
export function default_audience(kind: IntelRecordKind, standing: IntelStandingValue | null): IntelRecordAudience {
    if (kind === 'contact') return 'diplomats'
    // Pilots have to know who they can't shoot.
    if (kind === 'structure' || kind === 'agreement') return 'alliance'
    if (kind === 'staging' && standing === 'friend') return 'alliance'
    return 'fleet_commanders'
}

export const VERDICTS: IntelVerdict[] = ['confirmed', 'rejected']
export const parse_verdict = (value: string | null | undefined) => pick(VERDICTS, value)

const MOON_DRILL = 81826
const CUSTOMS_OFFICE = 2233
const SKYHOOK = 81080
const ANSIBLEX = 35841
const ASTRAHUS = 35832
const ABADDON = 24692
const REVELATION = 19720

/** What each kind of evidence looks like in "How we work this out", in the order it is listed. */
export const RULES = [
    { id: 'drill_lost', picture: MOON_DRILL },
    { id: 'taken', picture: CUSTOMS_OFFICE },
    { id: 'skyhook_lost', picture: SKYHOOK },
    { id: 'deaths', picture: FORTIZAR },
    { id: 'new_ship', picture: ABADDON },
    { id: 'timer', picture: ASTRAHUS },
    { id: 'holds', picture: ANSIBLEX },
    { id: 'scan', picture: REVELATION },
] as const

/** What a recommendation's picture shows. */
export const recommendation_picture = (row: Pick<IntelRecommendation, 'kind' | 'type_id'>): number =>
    row.type_id ?? (row.kind === 'ship_cache' ? ABADDON : FORTIZAR)

/** "Moon drill", "5 customs offices", "Staging". */
export function recommendation_title(row: Pick<IntelRecommendation, 'kind' | 'type_name' | 'count'>, t: Translate): string {
    if (row.kind !== 'structure') return t(t_key('intel.standings.kind.', row.kind))
    return row.count > 1 ? t('intel.standings.recommendations.offices').replace('~N', String(row.count)) : row.type_name
}

/** The place under the system's name; several planets are named one after the other. */
export const recommendation_place = (row: Pick<IntelRecommendation, 'places'>): string => row.places.join(', ')

/** Why we think so, in one sentence. */
export function recommendation_why(row: Pick<IntelRecommendation, 'reason' | 'count' | 'pilots' | 'days' | 'name' | 'who' | 'proof'>, t: Translate, lang: string): string {
    const days = [...new Set([...row.proof].reverse().map((proof) => eve_day_short(lang, proof.at)))]
    const several = (row.reason === 'offices_destroyed' ? row.count : days.length) > 1
    const key = t_key('intel.standings.recommendations.why.', several && ['drill_lost', 'skyhook_lost', 'offices_destroyed'].includes(row.reason) ? `${row.reason}_more` : row.reason)
    return t(key)
        .replace('~DAYS', () => semantic_list(lang, days))
        .replace('~COUNT', String(row.reason === 'offices_destroyed' ? row.count : row.pilots))
        .replace('~DAYCOUNT', String(row.days))
        .replace('~NAME', () => row.name)
        .replace('~WHO', () => row.who || t('intel.standings.recommendations.someone'))
}

/** "5 customs offices in Huola are in Structures now." */
export function decided_line(row: Pick<IntelRecommendation, 'kind' | 'type_name' | 'count' | 'system_name'> & { verdict: IntelVerdict }, t: Translate): string {
    const key = row.verdict === 'rejected' ? 'rejected' : row.kind === 'structure' ? 'to_structures' : 'to_overview'
    return t(t_key('intel.standings.recommendations.', key))
        .replace('~WHAT', () => recommendation_title(row, t))
        .replace('~SYSTEM', () => row.system_name)
}
