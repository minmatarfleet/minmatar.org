import type { CorporationObject } from '@dtypes/layout_components'
import { get_corporation_logo } from '@helpers/eve_image'
import { corporation_path } from '@helpers/corporations/detail'
import { slugify } from '@helpers/string'

export type ShowcaseCorporation = Pick<CorporationObject,
    'corporation_id' | 'corporation_name' | 'trial' | 'member_count'>

/** One logo in the row under the slides and the corporation pages. */
export interface CorporationLogoItem {
    id:         string;
    name:       string;
    logo:       string;
    /** Its page. */
    href:       string;
    /** Its slide on Our corporations (Swiper's hash). */
    hash:       string;
}

const HIDDEN_CORPORATION_IDS = [
    98735318, // Minmatar Fleet Holdings
    98726032, // Black Rifter Coffin Company
    98821223, // Temporary Solutions Unlimited
]

type SizedCorporation = Pick<CorporationObject, 'corporation_id' | 'trial' | 'member_count'>

/** Largest first, with the corporations on trial after all the others. */
export function by_size_trial_last(a: SizedCorporation, b: SizedCorporation): number {
    return Number(a.trial ?? false) - Number(b.trial ?? false)
        || (b.member_count ?? 0) - (a.member_count ?? 0)
        || a.corporation_id - b.corporation_id
}

/** The corporations on the slides, in order: largest first, trials last. */
export function showcase_corporations<T extends ShowcaseCorporation>(corporations: T[]): T[] {
    return corporations
        .filter((corporation) => !HIDDEN_CORPORATION_IDS.includes(corporation.corporation_id))
        .sort(by_size_trial_last)
}

export function corporation_logo_items(
    corporations: ShowcaseCorporation[],
    translate_path: (path: string) => string,
): CorporationLogoItem[] {
    return corporations.map((corporation) => ({
        id: String(corporation.corporation_id),
        name: corporation.corporation_name,
        logo: get_corporation_logo(corporation.corporation_id, 128),
        href: translate_path(corporation_path(corporation.corporation_id, corporation.corporation_name)),
        hash: slugify(corporation.corporation_name),
    }))
}

/** How many logos the row shows at once. */
export const LOGOS_SHOWN = 5

/** How many logos stand before the open one. */
export const logos_before = (count: number): number => Math.floor(Math.min(count, LOGOS_SHOWN) / 2)

/**
 * Every logo's index in the order the row holds them. The row goes round: the
 * first LOGOS_SHOWN are on show, with the open one in the middle. With none
 * open (-1) it starts at the first.
 */
export function logo_row_order(count: number, selected: number): number[] {
    const start = selected < 0 ? 0 : selected - logos_before(count) + count
    return Array.from({ length: count }, (_, position) => (start + position) % count)
}

// A biography longer than this is a page section, not a slide's text.
const BIOGRAPHY_MAX = 400

/** What fits on a slide, in characters. The headline's own limit is the same (INTRODUCTION_MAX in page_text.py). */
export const SLIDE_TEXT_MAX = 160

const text_length = (text: string) => [...text].length

/** The whole sentences that fit. An ellipsis only when not even the first one does. */
export function fit_slide_text(text: string): string {
    if (text_length(text) <= SLIDE_TEXT_MAX) return text

    let kept = ''
    for (const { segment } of new Intl.Segmenter('en', { granularity: 'sentence' }).segment(text)) {
        if (text_length((kept + segment).trimEnd()) > SLIDE_TEXT_MAX) break
        kept += segment
    }
    if (kept.trim()) return kept.trimEnd()

    const start = [...text].slice(0, SLIDE_TEXT_MAX).join('')
    const words = start.replace(/\s+\S*$/, '')
    const cut = words === start ? [...start].slice(0, -1).join('') : words
    return `${cut.replace(/[\s,;:.–—-]+$/, '')}…`
}

/** The slide's text: the headline, or a short biography when there is none, cut to what fits. */
export function slide_text(corporation: Pick<CorporationObject, 'introduction' | 'biography'>): string {
    const introduction = corporation.introduction?.trim()
    if (introduction) return fit_slide_text(introduction)
    const biography = corporation.biography?.trim() ?? ''
    return biography.length <= BIOGRAPHY_MAX ? fit_slide_text(biography) : ''
}

/** The characters in the longer line of a name set on two lines, as evenly as its words allow. */
export function name_line_length(name: string): number {
    const words = name.trim().split(/\s+/)
    const lines = (at: number) => [words.slice(0, at), words.slice(at)].map((line) => text_length(line.join(' ')))
    return Math.min(...words.map((_, index) => Math.max(...lines(index + 1))))
}
