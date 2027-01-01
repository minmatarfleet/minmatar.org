import { eve_day_short, month_year } from '@helpers/date'
import { can, type GateContext } from '@helpers/gates'
import { query_string } from '@helpers/string'

// Capital ship group ids, in the order columns and filters show them, each
// with the lines of its icon on a 20 by 20 field.
export const CAPITAL_HULLS = [
    { id: 485, key: 'dread', icon: 'M10 3 17 10.5V13L12 14.5 10 17 8 14.5 3 13V10.5Z' },
    { id: 4594, key: 'lancer', icon: 'M10 1.5V7M10 7 17 12V14.5H3V12Z' },
    { id: 547, key: 'carrier', icon: 'M10 3 17 10 10 17 3 10Z' },
    { id: 1538, key: 'fax', icon: 'M10 3 17 10 10 17 3 10ZM10 7.5V12.5M7.5 10H12.5' },
    { id: 659, key: 'super', icon: 'M10 2 16.5 8.5 10 15 3.5 8.5ZM3.5 11.5 10 18 16.5 11.5' },
    { id: 30, key: 'titan', icon: 'M4 8 10 2 16 8M4 12.5 10 6.5 16 12.5M4 17 10 11 16 17' },
] as const

/** How many of these pilots fly each class. */
export const hull_counts = (pilots: { hulls: number[] }[]): { group_id: number, count: number }[] =>
    CAPITAL_HULLS.map(({ id }) => ({ group_id: id, count: pilots.filter(({ hulls }) => hulls.includes(id)).length }))

/** A tracked group's pilots, on its page. */
export const capitals_path = (alliance_id: number): string => `/universe/affiliations/alliance/${alliance_id}/#capitals`

/** Where the Capitals tab of a group's page loads from; "" for a corporation, and for who may not see it. */
export const capitals_tab_url = (translatePath: (path: string) => string, gates: GateContext, kind: string, eve_id: number): string =>
    kind === 'alliance' && can(gates, 'intel.capitals') ?
        translatePath(`/partials/affiliation_capitals_component/?${query_string({ alliance_id: eve_id })}`) : ''

export const day_label = (locale: string, value: string | null | undefined) =>
    value ? eve_day_short(locale, value) : '—'

export const month_label = (locale: string, value: string | null | undefined) =>
    month_year(value, locale) || '—'
