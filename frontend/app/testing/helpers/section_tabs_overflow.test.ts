import { describe, expect, test } from 'vitest'
import { section_tabs_overflow, section_tabs_overflow_members } from '@helpers/section_tabs_overflow'

// Five 100px tabs and an 80px More button.
const five = [100, 100, 100, 100, 100]

describe('section_tabs_overflow', () => {
    test('every tab fits: nothing goes into More', () => {
        expect(section_tabs_overflow(five, 500, 80, 0)).toEqual([])
        expect(section_tabs_overflow(five, 800, 80, 4)).toEqual([])
    })

    test('the tabs that fit next to More stay, the rest overflow in order', () => {
        // 450 - 80 leaves 370: three tabs fit.
        expect(section_tabs_overflow(five, 450, 80, 0)).toEqual([3, 4])
        expect(section_tabs_overflow(five, 450, 80, 2)).toEqual([3, 4])
    })

    test('room for the tabs alone is not room for the tabs and More', () => {
        // 499px: the five tabs (500) don't fit, so More takes 80 and only four tabs fit beside it.
        expect(section_tabs_overflow(five, 499, 80, 0)).toEqual([4])
    })

    test('an overflowing active tab swaps in for the last tab that fits', () => {
        expect(section_tabs_overflow(five, 450, 80, 4)).toEqual([2, 3])
    })

    test('a wide active tab pushes out as many tabs as it needs', () => {
        const widths = [100, 100, 100, 100, 250]
        expect(section_tabs_overflow(widths, 450, 80, 4)).toEqual([1, 2, 3])
    })

    test('the user example: only Overview fits, the rest go into More', () => {
        const widths = [120, 130, 130, 130, 130]
        expect(section_tabs_overflow(widths, 240, 90, 0)).toEqual([1, 2, 3, 4])
    })

    test('the active tab stays even when nothing else fits', () => {
        expect(section_tabs_overflow(five, 120, 80, 3)).toEqual([0, 1, 2, 4])
        expect(section_tabs_overflow(five, 50, 80, 0)).toEqual([1, 2, 3, 4])
    })

    test('no active tab (-1): only fit decides', () => {
        expect(section_tabs_overflow(five, 450, 80, -1)).toEqual([3, 4])
    })

    test('half a pixel of rounding still fits', () => {
        expect(section_tabs_overflow([100.4, 100.4], 200.5, 80, 0)).toEqual([])
    })

    test('the gap between tabs counts, and so does the one before More', () => {
        // 500 of tabs and four 20px gaps.
        expect(section_tabs_overflow(five, 580, 80, 0, 20)).toEqual([])
        expect(section_tabs_overflow(five, 579, 80, 0, 20)).toEqual([4])
        // 440 - 80 leaves 360: exactly three tabs with a gap after each.
        expect(section_tabs_overflow(five, 440, 80, 0, 20)).toEqual([3, 4])
        expect(section_tabs_overflow(five, 439, 80, 0, 20)).toEqual([2, 3, 4])
    })

    test('a tab that is always in More goes there however wide the row is', () => {
        expect(section_tabs_overflow(five, 2000, 80, 0, 0, [3, 4])).toEqual([3, 4])
        // 300 - 80 leaves 220: two of the other three fit.
        expect(section_tabs_overflow(five, 300, 80, 0, 0, [3, 4])).toEqual([2, 3, 4])
        expect(section_tabs_overflow(five, 2000, 80, -1, 0, [3, 4])).toEqual([3, 4])
    })

    test('while it is open it is in the row, just before More', () => {
        expect(section_tabs_overflow(five, 2000, 80, 4, 0, [3, 4])).toEqual([3])
        // 400 - 80 leaves 320: it pushes out the last of the others.
        expect(section_tabs_overflow(five, 400, 80, 4, 0, [3, 4])).toEqual([2, 3])
        // Nothing is left for the menu.
        expect(section_tabs_overflow(five, 500, 80, 4, 0, [4])).toEqual([])
    })

    test('no tabs', () => {
        expect(section_tabs_overflow([], 300, 80, -1)).toEqual([])
    })
})

describe('section_tabs_overflow_members', () => {
    test('embeds a working copy of the calculation in the Alpine state', () => {
        const members = section_tabs_overflow_members('this.tab')
        const source = members.match(/const overflow = \((function[\s\S]*?)\)\n/)?.[1]
        expect(source).toBeTruthy()
        const embedded = new Function(`return (${source})`)() as typeof section_tabs_overflow
        expect(embedded(five, 450, 80, 4)).toEqual(section_tabs_overflow(five, 450, 80, 4))
        expect(members).toContain('ids.indexOf(this.tab)')
    })

    test('the Alpine members parse as an object literal', () => {
        const members = section_tabs_overflow_members('"overview"')
        expect(() => new Function(`return ({ ${members} })`)).not.toThrow()
    })
})
