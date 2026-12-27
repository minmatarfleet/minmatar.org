import { query_string } from '@helpers/string'
import { eve_clock, eve_day_short } from '@helpers/date'
import type { MentorRequest, MentoringView, MentorsMe } from '@dtypes/api.minmatar.org'
import { t_key } from '@helpers/i18n'
import type { PageHeadingTab } from '@dtypes/layout_components'

export const MENTORS_PATH = '/learning/mentors/'
export const MENTOR_SETTINGS_PATH = '/learning/mentors/settings/'
/** The mentor program, a screen of Admin. */
export const MENTORS_ADMIN_PATH = '/learning/manage/?screen=mentors'
export const mentor_class_path = (slug: string) => `/learning/mentors/classes/${encodeURIComponent(slug)}/`
export const mentor_class_edit_path = (id: number) => `/learning/mentors/classes/${id}/edit/`
export const NEW_MENTOR_CLASS_PATH = '/learning/mentors/classes/new/'

/** The class page background when a learning manager didn't pick one. */
export const MENTOR_CLASS_DEFAULT_COVER = '/images/guides-cover.jpg'

/** A class's background: its picked cover, or the Learning Center one. */
export function mentor_class_cover(cover_image_url: string | null | undefined): string {
    return cover_image_url || MENTOR_CLASS_DEFAULT_COVER
}

export const MENTORS_HOME_PARTIAL = '/partials/mentors_home_component'
export const MENTORS_SETTINGS_PARTIAL = '/partials/mentors_settings_component'
export const MENTORS_ADMIN_PARTIAL = '/partials/mentors_admin_component'
export const MENTORS_METRICS_PARTIAL = '/partials/mentors_metrics_component'
export const MENTOR_CLASS_PARTIAL = '/partials/mentor_class_component'
export const MENTOR_CLASS_EDITOR_PARTIAL = '/partials/mentor_class_editor_component'
export const MENTOR_REQUEST_MODAL = '/partials/mentor_request_modal_component'
export const MENTOR_ACCEPT_MODAL = '/partials/mentor_accept_modal_component'
export const MENTOR_FEEDBACK_MODAL = '/partials/mentor_feedback_modal_component'

/** A partial URL with its query, for hx-get / hx-post and show_modal. */
export function mentors_url(base: string, params: Record<string, string | number | undefined>): string {
    const defined = Object.fromEntries(
        Object.entries(params)
            .filter(([, value]) => value !== undefined && value !== '')
            .map(([key, value]) => [key, String(value)])
    )
    const query = query_string(defined)
    return query ? `${base}?${query}` : base
}

/** Mentor settings is for mentors, and pilots who asked to mentor. */
export function has_mentor_settings(me: Pick<MentorsMe, 'is_mentor' | 'mentor_status'> | null): boolean {
    return Boolean(me && (me.is_mentor || me.mentor_status === 'applied'))
}

/**
 * One row of "Your classes", from either side. `asking` is a pilot waiting for
 * this mentor, `feedback` a class that needs "How did it go?", `waiting` a
 * mentor who hasn't answered this pilot.
 */
export type YourClassState = 'asking' | 'feedback' | 'booked' | 'waiting'

export interface YourClass {
    request: MentorRequest;
    side:    'pilot' | 'mentor';
    state:   YourClassState;
}

const STATE_ORDER: YourClassState[] = ['asking', 'feedback', 'booked', 'waiting']

/** Whether the row waits for an answer from the pilot looking at it. */
export const needs_answer = (state: YourClassState) => state === 'asking' || state === 'feedback'

/** The classes a pilot booked and the ones they mentor, in one list: what needs an answer first, then by date. */
export function your_classes(
    own: MentorRequest[],
    mentoring: Pick<MentoringView, 'asks' | 'to_close' | 'booked'> | null,
): YourClass[] {
    const rows: YourClass[] = [
        ...(mentoring?.asks ?? []).map((request) => ({ request, side: 'mentor' as const, state: 'asking' as const })),
        ...(mentoring?.to_close ?? []).map((request) => ({ request, side: 'mentor' as const, state: 'feedback' as const })),
        ...(mentoring?.booked ?? []).map((request) => ({ request, side: 'mentor' as const, state: 'booked' as const })),
        ...own.map((request) => ({
            request,
            side: 'pilot' as const,
            state: request.can_give_feedback ? 'feedback' as const : request.status === 'asked' ? 'waiting' as const : 'booked' as const,
        })),
    ]
    const when = ({ request, state }: YourClass) =>
        Date.parse((state === 'feedback' || state === 'booked' ? request.starts_at : null) ?? request.created_at)
    return rows.sort((a, b) => STATE_ORDER.indexOf(a.state) - STATE_ORDER.indexOf(b.state) || when(a) - when(b))
}

/** The sections of Admin > Learning > Mentors. */
export const MENTOR_PROGRAM_SECTIONS = ['people', 'classes', 'reports', 'metrics'] as const
export type MentorProgramSection = typeof MENTOR_PROGRAM_SECTIONS[number]

export function mentor_program_section(value: string | null): MentorProgramSection {
    return MENTOR_PROGRAM_SECTIONS.find((section) => section === value) ?? 'people'
}

export const mentor_program_path = (section: MentorProgramSection) =>
    section === 'people' ? MENTORS_ADMIN_PATH : `${MENTORS_ADMIN_PATH}&section=${section}`

/** Those sections as tabs, with how many asked to mentor on People. */
export function mentor_program_tabs(t: (key: any) => string, translatePath: (path: string) => string, applications: number): PageHeadingTab[] {
    return MENTOR_PROGRAM_SECTIONS.map((id) => ({
        id,
        label: t(t_key('mentors.admin.', id)),
        href: translatePath(mentor_program_path(id)),
        ...(id === 'people' && applications > 0 ? { meta: String(applications), flag: 'attention' as const } : {}),
    }))
}

/** The bracket chips pilots and mentors pick from, with their EVE hours in winter. */
export const BRACKETS = [
    { code: 'USTZ', hours: '23:00–04:00' },
    { code: 'USTZ+', hours: '04:00–08:00' },
    { code: 'EUTZ', hours: '17:00–22:00' },
    { code: 'EUTZ+', hours: '22:00–02:00' },
    { code: 'AUTZ', hours: '07:00–12:00' },
    { code: 'AUTZ+', hours: '12:00–16:00' },
] as const

export const WEEKDAYS = [0, 1, 2, 3, 4] as const
export const WEEKEND = [5, 6] as const

/** The brackets as "USTZ · USTZ+", or an em dash. */
export function brackets_text(codes: string[]): string {
    return codes.length ? codes.join(' · ') : '—'
}

/** Form values to a list of whole numbers. */
export function form_numbers(values: FormDataEntryValue[]): number[] {
    return values.map(value => parseInt(value as string)).filter(value => !isNaN(value))
}

export function form_strings(values: FormDataEntryValue[]): string[] {
    return values.map(value => String(value)).filter(Boolean)
}

/** "Thu, Nov 13 · 21:00 EVE" for a class time. */
export function class_time(locale: string, iso: string): string {
    return `${eve_day_short(locale, iso, { weekday: true })} · ${eve_clock(iso)} EVE`
}

/** "USTZ", or both halves of the week when they differ. */
export function plays_text(availability: MentorRequest['availability'], labels: { weekdays: string, weekends: string }): string {
    const weekdays = brackets_text(availability.weekday_brackets)
    const weekends = brackets_text(availability.weekend_brackets)
    return weekdays === weekends ? weekdays : `${labels.weekdays} ${weekdays}, ${labels.weekends} ${weekends}`
}

/** The show_modal call for an Alpine x-on:click. */
export function modal_click(url: string): string {
    return `show_modal({ partial: '${url}' })`
}
