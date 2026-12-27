import type { GuideMeta } from '@/data/guides/types'

export const GUIDES_INDEX_COVER = {
    image: '/images/guides-cover.jpg',
    image_990: '/images/guides-cover-990.jpg',
}

const COVERS_DIR = '/images/guides/covers'

/** The picture of each category the Learning Center shows a tile for. */
const CATEGORY_COVERS: Partial<Record<GuideMeta['category'], string>> = {
    'Onboarding': `${COVERS_DIR}/cat-onboarding.webp`,
    'Faction Warfare Mechanics': `${COVERS_DIR}/cat-mechanics.webp`,
    'Faction Warfare Ships': `${COVERS_DIR}/cat-fw-ships.webp`,
    'Capital Ships': `${COVERS_DIR}/cat-capital.webp`,
    'ISK Generation': `${COVERS_DIR}/cat-isk.webp`,
    'Utility': `${COVERS_DIR}/cat-utility.webp`,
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

/**
 * The small copy of a cover, for tiles and search results: 800px wide at most,
 * in public/images/guides/tiles/. A new cover needs one
 * (testing/helpers/guide_front.test.ts fails without it).
 */
export function cover_tile_image(cover: string): string {
    const name = cover.split('/').pop()!.replace(/\.\w+$/, '')
    return `/images/guides/tiles/${name}.webp`
}

export function category_tile_image(category: GuideMeta['category']): string {
    return cover_tile_image(CATEGORY_COVERS[category] ?? GUIDES_INDEX_COVER.image)
}

/**
 * Every guide has a cover of its own, named after its slug. What one looks like
 * is Foundations › Covers in the component library.
 */
export function getGuideCoverImage(guide: Pick<GuideMeta, 'slug'>): string {
    return `${COVERS_DIR}/${guide.slug}.webp`
}

export function getGuideSeoImage(guide: Pick<GuideMeta, 'slug'>): string {
    return GUIDE_SEO_IMAGES[guide.slug] ?? getGuideCoverImage(guide)
}
