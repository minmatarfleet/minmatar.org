import type { NamedLink } from '@dtypes/api.minmatar.org'
import { eve_day_short } from '@helpers/date'

export type LinkPlace = NamedLink['place']

/** Where a quiz link goes, in the order the dialog offers them. */
export const LINK_PLACES: LinkPlace[] = ['evejobs', 'eve', 'forums', 'discord', 'pilot', 'other']

export const LINK_NAME_LENGTH = 100

/** Sent by the partials that change a link; the list reads itself again on it. */
export const LINKS_CHANGED = 'quiz-links-changed'

/** The place and today, such as "r/evejobs, Dec 24". One pilot and anywhere else have no name to guess. */
export function suggested_name(place: LinkPlace, label: string, lang: string, today: Date = new Date()): string {
    if (place === 'pilot' || place === 'other') return ''
    return `${label}, ${eve_day_short(lang, today)}`
}

/** The address as people read it, without https://. What is copied keeps it, so Discord and Reddit make it a link. */
export const shown_url = (url: string): string => url.replace(/^https?:\/\//, '')

/** "Dec 23", with the year once it isn't this one. */
export function made_on(iso: string, lang: string, today: Date = new Date()): string {
    const year = new Date(iso).getUTCFullYear() !== today.getUTCFullYear()
    return eve_day_short(lang, iso, { year })
}
