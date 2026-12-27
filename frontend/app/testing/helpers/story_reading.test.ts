/** Where Our story takes a reader on: "Continue chapter 4" on its front page. */
import { describe, expect, test } from 'vitest'
import { ratChronicleChapters } from '@/data/rat-chronicle'
import { furthest_step, story_parts_read, story_progress, story_steps } from '@helpers/story_reading'

const steps = story_steps()
const parts_of = (id: string) => steps.filter((step) => step.part.startsWith(`${id}-`)).map((step) => step.part)
const next_after = (read: string[]) => furthest_step(steps, read)?.next?.number

describe('going on with the story', () => {
    test('every part of every chapter is a step', () => {
        expect(steps).toHaveLength(ratChronicleChapters.reduce((sum, chapter) => sum + chapter.sections.length, 0))
    })

    test('someone who has not started has nowhere to go on from', () => {
        expect(furthest_step(steps, [])).toBeUndefined()
        expect(furthest_step(steps, ['a-part-that-was-rewritten'])).toBeUndefined()
    })

    test('in the middle of a chapter it is that chapter, after its last part the next', () => {
        const parts = parts_of('providence-war')
        expect(next_after(parts.slice(0, 1))).toBe(4)
        expect(next_after(parts)).toBe(5)
    })

    test('the furthest part counts, whatever order they were read in', () => {
        expect(next_after([parts_of('sosala')[0], parts_of('rat-genesis')[0]])).toBe(5)
    })

    test('at the end of the last chapter there is nothing to go on to', () => {
        expect(furthest_step(steps, parts_of('dronelands'))?.next).toBeNull()
    })

    test('what was read of an older version of the story, or of another page, does not count', () => {
        const { version } = story_progress('Our story')
        const page = { page_key: 'alliance/story', version, read_sections: ['x'] }
        expect(story_parts_read([page] as any, version)).toEqual(['x'])
        expect(story_parts_read([{ ...page, version: 'old' }] as any, version)).toEqual([])
        expect(story_parts_read([{ ...page, page_key: 'alliance/story-two' }] as any, version)).toEqual([])
    })
})
