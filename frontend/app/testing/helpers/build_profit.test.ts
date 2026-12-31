import { describe, expect, test } from 'vitest'
import {
    build_choice, build_help, build_list, build_list_choice, build_loss, build_own, build_profit, build_refining, build_sizes,
} from '../../rust/fixtures/features/industry'
import {
    best_hint, build_cost_rows, build_page_url, build_plan_url, build_request, choice_query, cut_to_month, days_to_sell, margin_text,
    one_item, ore_text, own_counts, parse_build_choice, picked_location, profit_tone, read_plan_settings, sell_speed, sell_time, short_isk, size_gain,
    yield_text,
} from '@helpers/build_profit'
import { DEFAULT_BUILD_SETTINGS } from '@helpers/build_settings'

const path = (url: string) => url
const [amamake, resbroko] = build_profit.locations
const parse = (query: string) => parse_build_choice(new URLSearchParams(query))

describe('what the address asks for', () => {
    test('a saved plan to change stays in the address', () => {
        expect(parse('type_id=22456&plan=7')?.plan).toBe(7)
        expect(parse('type_id=22456&plan=x')?.plan).toBeNull()
        expect(choice_query(parse('type_id=22456&plan=7')!)).toBe('type_id=22456&plan=7')
    })

    test('an item, with a usual batch and the best location unless it says', () => {
        expect(parse('type_id=22456')).toEqual({ ...build_choice, items: [one_item(22456)] })
        expect(parse('type_id=22456&quantity=20&location=Huola&open=huola&tab=parts&build=5&buy=6,7'))
            .toEqual({ ...build_choice, location: 'huola', open: 'huola', tab: 'parts', build: [5], buy: [6, 7] })
    })

    test('several items, each with its amount and its blueprint', () => {
        expect(parse('items=22456:20:34201,24694:10,644::me8-16')?.items).toEqual([
            { type_id: 22456, quantity: 20, blueprint: '34201' },
            { type_id: 24694, quantity: 10, blueprint: '' },
            { type_id: 644, quantity: null, blueprint: 'me8-16' },
        ])
    })

    test('an item counts once and a list stops at ten', () => {
        expect(parse('items=5:1,5:9,6')?.items.map(({ type_id, quantity }) => [type_id, quantity])).toEqual([[5, 1], [6, null]])
        expect(parse(`items=${Array.from({ length: 12 }, (_, i) => i + 1).join(',')}`)?.items).toHaveLength(10)
    })

    test('nonsense is no item, a usual batch, or the most the API takes', () => {
        expect(parse('')).toBeNull()
        expect(parse('type_id=sabre')).toBeNull()
        expect(parse('type_id=-4')).toBeNull()
        expect(parse('items=,:,x:4')).toBeNull()
        expect(parse('type_id=1&quantity=-3')?.items[0].quantity).toBeNull()
        expect(parse('type_id=1&quantity=99999999999')?.items[0].quantity).toBe(10_000_000)
        expect(parse('type_id=1&blueprint=me99-1')?.items[0].blueprint).toBe('')
        expect(parse('type_id=1&tab=nope&build=x,-1')).toMatchObject({ tab: 'where', build: [] })
    })

    test('the page address leaves out what was not chosen', () => {
        expect(build_page_url(path)).toBe('/industry/planner/')
        expect(build_page_url(path, { items: [one_item(5)], location: '' })).toBe('/industry/planner/?type_id=5')
        expect(build_page_url(path, { items: [one_item(5, 2)], location: 'huola' })).toBe('/industry/planner/?type_id=5&quantity=2&location=huola')
    })

    test('reading back an address gives the same choice', () => {
        const choice = {
            ...build_choice, items: [{ type_id: 5, quantity: 2, blueprint: 'me3-4' }, one_item(6)],
            location: 'huola', tab: 'parts' as const, build: [7], buy: [8, 9],
        }
        expect(parse(choice_query(choice))).toEqual(choice)
        expect(parse(choice_query({ ...build_choice, adding: true }))).toEqual({ ...build_choice, adding: true })
    })
})

describe('what the tabs send', () => {
    test('a part switched over wins over the address, an untouched one stays the planner\'s', () => {
        expect(parse('type_id=1&build=5,6&buy=7&part-6=buy&part-7=build&part-8=')).toMatchObject({ build: [5, 7], buy: [6] })
    })

    test('own copies start at ME 2 and TE 4, and keep what is typed', () => {
        expect(parse('items=5:1:34201&source-5=copies')?.items[0].blueprint).toBe('me2-4')
        expect(parse('items=5:1&source-5=copies&me-5=99&te-5=16')?.items[0].blueprint).toBe('me10-16')
    })

    test('a decryptor, or none, or back to the planner\'s pick', () => {
        expect(parse('items=5:1&source-5=invent&blueprint-5=34201')?.items[0].blueprint).toBe('34201')
        expect(parse('items=5:1&source-5=invent&blueprint-5=none')?.items[0].blueprint).toBe('none')
        expect(parse('items=5:1:me2-4&source-5=invent')?.items[0].blueprint).toBe('')
    })

    test('copies in EVE are the planner\'s pick, until the pilot invents or types something else', () => {
        const pick = (query: string) => parse(`items=5:1&own-5=me5-14&${query}`)?.items[0].blueprint
        expect(pick('source-5=copies&me-5=5&te-5=14')).toBe('')
        expect(pick('source-5=copies&me-5=4&te-5=14')).toBe('me4-14')
        // From the copies the decryptors aren't on the page yet; from the decryptors ME and TE aren't.
        expect(pick('source-5=invent')).toBe('invent')
        expect(pick('source-5=invent&blueprint-5=invent')).toBe('invent')
        expect(pick('source-5=invent&blueprint-5=34201')).toBe('34201')
        expect(pick('source-5=copies')).toBe('')
        expect(choice_query(parse('type_id=5&blueprint=invent')!)).toBe('type_id=5&blueprint=invent')
    })

    test('a location picked now wins over the one carried along', () => {
        expect(parse('type_id=5&location=huola&location=auner')?.location).toBe('auner')
    })
})

test('the API gets a decryptor or an own blueprint, and prices decryptors only on their tab', () => {
    const choice = parse('items=5:2:34201,6::me8-16,7,8:1:invent&tab=invention&build=9')!
    expect(build_request(choice, DEFAULT_BUILD_SETTINGS)).toEqual({
        items: [{ type_id: 5, quantity: 2, decryptor: '34201' }, { type_id: 6, quantity: null, me: 8, te: 16 }, { type_id: 7, quantity: null }, { type_id: 8, quantity: 1, use_own: false }],
        settings: DEFAULT_BUILD_SETTINGS,
        build: [9],
        buy: [],
        location: '',
        refiner: null,
        with_inventions: true,
        with_refiners: false,
    })
    expect(build_request(build_choice, DEFAULT_BUILD_SETTINGS).with_inventions).toBe(false)
})

describe('the step-by-step plan', () => {
    const [sabre] = build_profit.items
    const settings_of = (url: string) => read_plan_settings(new URL(url, 'http://localhost').searchParams)

    test('opens at the picked location with the same parts and decryptor', () => {
        const url = build_plan_url(path, { item: sabre, location: resbroko, settings: DEFAULT_BUILD_SETTINGS })
        expect(url).toBe('/industry/orders/planner/?type_id=22456&quantity=20&facility=resbroko&build=16670%2C11532&decryptor=34201&source=16241')
        expect(settings_of(url)).toEqual({
            me: null, te: null, decryptor: '34201', source: 16241, freight: true, buy_ore: true, max_job_hours: null, refining_tax_percent: null, character: null, implant: false, refine_rate: null,
        })
    })

    test('takes the settings and an own blueprint along', () => {
        const settings = { ...DEFAULT_BUILD_SETTINGS, freight: false, buy_ore: false, max_job_hours: 48, refining_tax_percent: 0 }
        expect(settings_of(build_plan_url(path, { item: sabre, location: amamake, settings, blueprint: 'me8-16' }))).toEqual({
            me: 8, te: 16, decryptor: 'auto', source: null, freight: false, buy_ore: false, max_job_hours: 48, refining_tax_percent: 0, character: null, implant: false, refine_rate: null,
        })
    })

    test('reads who refines from links made before plans were saved', () => {
        expect(settings_of('/?character=7&implant=1')).toMatchObject({ character: 7, implant: true, refine_rate: null })
        expect(settings_of('/?refine=0.86')).toMatchObject({ character: null, implant: false, refine_rate: 0.86 })
    })

    test('reads nonsense as nothing', () => {
        expect(settings_of("/?me=x&te=-2&decryptor='+alert&hours=0")).toMatchObject({ me: null, te: null, decryptor: 'auto', max_job_hours: null })
    })
})

test('the picked location is the one the API settled on', () => {
    expect(picked_location({ ...build_profit, location: 'resbroko' })).toBe(resbroko)
    expect(picked_location({ ...build_profit, location: null, locations: [] })).toBeUndefined()
})

describe('too many to sell', () => {
    test.each([[null, null], [30, null], [31, 'slow'], [60, 'slow'], [61, 'stuck']])('%s days is %s', (days, speed) => {
        expect(sell_speed(days)).toBe(speed)
    })

    test('the slowest item decides, and cutting leaves the others alone', () => {
        expect(days_to_sell(build_list.items)).toBe(228)
        expect(cut_to_month(build_list_choice, build_list.items)?.items.map(({ quantity }) => quantity)).toEqual([20, 10, 32])
    })

    test('nothing to cut without a month of sales', () => {
        expect(cut_to_month(build_choice, build_profit.items)).toBeNull()
        expect(days_to_sell([{ ...build_loss.items[0], market: { ...build_loss.items[0].market, days_to_sell: null } }])).toBeNull()
    })
})

test.each([
    [20, 'good'], [19.9, 'fair'], [10, 'fair'], [9.9, 'thin'], [0, 'thin'], [-0.1, 'loss'], [null, null],
])('a margin of %s%% is %s', (margin, tone) => {
    expect(profit_tone(margin)).toBe(tone)
})

test('amounts are short, with a true minus sign', () => {
    expect(short_isk(267_400_000)).toBe('267M\u00a0ISK')
    expect(short_isk(-18_000_000)).toBe('−18M\u00a0ISK')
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

test('what the pilot has comes off the materials, next to what the best location has', () => {
    const [here, there] = [build_own.locations[0], { ...resbroko, materials_isk: 497e6 }]
    expect(build_cost_rows(here, here).slice(0, 2)).toEqual([
        { cost: 'materials', isk: 471e6, more_isk: null },
        { cost: 'stock', isk: -240e6, more_isk: null },
    ])
    expect(build_cost_rows(there, here).slice(0, 2)).toEqual([
        { cost: 'materials', isk: 497e6, more_isk: 26e6 },
        { cost: 'stock', isk: 0, more_isk: 240e6 },
    ])
})

test('whose blueprints and stock count', () => {
    expect(own_counts(false, DEFAULT_BUILD_SETTINGS)).toBeNull()
    expect(own_counts(true, DEFAULT_BUILD_SETTINGS)).toBe('own_stock')
    expect(own_counts(true, { ...DEFAULT_BUILD_SETTINGS, use_stock: false })).toBe('own')
})

describe('who refines', () => {
    test('a picked character wins over the hidden one, and none goes back to the best', () => {
        expect(parse('type_id=5&refiner=7&refiner=8')?.refiner).toBe(8)
        expect(parse('type_id=5&refiner=7&refiner=')?.refiner).toBeNull()
        expect(parse("type_id=5&refiner='+alert")?.refiner).toBeNull()
    })

    test('it stays in the address and is asked for, and the others only on their tab', () => {
        const choice = parse('type_id=5&refiner=7&tab=refining')!
        expect(choice_query(choice)).toBe('type_id=5&tab=refining&refiner=7')
        expect(build_request(choice, DEFAULT_BUILD_SETTINGS)).toMatchObject({ refiner: 7, with_refiners: true, with_inventions: false })
    })

    test('the ore, the most of it first', () => {
        expect(ore_text(build_refining.locations[0])).toBe('11.4M Veldspar, 3.7M Plagioclase, 325K Zeolites')
        expect(ore_text({ ...amamake, ore: {} })).toBe('')
        expect(yield_text(0.8574)).toBe('86%')
    })
})

describe('the one hint', () => {
    test('is whichever adds more', () => {
        expect(size_gain(build_sizes, 20)).toBe(1e6)
        expect(best_hint(build_sizes, 20)).toBe('size')
        // The size adds 20M over the batch.
        expect(best_hint({ ...build_sizes, help_isk: 19e6 }, 20)).toBe('size')
        expect(best_hint({ ...build_sizes, help_isk: 21e6 }, 20)).toBe('help')
        expect(best_hint(build_help, 10)).toBe('help')
    })

    test('is nothing without either', () => {
        expect(best_hint({ sizes: [], suggested: null, help_isk: null }, 20)).toBeNull()
        expect(best_hint(build_sizes, 19)).toBeNull()
    })
})
