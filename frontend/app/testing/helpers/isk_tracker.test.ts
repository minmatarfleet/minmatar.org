import { describe, expect, test } from 'vitest'
import {
    eve_time,
    format_billions,
    format_millions,
    format_percent,
    format_slots,
    range_marks,
    range_position,
} from '@helpers/isk_tracker'

describe('format_millions', () => {
    test('one decimal, trailing zeros dropped', () => {
        expect(format_millions(1_700_000)).toBe('1.7M')
        expect(format_millions(5_000_000)).toBe('5M')
        expect(format_millions(31_940_000)).toBe('31.9M')
    })

    test('whole millions from 100M or with no digits', () => {
        expect(format_millions(236_400_000)).toBe('236M')
        expect(format_millions(153_200_000, 0)).toBe('153M')
    })

    test('negative and near zero', () => {
        expect(format_millions(-3_240_000)).toBe('−3.2M')
        expect(format_millions(20_000)).toBe('0')
    })
})

test('billions, percent, slots', () => {
    expect(format_billions(1_234_000_000)).toBe('1.2B')
    expect(format_percent(0.0747)).toBe('7.5%')
    expect(format_slots(1.7)).toBe('1.7')
    expect(format_slots(4)).toBe('4')
})

test('eve_time is UTC HH:MM', () => {
    expect(eve_time('2026-12-07T03:05:00Z')).toBe('03:05')
    expect(eve_time(null)).toBe('')
    expect(eve_time('not a date')).toBe('')
})

describe('range scale', () => {
    test('ends and zero', () => {
        expect(range_position(-10e6)).toBe(0)
        expect(range_position(50e6)).toBe(100)
        expect(range_position(-50e6)).toBe(0)
        expect(range_position(0)).toBeCloseTo(100 * Math.sqrt(10) / (Math.sqrt(10) + Math.sqrt(50)))
    })

    test('marks', () => {
        const marks = range_marks(1e6, 5e6, 80e6, 3e6)
        expect(marks.more).toBe(true)
        expect(marks.band_left).toBeLessThan(marks.typical)
        expect(marks.band_left + marks.band_width).toBe(100)
        expect(range_marks(2e6, 2e6, 2e6, 2e6).band_width).toBe(0.6)
    })
})
