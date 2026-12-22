/** What the Market ops lists say about each item and fit (#3759). */
import type { RestockItem } from '@dtypes/api.minmatar.org'
import { short_fit_name } from '@helpers/doctrine_groups'
import { number_thousand_separator } from '@helpers/numbers'

type Translate = (key: any) => string

/** Rows shown before "Show more". */
export const RESTOCK_VISIBLE_ITEMS = 10
const FITS_NAMED = 6

export const fill = (template: string, values: Record<string, string | number>) =>
    Object.entries(values).reduce((text, [key, value]) => text.replace(`{${key}}`, String(value)), template)

/** `one` or `many`, with the count filled in. */
export function counted(t: Translate, key: string, count: number, values: Record<string, string | number> = {}): string {
    return fill(t(count === 1 ? `${key}_one` : key), { ...values, count: number_thousand_separator(count) })
}

/** "742 to 1,714", or one number when every week sold the same. */
export function weekly_range(t: Translate, item: Pick<RestockItem, 'slow_week' | 'busy_week'>): string {
    const slow = number_thousand_separator(item.slow_week)
    if (item.slow_week === item.busy_week)
        return slow
    return fill(t('market_ops.items.range'), { slow, busy: number_thousand_separator(item.busy_week) })
}

/** The table's "Runs out in" cell. */
export function runs_out_in(t: Translate, item: Pick<RestockItem, 'listed' | 'days_left'>): string {
    if (item.listed === 0)
        return t('market_ops.items.sold_out')
    if (item.days_left == null)
        return t('market_ops.items.no_sales')
    if (item.days_left === 0)
        return t('market_ops.items.today')
    return counted(t, 'market_ops.items.days', item.days_left)
}

/** The same, as it reads after "742 to 1,714 a week" on a phone. */
export function runs_out_line(t: Translate, item: Pick<RestockItem, 'listed' | 'days_left'>): string {
    if (item.listed > 0 && item.days_left === 0)
        return t('market_ops.items.runs_out_today')
    if (item.listed > 0 && item.days_left != null)
        return counted(t, 'market_ops.items.days_left', item.days_left)
    return runs_out_in(t, item).toLowerCase()
}

/** "1.3x Jita". Scripts are listed at thousands of times Jita, so large ones lose the decimal. */
export function listed_at(t: Translate, item: Pick<RestockItem, 'listed' | 'times_jita'>): string {
    if (item.listed === 0)
        return t('market_ops.items.not_listed')
    if (item.times_jita == null)
        return '—'
    const times = item.times_jita < 100
        ? item.times_jita.toFixed(1)
        : number_thousand_separator(item.times_jita)
    return fill(t('market_ops.items.times_jita'), { times })
}

/** The first fits by name, then how many more. */
export function used_on(t: Translate, names: string[]): string {
    const fits = [...new Set(names.map(short_fit_name))]
    const named = fits.slice(0, FITS_NAMED).join(', ')
    const more = fits.length - FITS_NAMED
    return more > 0 ? fill(t('market_ops.items.used_on_more'), { fits: named, count: more }) : named
}
