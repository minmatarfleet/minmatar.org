import type { CorporationObject } from '@dtypes/layout_components'
import { get_corporation_logo } from '@helpers/eve_image'
import { corporation_path } from '@helpers/corporations/detail'
import { slugify } from '@helpers/string'

export type ShowcaseCorporation = Pick<CorporationObject,
    'corporation_id' | 'corporation_name' | 'prime_timezones'>

/** One logo in the row under the slides and the corporation pages. */
export interface CorporationLogoItem {
    id:         string;
    name:       string;
    logo:       string;
    /** The timezones it lists, most pilots first; empty when it lists none. */
    timezones:  string[];
    /** Its page. */
    href:       string;
    /** Its slide on Our corporations (Swiper's hash). */
    hash:       string;
}

// The corporations with their own art, in slide order.
export const CORPORATIONS_WITH_ART = [
    'Rattini Tribe',
    'Soltech Armada',
    'Minmatar Fleet Academy',
    'Straylight Systems',
    'The Dark Tribe',
    'The Ministry Of Ungentlemanly Warfare inc.',
    'Every Little Helps.',
    'Banshee Squadron',
    'Solaris Expeditionary Corps',
    'Wizards And Warlocks',
] as const

// An associate corporation that recruits here too: after the alliance's own.
export const EXTRACTION_COMPANY = 'Minmatar Extraction Company'

const HIDDEN_CORPORATION_IDS = [
    98735318, // Minmatar Fleet Holdings
    98726032, // Black Rifter Coffin Company
    98821223, // Temporary Solutions Unlimited
]

function art_rank(name: string): number {
    if (name === EXTRACTION_COMPANY) return CORPORATIONS_WITH_ART.length + 1
    const index = (CORPORATIONS_WITH_ART as readonly string[]).indexOf(name)
    return index >= 0 ? index : CORPORATIONS_WITH_ART.length
}

/** The corporations on the slides, in order: those with art, then the rest by id. */
export function showcase_corporations<T extends ShowcaseCorporation>(corporations: T[]): T[] {
    return corporations
        .filter((corporation) => !HIDDEN_CORPORATION_IDS.includes(corporation.corporation_id))
        .sort((a, b) =>
            art_rank(a.corporation_name) - art_rank(b.corporation_name)
            || a.corporation_id - b.corporation_id)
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
