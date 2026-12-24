/** Maps wiki path (without /en prefix) to local guide slug. */
export const GUIDE_SLUG_BY_WIKI_PATH: Record<string, string> = {
    'alliance/Academy/Faction_Warfare_Plexing': 'faction-warfare-plexing',
    'alliance/Academy/new-player-fleet-guide': 'new-player-fleet-guide',
    'guides/Abyss': 'abyssals',
    'alliance/Academy/faction-warfare-advantage': 'faction-warfare-advantage',
    'guides/zohar-hunting': 'zohar-hunting',
    'guides/rendezvous-wolf': 'faction-warfare-advantage',
    'guides/battlefields': 'faction-warfare-battlefields',
    'guides/level5s': 'level5-missions',
    'guides/Abyss/Electrical/Solo/Stormbringer': 'abyss-stormbringer-t6-electrical',
    'guides/Abyss/Dark/Duo/Jackdaw': 'abyss-duo-jackdaws-t6-dark',
    'guides/Abyss/Firestorm/Trio/Nergal': 'abyss-nergal-trio-t6-firestorm',
    'guides/Abyss/Dark/Trio/Hawk': 'abyss-trio-hawk-t5-dark',
    'capitals': 'capital-ship-basics',
}

/** The Learning Center's front page and Guides tab: search, the most read guides and the categories. */
export const LEARNING_HUB_PATH = '/learning/'

/** The Learning Center's Fleet roles tab. */
export const FLEET_ROLES_PATH = '/learning/fleet-roles/'

/** Every guide as one list; `?category=` opens it on one category. */
export const GUIDES_LIST_PATH = '/learning/guides/'

/** SEO landing for "guides" queries (catalog only, self-canonical); its trail starts at LEARNING_HUB_PATH. */
export const GUIDES_INDEX_PATH = '/guides/'

export function guidePath(slug: string): string {
    return `/learning/guides/${slug}/`
}

export function guideUrl(slug: string): string {
    return `https://my.minmatar.org/learning/guides/${slug}/`
}

/** A category in an address: "Faction Warfare Ships" is `faction-warfare-ships`. */
export function category_slug(category: string): string {
    return category.toLowerCase().replace(/[^a-z0-9]+/g, '-')
}

export function guide_category_path(category: string): string {
    return `${GUIDES_LIST_PATH}?category=${category_slug(category)}`
}

export function certificatePath(slug: string): string {
    return `/learning/certificates/${slug}/`
}
