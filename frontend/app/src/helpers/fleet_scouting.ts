/**
 * Scouting on the fleet page (docs/fleets/scouting.md): the partials' links,
 * and the words and pictures of what Recon is asked to watch.
 */
import type { ScoutOption, ScoutRequest } from '@helpers/api.minmatar.org/fleets'
import { get_location_video_cover_thumb } from '@helpers/covers'
import { eve_clock, from_now_diff } from '@helpers/date'
import { get_alliance_logo, get_type_render } from '@helpers/eve_image'
import { t_key } from '@helpers/i18n'
import { query_string } from '@helpers/string'

type TranslatePath = (path: string) => string
type Translate = (key: any) => string

export const SCOUTING_ID = 'fleet-scouting-board'

export const SCOUT_ACTIONS = ['ask', 'take_back', 'take', 'hand_back', 'report'] as const
export type ScoutAction = typeof SCOUT_ACTIONS[number]

export const as_scout_action = (value: string | null): ScoutAction | null =>
    SCOUT_ACTIONS.find((action) => action === value) ?? null

export const scouting_url = (translatePath: TranslatePath, fleet_id: number): string =>
    `${translatePath('/partials/fleet_scouting_component/')}?${query_string({ fleet_id })}`

export const scouted_pilots_url = (translatePath: TranslatePath, fleet_id: number, request_id: number): string =>
    `${translatePath('/partials/fleet_scouted_pilots_component/')}?${query_string({ fleet_id, request_id })}`

/** Attributes of a form or button that changes the tab, which then swaps whole. */
export const scouting_action = (translatePath: TranslatePath, fleet_id: number, action: ScoutAction, request_id?: number) => ({
    'hx-post': `${scouting_url(translatePath, fleet_id)}&${query_string({ action, ...(request_id && { request_id }) })}`,
    'hx-target': `#${SCOUTING_ID}`,
    'hx-swap': 'outerHTML',
    'hx-indicator': '.loader',
})

/**
 * New reports show within a minute, but only while the tab is looked at and
 * no form is open: a refresh would drop what was typed or ticked.
 */
export const scouting_refresh = (translatePath: TranslatePath, fleet_id: number) => ({
    'hx-get': scouting_url(translatePath, fleet_id),
    // No arrow functions: htmx rewrites every name in a filter. A closed form's parent is hidden by x-show.
    'hx-trigger': `every 60s [document.visibilityState == 'visible' && document.getElementById('${SCOUTING_ID}').offsetParent && !document.querySelector('#${SCOUTING_ID} :not([style*="display: none"]) > form')]`,
    'hx-swap': 'outerHTML',
})

/** Where a refused form says why: the form stays, with what was typed. */
export const refusal_id = (request_id?: number): string => `fleet-scouting-refusal-${request_id ?? 'ask'}`

/** "4 min ago", then in hours and days as everywhere else. */
export function scouted_ago(t: Translate, lang: Parameters<typeof from_now_diff>[0], at: string): string {
    const minutes = Math.max(Math.round((Date.now() - new Date(at).getTime()) / 60_000), 1)
    return minutes < 60 ? t('fleets.scouting.minutes_ago').replace('{minutes}', String(minutes)) : from_now_diff(lang, new Date(at))
}

type Watched = Pick<ScoutOption, 'name' | 'alliance_id' | 'type_id' | 'type_name' | 'timer_state' | 'timer_at'> & { form_up?: boolean }

/** Its name where a group and its capitals stand together, such as on buttons. */
export const scout_title = (t: Translate, request: Pick<ScoutRequest, 'name' | 'count_capitals'>): string =>
    request.count_capitals ? t('fleets.scouting.capitals_of').replace('{name}', () => request.name) : request.name

/** Why this location: its timer, its target, or the form-up. */
export function scout_reason(t: Translate, watched: Watched): string {
    if (watched.timer_at)
        return t('fleets.scouting.timer')
            .replace('{type}', watched.type_name)
            .replace('{state}', t(t_key('fleets.scouting.state.', watched.timer_state as 'armor' | 'hull' | 'anchoring' | 'unanchoring')))
            .replace('{time}', eve_clock(watched.timer_at))
    if (watched.type_name)
        return t('fleets.scouting.target').replace('{type}', watched.type_name)
    return watched.form_up ? t('fleets.scouting.form_up') : ''
}

/** `logo`: an alliance; `render`: the structure there; else the system's picture. */
export function scout_picture(watched: Watched, size: 128 | 512 = 128): { src: string, kind: 'logo' | 'render' | 'cover' } {
    if (watched.alliance_id)
        return { src: get_alliance_logo(watched.alliance_id, 128), kind: 'logo' }
    if (watched.type_id)
        return { src: get_type_render(watched.type_id, size), kind: 'render' }
    return { src: get_location_video_cover_thumb(watched.name.toLowerCase()) ?? '/images/home-cover-og.jpg', kind: 'cover' }
}

export interface ScoutingRows {
    /** Taken by the viewer, nothing sent yet: the form. */
    forms:      ScoutRequest[];
    /** Something was found, now or by an earlier fleet: a card. */
    cards:      ScoutRequest[];
    /** The rest: a line. */
    waiting:    ScoutRequest[];
}

export function scouting_rows(requests: ScoutRequest[], can_scout: boolean): ScoutingRows {
    const has_form = (request: ScoutRequest) => can_scout && request.mine && !request.report
    const has_card = (request: ScoutRequest) => Boolean(request.report) || (Boolean(request.capitals) && !has_form(request))
    // Locations before groups: a group's card sums up what they found.
    const rank = (request: ScoutRequest) => request.count_capitals ? 0 : request.alliance_id ? 2 : 1
    return {
        forms: requests.filter(has_form),
        cards: requests.filter(has_card).sort((a, b) => rank(a) - rank(b)),
        waiting: requests.filter((request) => !has_form(request) && !has_card(request)),
    }
}

/** Bar heights in percent of the tallest; a zero still draws a line. */
export function bar_heights(counts: number[]): number[] {
    const most = Math.max(...counts, 1)
    return counts.map((count) => Math.max(Math.round(count / most * 100), 3))
}
