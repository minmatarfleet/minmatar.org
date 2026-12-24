import type { ManageSettingFound } from '@dtypes/api.minmatar.org'
import type { AdminNavArea } from '@helpers/admin'
import { value_text } from '@helpers/admin_changes'
import type { i18n } from '@helpers/i18n'
import { PRICES_PARAM } from '@helpers/loyalty_prices'
import { MANAGE_SCREENS } from '@helpers/manage'

type Translate = ReturnType<typeof i18n>['t']

export interface AdminFoundRow {
    label:  string;
    href:   string;
    /** "300", or "300 / 350" for the two ways of a route. */
    value?: string;
    unit?:  string;
}

export interface AdminFoundGroup {
    id:     string;
    label:  string;
    href:   string;
    rows:   AdminFoundRow[];
}

/** The LP desk opens its prices with a parameter of their own. */
const section_query = (screen: string, section: string) => screen === 'lp_desk' && section === 'prices' ? PRICES_PARAM : `section=${section}`

const words_of = (query: string) => query.toLowerCase().split(/\s+/).filter(Boolean)

/** The text cut where the search matches it, to mark those parts. */
export function marked_parts(text: string, query: string): { text: string, match: boolean }[] {
    const words = words_of(query).map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    if (words.length === 0) return [{ text, match: false }]
    return text.split(new RegExp(`(${words.join('|')})`, 'gi'))
        .map((part, index) => ({ text: part, match: index % 2 === 1 }))
        .filter((part) => part.text !== '')
}

/** "Jita → Rens" and "Rens → Jita" are one row, "Jita ⇄ Rens", with the price each way when they differ. */
function join_both_ways(rows: AdminFoundRow[]): AdminFoundRow[] {
    const joined: AdminFoundRow[] = []
    for (const row of rows) {
        const [from, to] = row.label.split(' → ')
        const other = to && joined.find((candidate) => candidate.label === `${to} → ${from}` && candidate.unit === row.unit)
        if (!other) {
            joined.push({ ...row })
            continue
        }
        other.label = `${to} ⇄ ${from}`
        if (other.value !== row.value) other.value = `${other.value} / ${row.value}`
    }
    return joined
}

/**
 * What a search in Admin found, by screen, in the order of the list on the
 * left. A screen, corporation or tribe group whose own name matches is there
 * too, with or without settings under it.
 */
export function found_groups(
    areas: AdminNavArea[],
    found: ManageSettingFound[],
    query: string,
    t: Translate,
    lang: string,
): AdminFoundGroup[] {
    const words = words_of(query)
    const named = (label: string) => words.every((word) => label.toLowerCase().includes(word))
    const screens = areas.flatMap((area) => area.href ? [{ id: area.id, label: area.label, href: area.href }] : area.entries)

    return screens.flatMap(({ id, label, href }) => {
        // An area that is one screen has the area's id, not the screen's.
        const key = MANAGE_SCREENS.some((screen) => screen.key === id) ? id : ''
        const rows = found.filter((setting) => setting.screen === key && setting.label !== label).map((setting): AdminFoundRow => ({
            label: setting.label,
            href: setting.section ? `${href}${href.includes('?') ? '&' : '?'}${section_query(setting.screen, setting.section)}` : href,
            ...(setting.value === null || setting.value === undefined ? {} : {
                value: value_text(setting.value, null, t, lang),
                unit: setting.unit || undefined,
            }),
        }))
        return rows.length > 0 || named(label) ? [{ id, label, href, rows: join_both_ways(rows) }] : []
    })
}
