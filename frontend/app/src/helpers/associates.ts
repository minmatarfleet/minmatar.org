/** Bringing a corporation into Minmatar Fleet Associates (#3791), and the filters of the Associates page. */
import type { AssociateChecks, AssociateCorporation, AssociateRequest } from '@dtypes/api.minmatar.org'
import type { CorporationObject } from '@dtypes/layout_components'
import { eve_clock, eve_day, eve_day_short } from '@helpers/date'
import { query_string } from '@helpers/string'
import type { useTranslations } from '@i18n/utils'

type Translate = ReturnType<typeof useTranslations>
type TranslatePath = (path: string) => string

export const ASSOCIATES_ALLIANCE_ID = 99012009
export const ASSOCIATES_PATH = '/alliance/corporations/associates/'
export const BRING_PATH = `${ASSOCIATES_PATH}bring/`

/** Where the CEO's screens swap. */
export const JOIN_ID = 'associate-join'

/** One screen of Bring your corporation. */
export type JoinScreen =
    { view: 'sign_in' } |
    { view: 'which', corporations: AssociateCorporation[] } |
    { view: 'checks', checks: AssociateChecks } |
    /** `tries`: how often the page has looked for the Discord thread. */
    { view: 'request', request: AssociateRequest, tries: number }

/** Two seconds apart. Discord is slow or down past that, and the bot carries on without the page. */
export const MAX_TICKET_TRIES = 10

export const join_url = (translatePath: TranslatePath, params: Record<string, string | number> = {}): string => {
    const query = query_string(params)
    return `${translatePath('/partials/associate_request_component/')}${query ? `?${query}` : ''}`
}

export const accept_url = (translatePath: TranslatePath, params: Record<string, string | number>): string =>
    `${translatePath('/partials/associate_accept_component/')}?${query_string(params)}`

/** What a saved answer sends: the dialog closes and the task list reads itself again. */
export const DECIDED = 'associate-decided, tasks-changed, tasks-count-changed'
/** Attributes of a control that saves the staff's answer. A refused one says why in #associate-accept-error. */
export const saves_decision = (translatePath: TranslatePath, request_id: number, action: 'accept' | 'send_back') => ({
    'hx-post': accept_url(translatePath, { request: request_id, action }),
    'hx-target': '#associate-accept-error',
    'hx-swap': 'innerHTML',
    'hx-indicator': '.loader',
    'hx-on:associate-decided': 'close_modal()',
})

/** Signs in to EVE as a CEO, then comes back. The CEO's token also lets the site read the structures. */
export const ceo_sign_in_url = (translatePath: TranslatePath, corporation_id?: number): string =>
    `${translatePath('/redirects/add_ceo_token_init')}?${query_string({
        redirect: `${translatePath(BRING_PATH)}${corporation_id ? `?corporation=${corporation_id}` : ''}`,
    })}`

/** Attributes of a control that turns the CEO's screen. */
export const turns_screen = (url: string, method: 'get' | 'post' = 'get') => ({
    [`hx-${method}`]: url,
    'hx-target': `#${JOIN_ID}`,
    'hx-swap': 'innerHTML show:window:top',
    'hx-indicator': '.loader',
    'hx-disabled-elt': 'this',
})

/** "You join tomorrow at 18:40", in EVE time. */
export function join_title(t: Translate, lang: string, joins_at: string, now: Date = new Date()): string {
    const at = new Date(joins_at)
    if (at <= now) return t('associates.bring.joining_now')
    const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000)
    const title =
        eve_day(at) === eve_day(now) ? t('associates.bring.join_today') :
        eve_day(at) === eve_day(tomorrow) ? t('associates.bring.join_tomorrow') :
        t('associates.bring.join_on').replace('{date}', eve_day_short(lang, at))
    return title.replace('{time}', eve_clock(at))
}

/** The request and corporation of an "Accept" task's link; null for any other link. */
export function accept_task(link_url: string | null | undefined): { request_id: number, corporation_id: number } | null {
    const params = new URL(link_url || '/', 'http://site').searchParams
    const request_id = Number(params.get('accept'))
    const corporation_id = Number(params.get('corporation'))
    return Number.isInteger(request_id) && request_id > 0 && Number.isInteger(corporation_id) && corporation_id > 0 ?
        { request_id, corporation_id } :
        null
}

/** The sizes the Associates page filters by: from, up to but not including. */
export const SIZES = {
    small: [0, 10],
    medium: [10, 50],
    large: [50, Infinity],
} as const

export type SizeKey = keyof typeof SIZES

export interface FilterRow {
    name:   string
    /** Null where the size isn't known yet: only "Any size" shows it. */
    size:   SizeKey | null
    /** First seen in the last 30 days. */
    is_new: boolean
}

const MONTH = 30 * 24 * 60 * 60 * 1000

/** What the page filters each corporation by, keyed by its id. */
export function filter_rows(corporations: CorporationObject[], now: Date = new Date()): Record<number, FilterRow> {
    const size_of = (members: number): SizeKey | null =>
        (Object.keys(SIZES) as SizeKey[]).find((key) => members >= SIZES[key][0] && members < SIZES[key][1]) ?? null
    return Object.fromEntries(corporations.map(({ corporation_id, corporation_name, member_count, created_at }) => [
        corporation_id,
        {
            name: corporation_name.toLowerCase(),
            size: member_count == null ? null : size_of(member_count),
            is_new: Boolean(created_at) && now.getTime() - new Date(created_at!).getTime() < MONTH,
        },
    ]))
}
