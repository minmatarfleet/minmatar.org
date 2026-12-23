import type { CorporationObject } from '@dtypes/layout_components'
import { get_corporation_logo } from '@helpers/eve_image'
import { corporation_path } from '@helpers/corporations/detail'
import { slugify } from '@helpers/string'

export type ShowcaseCorporation = Pick<CorporationObject,
    'corporation_id' | 'corporation_name' | 'prime_timezones' | 'trial' | 'member_count'>

/** One logo in the row under the slides and the corporation pages. */
export interface CorporationLogoItem {
    id:         string;
    name:       string;
    logo:       string;
    /** The timezones it lists, most pilots first; empty when it lists none. */
    timezones:  string[];
    /** On trial with the alliance. */
    trial:      boolean;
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
        timezones: corporation.prime_timezones ?? [],
        trial: corporation.trial ?? false,
        href: translate_path(corporation_path(corporation.corporation_id, corporation.corporation_name)),
        hash: slugify(corporation.corporation_name),
    }))
}

// A biography longer than this is a page section, not a slide's text.
const SLIDE_TEXT_MAX = 400

/** The slide's text: the headline, or a short biography when there is none. */
export function slide_text(corporation: Pick<CorporationObject, 'introduction' | 'biography'>): string {
    const introduction = corporation.introduction?.trim()
    if (introduction) return introduction
    const biography = corporation.biography?.trim() ?? ''
    return biography.length <= SLIDE_TEXT_MAX ? biography : ''
}
