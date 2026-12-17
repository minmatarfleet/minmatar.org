import { eve_day_short } from '@helpers/date'

// Capital ship group ids, in the order columns and filters show them.
export const CAPITAL_HULLS = [
    { id: 485, key: 'dread' },
    { id: 4594, key: 'lancer' },
    { id: 547, key: 'carrier' },
    { id: 1538, key: 'fax' },
    { id: 659, key: 'super' },
    { id: 30, key: 'titan' },
] as const

export const day_label = (locale: string, value: string | null | undefined) =>
    value ? eve_day_short(locale, value, { year: true }) : '—'

export const month_label = (locale: string, value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString(locale, { month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—'
