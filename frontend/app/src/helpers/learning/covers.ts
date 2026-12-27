import { guides } from '@/data/guides'
import { getGuideSeoImage } from '@/data/guides/covers'

const LEARNING_COVER_FALLBACKS: Record<string, string> = {
    'alliance-values': '/images/corporations-tile-background.webp',
    'alliance-playstyle': '/images/fleets-cover.jpg',
}

const DEFAULT_LEARNING_COVER = '/images/guides-cover.jpg'

/** A guide's share card or cover, then learning-specific fallbacks. */
export function getLearningCoverImage(slug: string): string {
    const guide = guides.find((entry) => entry.slug === slug)
    if (guide) return getGuideSeoImage(guide)
    return LEARNING_COVER_FALLBACKS[slug] ?? DEFAULT_LEARNING_COVER
}
