import type { GuideMeta } from '@/data/guides/types'

export const GUIDES_INDEX_COVER = {
    image: '/images/guides-cover.jpg',
    image_990: '/images/guides-cover-990.jpg',
}

const CATEGORY_COVERS: Record<GuideMeta['category'], string> = {
    'Onboarding': '/images/alliance-cover.jpg',
    'Fleet Roles': '/images/fleets-cover.jpg',
    'Faction Warfare Mechanics': '/images/guides/wiki_frontlines.png',
    'Faction Warfare Ships': '/images/doctrines-cover.jpg',
    'PVP': '/images/fleets-cover.jpg',
    'Subcapital Ships': '/images/doctrines-cover.jpg',
    'Capital Ships': '/images/capitals-cover.jpg',
    'ISK Generation': '/images/fitting-cover.jpg',
    'Utility': '/images/intel-cover.jpg',
}

const GUIDE_COVERS: Record<string, string> = {
    'onboarding-home-base': '/images/alliance-cover.jpg',
    'onboarding-first-fleet': '/images/fleets-cover.jpg',
    'onboarding-fleet-types-and-hangar': '/images/doctrines-cover.jpg',
    'onboarding-faction-warfare-essentials': '/images/guides/faction-warfare-basics-map.png',
    'onboarding-first-billion': '/images/loyalty-points-cover.webp',
    'onboarding-make-content': '/images/warzone-cover.jpg',
    'onboarding-trial-srp-help': '/images/readiness-cover.webp',
    'onboarding-culture-map': '/images/intel-cover.jpg',
    'faction-warfare-basics': '/images/guides/faction-warfare-basics-map.png',
    'faction-warfare-advantage': '/images/frontlines-cover.png',
    'faction-warfare-plexing': '/images/guides/wiki_frontlines.png',
    'faction-warfare-battlefields': '/images/fleets-cover.jpg',
    'navy-destroyer-metagame': '/images/doctrines-cover.jpg',
    'navy-frigate-guide': '/images/fits-cover.jpg',
    'faction-warfare-cruiser-guide': '/images/warzone-cover.jpg',
    'new-player-fleet-guide': '/images/fleets-cover.jpg',
    'abyssals': '/images/fitting-cover-wormhole.jpg',
    'abyss-stormbringer-t6-electrical': '/images/fitting-cover.jpg',
    'abyss-duo-jackdaws-t6-dark': '/images/blackops-cover.jpg',
    'abyss-nergal-trio-t6-firestorm': '/images/etherium-cover.jpg',
    'abyss-trio-hawk-t5-dark': '/images/combatlog-cover.jpg',
    'level5-missions': '/images/guides/guides/level5s/cleansing_fire.jpg',
    'zohar-hunting': '/images/guides/guides/level5s/wrath_of_angels.png',
    'bookmarks': '/images/assets-cover.jpg',
    'mumble-guide': '/images/fleets-cover.jpg',
    'selling-loyalty-points': '/images/loyalty-points-cover.webp',
    'isk-ladder': '/images/loyalty-points-cover.webp',
    'subcapital-basics': '/images/readiness-cover.webp',
    'isk-generation': '/images/loyalty-points-cover.webp',
    'faction-warfare-isk-guide': '/images/warzone-cover.jpg',
    'abyss-isk-guide': '/images/fitting-cover-wormhole.jpg',
    'industry-isk-guide': '/images/industry-cover.jpg',
    'fleet-roles': '/images/fleets-cover.jpg',
    'damage-guide': '/images/dps-card.jpg',
    'remote-repair-guide': '/images/logistics-card.jpg',
    'capacitor-warfare-guide': '/images/support-card.jpg',
    'electronic-warfare-guide': '/images/support-card.jpg',
    'fleet-support-guide': '/images/doctrines-cover.jpg',
    'fleet-disruption-guide': '/images/doctrines-cover.jpg',
    'capital-ship-basics': '/images/capitals-cover.jpg',
    'force-auxiliary-carrier-guide': '/images/faxes-cover.webp',
    'dreadnought-guide': '/images/dreads-cover.webp',
    'carrier-guide': '/images/carriers-cover.webp',
}

/** Flat 1200×630 share cards for og:image / Twitter — not used as page heroes. */
const GUIDE_SEO_IMAGES: Record<string, string> = {
    'faction-warfare-basics': '/images/guides/seo/faction-warfare-basics.png',
    'faction-warfare-advantage': '/images/guides/seo/faction-warfare-advantage.png',
    'faction-warfare-plexing': '/images/guides/seo/faction-warfare-plexing.png',
    'faction-warfare-battlefields': '/images/guides/faction-warfare-battlefields-map.png',
    'navy-destroyer-metagame': '/images/guides/seo/navy-destroyer-metagame.png',
    'navy-frigate-guide': '/images/guides/seo/navy-frigate-guide.png',
    'faction-warfare-cruiser-guide': '/images/guides/seo/faction-warfare-cruiser-guide.png',
}

export function getGuideCoverImage(guide: Pick<GuideMeta, 'slug' | 'category'>): string {
    return GUIDE_COVERS[guide.slug] ?? CATEGORY_COVERS[guide.category] ?? '/images/alliance-cover.jpg'
}

export function getGuideSeoImage(guide: Pick<GuideMeta, 'slug' | 'category'>): string {
    return GUIDE_SEO_IMAGES[guide.slug] ?? getGuideCoverImage(guide)
}
