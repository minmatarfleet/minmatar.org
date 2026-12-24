import type { ManageAssistantAction, ManageRequest, ManageRequestChange, ManageRequestRow } from '@dtypes/api.minmatar.org'
import { value_text } from '@helpers/admin_changes'
import { t_key, type i18n } from '@helpers/i18n'
import { MANAGE_GROUPS, type ManageGroupKey } from '@helpers/manage'

type Translate = ReturnType<typeof i18n>['t']

/** Doctrine and fitting requests keep their own review page (docs/doctrines.md). */
const DOCTRINE_REVIEW = '/ships/doctrines/review/'

export const request_path = (id: number | null | undefined) => (id ? `/admin/approve/${id}/` : DOCTRINE_REVIEW)

/** "Freight, 7 changes", or what the only change is about: "Freight, Jita → Rens". */
export function request_title(request: Pick<ManageRequestRow, 'screen' | 'count' | 'title'>, t: Translate): string {
    const key = request.count > 1 ? 'admin.request_changes' : request.title ? 'admin.request_one' : 'admin.request_changes_one'
    return t(key)
        .replace('{area}', t(t_key('manage.screen_', request.screen)))
        .replace('{count}', String(request.count))
        .replace('{title}', request.title)
}

/** "12 minutes ago", "yesterday". */
export function ago(iso: string, lang: string, now: Date = new Date()): string {
    const minutes = Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 60_000))
    const text = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' })
    if (minutes < 60) return text.format(-minutes, 'minute')
    if (minutes < 24 * 60) return text.format(-Math.floor(minutes / 60), 'hour')
    return text.format(-Math.floor(minutes / (24 * 60)), 'day')
}

/** Who asked and when; with which assistant on the request's own page. */
export function request_by(request: Pick<ManageRequestRow, 'asked_by' | 'assistant' | 'created_at'>, t: Translate, lang: string, with_assistant = false): string {
    const time = ago(request.created_at, lang)
    if (!request.asked_by) return time
    return t(with_assistant ? 'admin.request_by_assistant' : 'admin.request_by')
        .replace('{name}', request.asked_by.name)
        .replace('{assistant}', request.assistant)
        .replace('{time}', time)
}

/** The reason every change of a request has, or '' when they differ. */
export function shared_reason(request: Pick<ManageRequest, 'changes'>): string {
    const reasons = new Set(request.changes.map((change) => change.why?.reason ?? ''))
    return reasons.size === 1 ? [...reasons][0] : ''
}

/** The unit of a one-off action, such as cancelling an event: its values are sentences, not a setting's value. */
export const WORDS = 'text'

/** One change's values as a person reads them. `was` only when the value moved since it was asked for. */
export function request_values(change: ManageRequestChange, t: Translate, lang: string) {
    // A percentage is stored as a share of one, or as a whole number.
    const scale = { '%': 100, 'whole %': 1 }[change.unit]
    // Sentences stay as they are: one that starts with a date isn't a date.
    const text = (value: unknown) => change.unit === WORDS && value ? String(value) : scale && value !== null && value !== undefined
        ? `${value_text(Math.round(Number(value) * scale * 100) / 100, null, t, lang)}%`
        : value_text(value, null, t, lang)
    const [now, asked_from] = [text(change.now), text(change.asked_from)]
    return { now, new: text(change.new), unit: scale || change.unit === WORDS ? '' : change.unit, was: now === asked_from ? '' : asked_from }
}

/** The changes a posted form ticked, each with the value its page showed. */
export function ticked_changes(form: FormData): { id: number, now: unknown }[] {
    return form.getAll('change').flatMap((value) => {
        const id = parseInt(String(value))
        if (!id || !form.has(`now_${id}`)) return []
        try {
            return [{ id, now: JSON.parse(String(form.get(`now_${id}`))) }]
        } catch {
            return []
        }
    })
}

/** The actions by area, in Admin's order, with how many of each need approval. */
export function assistant_areas(actions: ManageAssistantAction[]) {
    return MANAGE_GROUPS
        .map((area: ManageGroupKey) => {
            const inside = actions.filter((action) => action.area === area)
            return { area, actions: inside, on: inside.filter((action) => action.needs_approval).length }
        })
        .filter(({ actions }) => actions.length > 0)
}
