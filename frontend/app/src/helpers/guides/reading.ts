/** How far a pilot has read the guides, for the Learning Center's front page. */
import { getGuideBySlug } from '@/data/guides'
import { getGuideCoverImage } from '@/data/guides/covers'
import { guide_name, start_here_guides } from '@/data/guides/front'
import type { GuideMeta } from '@/data/guides/types'
import { guidePath } from '@/data/guides/urls'
import { get_my_page_progress, type MyPageProgress } from '@helpers/api.minmatar.org/page_progress'
import { get_user_profile } from '@helpers/permissions'
import { extractMarkdownSections, hashPageVersion } from '@helpers/pageProgress'

const PAGE_KEY_PREFIX = 'guides/'

export interface KeepReading {
    title:      string
    /** The first part the pilot hasn't read. */
    next_part:  string
    path:       string
    percent:    number
    image:      string
}

export interface NewPilotReading {
    start_here:     { guide: GuideMeta; percent: number }[]
    keep_reading:   KeepReading | null
}

/** Match what a pilot has read to the guides as they are now; a rewritten guide starts again, as on its own page. */
export function new_pilot_reading(pages: MyPageProgress[]): NewPilotReading {
    const guides = start_here_guides().map((guide) => {
        const markdown = getGuideBySlug(guide.slug)?.module.rawContent() ?? ''
        const sections = extractMarkdownSections(markdown)
        const version = hashPageVersion(markdown)
        const order = pages.findIndex((page) => page.page_key === `${PAGE_KEY_PREFIX}${guide.slug}` && page.version === version)
        const page = order >= 0 ? pages[order] : undefined
        const unread = page?.is_acknowledged ? [] : sections.filter((section) => !page?.read_sections.includes(section.id))
        const percent = sections.length > 0 ? Math.round((100 * (sections.length - unread.length)) / sections.length) : 0
        return { guide, order, unread, percent }
    })

    // The pages come newest first, so the lowest place is where the pilot stopped.
    const last = guides
        .filter(({ percent }) => percent > 0 && percent < 100)
        .sort((a, b) => a.order - b.order)[0]

    return {
        start_here: guides.map(({ guide, percent }) => ({ guide, percent })),
        keep_reading: last ? {
            title: guide_name(last.guide),
            next_part: last.unread[0].title,
            path: `${guidePath(last.guide.slug)}#${last.unread[0].id}`,
            percent: last.percent,
            image: getGuideCoverImage(last.guide),
        } : null,
    }
}

/** The Start here guides for a pilot on trial, and null for everyone else. */
export async function get_new_pilot_reading(access_token: string, username: string): Promise<NewPilotReading | null> {
    const profile = await get_user_profile(username)
    if (profile?.community_status !== 'trial') return null

    // Without their progress a pilot on trial still gets the guides, unread.
    const pages = await get_my_page_progress(access_token, PAGE_KEY_PREFIX).catch((error) => {
        console.error('learning center: could not read the pilot\'s progress', error)
        return []
    })
    return new_pilot_reading(pages)
}
