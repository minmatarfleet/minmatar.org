import type { NamedLink } from '@dtypes/api.minmatar.org'
import { eve_day_short } from '@helpers/date'
import { fill } from '@helpers/text'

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

/** What Copy gives: the address, or for one pilot the message around it, which tells them that we see what they do with it. */
export const copied_text = (link: Pick<NamedLink, 'place' | 'url'>, t: (key: string) => string): string =>
    link.place === 'pilot' ? fill(t('quiz_links.message'), { url: link.url }) : link.url

/** What the Copy button says about it. */
export const copy_label = (link: Pick<NamedLink, 'place'>, t: (key: string) => string): string =>
    t(link.place === 'pilot' ? 'quiz_links.copy_message' : 'quiz_links.copy_link')

/** "Dec 23", with the year once it isn't this one. */
export function made_on(iso: string, lang: string, today: Date = new Date()): string {
    const year = new Date(iso).getUTCFullYear() !== today.getUTCFullYear()
    return eve_day_short(lang, iso, { year })
}
