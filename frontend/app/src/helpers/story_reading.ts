/** Where a reader of Our story goes on: worked out from the parts they have read, on the server or in their browser. */
import { getChronicleProgressSections, ratChronicleChapters } from '@/data/rat-chronicle'
import type { MyPageProgress } from '@helpers/api.minmatar.org/page_progress'
import { pageProgressFromSections } from '@helpers/pageProgress'

export const STORY_PAGE_KEY = 'alliance/story'

/** What the reading progress is kept under: the same on the front page and every chapter. */
export function story_progress(page_title: string) {
    const sections = getChronicleProgressSections()
    return pageProgressFromSections({
        page_key: STORY_PAGE_KEY,
        page_title,
        sections,
        version_source: JSON.stringify(sections),
    })
}

export interface StoryStep {
    /** A part of a chapter, as the reading progress knows it. */
    part:   string
    /** The chapter to open for someone who got this far: this one, or the next after its last part. Null at the end of the story. */
    next:   { number: number; id: string } | null
}

/** Every part in reading order, with where to go on from it. */
export function story_steps(): StoryStep[] {
    const sections = getChronicleProgressSections()
    return ratChronicleChapters.flatMap((chapter, index) => {
        const parts = sections.filter((section) => section.chapterId === chapter.id)
        const following = ratChronicleChapters[index + 1]
        return parts.map((part, place) => {
            const next = place < parts.length - 1 ? chapter : following
            return { part: part.id, next: next ? { number: next.number, id: next.id } : null }
        })
    })
}

/** The step of the furthest part read; undefined for someone who hasn't started. */
export function furthest_step(steps: StoryStep[], read: string[]): StoryStep | undefined {
    return steps.filter((step) => read.includes(step.part)).at(-1)
}

/** The parts a signed-in pilot has read of the story as it is now; none after the story was rewritten. */
export function story_parts_read(pages: MyPageProgress[], version: string): string[] {
    return pages.find((page) => page.page_key === STORY_PAGE_KEY && page.version === version)?.read_sections ?? []
}
