import { describe, expect, it } from 'vitest'

import { SHORT_AMOUNT_SIGNED, SHORT_AMOUNT_TEXT, SHORT_ISK_TEXT, format_compact, format_isk, format_isk_full } from '@helpers/numbers'
import { formatIsk as campaign_format_isk } from '@/data/campaigns'
import { formatIskCompact, formatIskFull } from '@/data/industry/guide-order-summary'
import { isk as sourcing_isk } from '@helpers/sourcing'
import { short_isk as planner_isk } from '@helpers/build_profit'
import { short_isk as ships_isk } from '@helpers/ship_hauls'
import { assets_isk } from '@helpers/idle_assets'

const ISK = '\u00a0ISK'

const SAMPLES: [number, string][] = [
    [0, '0'],
    [0.4, '0'],
    [950, '950'],
    [999.6, '1K'],
    [1_000, '1K'],
    [31_340, '31.3K'],
    [999_999, '1M'],
    [1_500_000, '1.5M'],
    [12_345_678, '12.3M'],
    [700_000_000, '700M'],
    [999_999_999, '1B'],
    [2_345_000_000, '2.35B'],
    [14_000_000_000, '14B'],
    [95_600_000_000, '95.6B'],
    [999_960_000_000, '1T'],
    [1_430_000_000_000, '1.43T'],
    [-1_250_000_000, '\u22121.25B'],
]

describe('one way to shorten an amount', () => {
    it.each(SAMPLES)('%d is %s', (value, text) => {
        expect(format_compact(value)).toBe(text)
        expect(format_isk(value)).toBe(`${text}${ISK}`)
        expect(format_isk(value, { unit: false })).toBe(text)
    })

    it('a browser writes the same as the server', () => {
        const short = new Function(`return ${SHORT_AMOUNT_TEXT}`)()
        const isk = new Function(`return ${SHORT_ISK_TEXT}`)()
        for (const [value, text] of SAMPLES) {
            expect(short(value)).toBe(text)
            expect(isk(value)).toBe(`${text}${ISK}`)
        }
    })

    it('every page family writes the same 95.6B ISK', () => {
        for (const write of [campaign_format_isk, formatIskCompact, sourcing_isk, planner_isk, ships_isk, assets_isk])
            expect(write(95_600_000_000)).toBe(`95.6B${ISK}`)
    })

    it('a difference has its sign', () => {
        expect([1.25e9, -1.25e9, 0].map((value) => format_compact(value, SHORT_AMOUNT_SIGNED))).toEqual(['+1.25B', '\u22121.25B', '0'])
    })
})

describe('missing values', () => {
    it('are a dash, or what the page asks for', () => {
        for (const value of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
            expect(format_compact(value)).toBe('\u2014')
            expect(format_isk(value)).toBe('\u2014')
            expect(format_isk(value, { empty: '' })).toBe('')
            expect(format_isk_full(value)).toBe('\u2014')
        }
    })
})

describe('ISK someone pays', () => {
    it('is the full number', () => {
        expect(format_isk_full(700_000_000)).toBe('700,000,000')
        expect(format_isk_full(1_234_567.8)).toBe('1,234,568')
        expect(formatIskFull(1_234_567.8)).toBe('1,234,568')
    })
})
