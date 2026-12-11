// Capital ship group ids, in the order columns and filters show them.
export const CAPITAL_HULLS = [
    { id: 485, key: 'dread' },
    { id: 4594, key: 'lancer' },
    { id: 547, key: 'carrier' },
    { id: 1538, key: 'fax' },
    { id: 659, key: 'super' },
    { id: 30, key: 'titan' },
] as const

export const day_label = (value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString('en-US', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—'

export const month_label = (value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—'
