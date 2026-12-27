import type { ManageChange, ManageChangeValue } from '@dtypes/api.minmatar.org'
import { eve_day, eve_day_short } from '@helpers/date'
import type { i18n } from '@helpers/i18n'
import { format_number, number_thousand_separator } from '@helpers/numbers'

type Translate = ReturnType<typeof i18n>['t']

/** Longer than this and "old → new" says less than that the text changed. */
const LONGEST_TEXT = 60

/** 220000000 as 220M when that loses nothing, else 1,234,567. */
function number_text(value: number, lang: string): string {
    if (!Number.isInteger(value)) return value.toLocaleString(lang, { maximumFractionDigits: 6 })
    return value >= 1e6 && value % 1e4 === 0 ? format_number(value, value >= 1e9 ? 3 : 2) : number_thousand_separator(value, lang)
}

/** A setting's value as a person reads it. */
export function value_text(value: unknown, text: string | null | undefined, t: Translate, lang: string): string {
    if (text) return text
    if (value === null || value === undefined || value === '') return t('admin.change_none')
    if (typeof value === 'boolean') return t(value ? 'admin.change_on' : 'admin.change_off')
    if (typeof value === 'number') return number_text(value, lang)
    if (Array.isArray(value)) return value.length ? value.map((item) => value_text(item, null, t, lang)).join(', ') : t('admin.change_none')
    if (typeof value === 'object') return JSON.stringify(value)
    const string = String(value)
    // The backend sends decimals as text, to keep every digit.
    if (/^-?\d+(\.\d+)?$/.test(string)) return number_text(Number(string), lang)
    if (/^\d{4}-\d\d-\d\d(T|$)/.test(string)) return eve_day_short(lang, string)
    return string
}

/** One field's "200M → 220M", or that its text changed when it is a long one. */
export function change_value(change: ManageChangeValue, t: Translate, lang: string): string {
    const old_value = value_text(change.old, change.old_text, t, lang)
    const new_value = value_text(change.new, change.new_text, t, lang)
    // Names in a list say who or what came and went, however long the list is.
    const named_list = Array.isArray(change.old ?? change.new) && Boolean(change.old_text || change.new_text)
    if (named_list && old_value !== new_value) return `${old_value} → ${new_value}`
    if (old_value === new_value || old_value.length > LONGEST_TEXT || new_value.length > LONGEST_TEXT)
        return t('admin.change_text')
    return `${old_value} → ${new_value}`
}

/** What a change is about ("Freight, days to accept") and the lines saying what it did. */
export function change_text(change: ManageChange, t: Translate, lang: string): { what: string, lines: string[] } {
    if (!change.title) return { what: change.summary, lines: [] }
    if (change.action === 'added') return { what: change.title, lines: [t('admin.change_added')] }
    if (change.action === 'removed') return { what: change.title, lines: [t('admin.change_removed')] }
    if (change.changes.length === 1) return {
        what: t('admin.change_of').replace('{title}', change.title).replace('{field}', change.changes[0].label),
        lines: [change_value(change.changes[0], t, lang)],
    }
    return {
        what: change.title,
        lines: change.changes.map((field) => `${field.label}: ${change_value(field, t, lang)}`),
    }
}

/** Who made it: "Tovi Karsk", or "Tovi Karsk with Claude, approved by Arda Vell". */
export function change_by(change: ManageChange, t: Translate): string {
    if (!change.assistant) return change.user_name
    return t(change.approved_by ? 'admin.change_by_approved' : 'admin.change_by_assistant')
        .replace('{name}', change.user_name)
        .replace('{assistant}', change.assistant)
        .replace('{approver}', change.approved_by)
}

/** Newest first, under Today, Yesterday or the EVE date. */
export function changes_by_day(changes: ManageChange[], t: Translate, lang: string, now: Date = new Date()) {
    const today = eve_day(now)
    const yesterday = eve_day(now.getTime() - 24 * 60 * 60 * 1000)
    const days: { day: string, label: string, changes: ManageChange[] }[] = []
    for (const change of changes) {
        const day = eve_day(change.created_at)
        if (days.at(-1)?.day !== day) days.push({
            day,
            label: day === today ? t('admin.changes_today')
                : day === yesterday ? t('admin.changes_yesterday')
                : eve_day_short(lang, change.created_at, { year: day.slice(0, 4) !== today.slice(0, 4) }),
            changes: [],
        })
        days.at(-1)?.changes.push(change)
    }
    return days
}
