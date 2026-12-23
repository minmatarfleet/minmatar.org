import { describe, expect, test } from 'vitest'
import { build_profit } from '../../rust/fixtures/features/industry'
import {
    build_cost_rows, build_page_url, build_plan_url, margin_text, parse_build_choice, picked_location, profit_tone,
    sell_time, short_isk,
} from '@helpers/build_profit'

const path = (url: string) => url
const [amamake, resbroko] = build_profit.locations
const parse = (query: string) => parse_build_choice(new URLSearchParams(query))

describe('what the address asks for', () => {
    test('an item, with a usual batch and the best location unless it says', () => {
        expect(parse('type_id=22456')).toEqual({ type_id: 22456, quantity: null, location: '', open: '' })
        expect(parse('type_id=22456&quantity=20&location=Huola&open=huola'))
            .toEqual({ type_id: 22456, quantity: 20, location: 'huola', open: 'huola' })
    })

    test('nonsense is no item, a usual batch, or the most the API takes', () => {
        expect(parse('')).toBeNull()
        expect(parse('type_id=sabre')).toBeNull()
        expect(parse('type_id=-4')).toBeNull()
        expect(parse('type_id=1&quantity=-3')?.quantity).toBeNull()
        expect(parse('type_id=1&quantity=99999999999')?.quantity).toBe(10_000_000)
    })

    test('the page address leaves out what was not chosen', () => {
        expect(build_page_url(path)).toBe('/industry/planner/')
        expect(build_page_url(path, { type_id: 5, quantity: null, location: '' })).toBe('/industry/planner/?type_id=5')
        expect(build_page_url(path, { type_id: 5, quantity: 2, location: 'huola' })).toBe('/industry/planner/?type_id=5&quantity=2&location=huola')
    })
})

test('the plan opens at the picked location with the same parts built', () => {
    expect(build_plan_url(path, build_profit, resbroko))
        .toBe('/industry/orders/planner/?type_id=22456&quantity=20&facility=resbroko&build=16670%2C11532')
})

test('an unknown location falls back to the best one', () => {
    expect(picked_location(build_profit, 'resbroko')).toBe(resbroko)
    expect(picked_location(build_profit, 'jita')).toBe(amamake)
    expect(picked_location({ ...build_profit, locations: [] }, '')).toBeUndefined()
})

test.each([
    [20, 'good'], [19.9, 'fair'], [10, 'fair'], [9.9, 'thin'], [0, 'thin'], [-0.1, 'loss'], [null, null],
])('a margin of %s%% is %s', (margin, tone) => {
    expect(profit_tone(margin)).toBe(tone)
})

test('amounts are short, with a true minus sign', () => {
    expect(short_isk(267_400_000)).toBe('267M')
    expect(short_isk(-18_000_000)).toBe('−18M')
    expect(short_isk(null)).toBe('—')
    expect(margin_text(-6.4)).toBe('−6%')
    expect(margin_text(null)).toBe('—')
})

test.each([[0, '1 day'], [1, '1 day'], [13, '13 days'], [14, '2 weeks'], [21, '3 weeks'], [60, '2 months'], [125, '4 months']])(
    '%i days to sell reads %s', (days, text) => {
        expect(sell_time(days, 'en')).toBe(text)
    })

test('costs are compared with the best location, and a blueprint only when it costs something', () => {
    expect(build_cost_rows(resbroko, amamake)).toEqual([
        { cost: 'materials', isk: 497e6, more_isk: 26e6 },
        { cost: 'jobs', isk: 105e6, more_isk: -44e6 },
        { cost: 'freight', isk: 47e6, more_isk: 20e6 },
    ])
    expect(build_cost_rows(amamake, amamake).map(({ more_isk }) => more_isk)).toEqual([null, null, null])
    expect(build_cost_rows({ ...amamake, blueprint_isk: 5 }, amamake).map(({ cost }) => cost)).toContain('blueprint')
})
