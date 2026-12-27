/**
 * The Rat Chronicle's data: every chapter sits in an era, addresses from before
 * the regrouping still lead somewhere, and every epigraph is a real verse of
 * the Rat Bible (the list the Discord bot quotes from), so the two never drift.
 */
import { describe, expect, test } from 'vitest'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
    chronicle_cover,
    chronicle_dates,
    ratChronicleChapters,
    rat_chronicle_eras,
    legacy_chronicle_chapter_ids,
    resolve_chronicle_chapter_id,
    get_chronicle_eras_with_chapters,
    split_chronicle_description,
} from '@/data/rat-chronicle'
import type { ChronicleBlock } from '@/data/rat-chronicle'

const RAT_BIBLE_PATH = join(process.cwd(), 'testing', 'contracts', 'rat_bible.json')

/**
 * The verses by citation. The file is the backend's list (reminders/messages/rat_quotes.py),
 * kept current by backend/reminders/tests/test_rat_bible_contract.py.
 */
function rat_bible(): Map<string, string> {
    const { verses: lines } = JSON.parse(readFileSync(RAT_BIBLE_PATH, 'utf8')) as { verses: string[] }
    const verses = new Map<string, string>()
    for (const line of lines) {
        const split = line.indexOf(" - '")
        if (split === -1) continue
        verses.set(line.slice(0, split).trim(), line.slice(split + 4).replace(/'$/, '').trim())
    }
    return verses
}

const blocks_of = (chapter: (typeof ratChronicleChapters)[number]): ChronicleBlock[] =>
    chapter.sections.flatMap((section) => section.blocks)

describe('the Rat Chronicle', () => {
    test('chapters are numbered in order and have unique addresses', () => {
        expect(ratChronicleChapters.map((chapter) => chapter.number)).toEqual(
            ratChronicleChapters.map((_, index) => index + 1),
        )
        const ids = ratChronicleChapters.map((chapter) => chapter.id)
        expect(new Set(ids).size).toBe(ids.length)
        for (const id of ids) expect(id).toMatch(/^[a-z0-9]+(-[a-z0-9]+)*$/)
    })

    test('every chapter sits in an era, and eras keep their chapters together', () => {
        const era_ids = rat_chronicle_eras.map((era) => era.id)
        for (const chapter of ratChronicleChapters) expect(era_ids).toContain(chapter.era)
        // In reading order the eras never interleave: A A B B, never A B A.
        const order = ratChronicleChapters.map((chapter) => era_ids.indexOf(chapter.era))
        expect(order).toEqual([...order].sort((a, b) => a - b))
        expect(get_chronicle_eras_with_chapters().flatMap((group) => group.chapters)).toEqual(ratChronicleChapters)
    })

    const in_public = (path: string) => existsSync(join(process.cwd(), 'public', path))

    test('every era has its line and a sky of ours', () => {
        for (const { era } of get_chronicle_eras_with_chapters()) {
            expect(era.line.length, `${era.name} needs its line`).toBeGreaterThan(0)
            expect(in_public(era.sky), era.sky).toBe(true)
        }
    })

    test('every chapter has a cover, and every picture is our own copy', () => {
        for (const chapter of ratChronicleChapters) {
            expect(in_public(chronicle_cover(chapter)), `${chapter.title} needs a cover`).toBe(true)
            for (const block of blocks_of(chapter)) {
                if (block.type !== 'pieces') continue
                for (const piece of block.items) if (piece.picture) expect(in_public(piece.picture), piece.title).toBe(true)
            }
        }
    })

    test('the dates read as words, with both years when a chapter crosses into the next', () => {
        const dates = Object.fromEntries(ratChronicleChapters.map((chapter) => [chapter.id, chronicle_dates(chapter)]))
        expect(dates['the-waifu-wars']).toBe('June to August YC127')
        expect(dates.dronelands).toBe('November YC127 to July YC128')
    })

    test('a pilot has one line, then a sentence of their own', () => {
        expect(split_chronicle_description('The one holding the fleet — led the **Watermelon** defense.')).toEqual({
            line: 'The one holding the fleet', more: 'Led the **Watermelon** defense.',
        })
        expect(split_chronicle_description('Tenured — **Sedition** pilot').more).toBe('**Sedition** pilot')
        expect(split_chronicle_description('Nothing promised legend. He took it.')).toEqual({ line: 'Nothing promised legend.', more: 'He took it.' })
        expect(split_chronicle_description('Just this')).toEqual({ line: 'Just this', more: '' })
    })

    test('addresses from before the regrouping lead to a current chapter', () => {
        const ids = new Set(ratChronicleChapters.map((chapter) => chapter.id))
        for (let number = 1; number <= 11; number++) {
            const retired = `chapter-${number}`
            expect(resolve_chronicle_chapter_id(retired), `${retired} must still lead somewhere`).toBeDefined()
        }
        for (const [retired, current] of Object.entries(legacy_chronicle_chapter_ids)) {
            expect(ids.has(retired), `${retired} is a current chapter, not a retired address`).toBe(false)
            expect(ids.has(current), `${retired} points at ${current}, which is not a chapter`).toBe(true)
        }
    })

    test('every epigraph is a verse of the Rat Bible, word for word', () => {
        const verses = rat_bible()
        expect(verses.size).toBeGreaterThan(50)
        for (const chapter of ratChronicleChapters) {
            const verse = verses.get(chapter.epigraph.citation)
            expect(verse, `${chapter.title}: "${chapter.epigraph.citation}" is not in the Rat Bible`).toBeDefined()
            expect(chapter.epigraph.text).toBe(verse)
        }
    })

    test('a linked piece leads somewhere', () => {
        for (const chapter of ratChronicleChapters) {
            for (const block of blocks_of(chapter)) {
                const pieces = block.type === 'pieces' ? block.items : block.type === 'quote' && block.source ? [block.source] : []
                for (const piece of pieces) {
                    expect(piece.title.length).toBeGreaterThan(0)
                    expect(piece.post_id !== undefined || Boolean(piece.href), `${chapter.title}: "${piece.title}" has no post and no link`).toBe(true)
                    if (piece.href) expect(piece.href).toMatch(/^https:\/\//)
                }
            }
        }
    })

    test('every chapter has people and at least four sections', () => {
        for (const chapter of ratChronicleChapters) {
            expect(chapter.sections.length, chapter.title).toBeGreaterThanOrEqual(4)
            expect(chapter.charactersOfTheAge?.groups.length ?? 0, `${chapter.title} needs Characters of the Age`).toBeGreaterThan(0)
        }
    })
})
