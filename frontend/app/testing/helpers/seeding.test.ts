import { describe, expect, it } from 'vitest'

import type { SeedingFit, SeedingItem, SeedingOrder } from '@dtypes/api.minmatar.org'
import { ui } from '@i18n/ui'
import {
    days_text, encode_lines, fit_row, item_row, line_key, market_name, markup_text, merge_lines, mismatch_text, orders_for_tab,
    parse_lines, phone_line, plain_number, read_order_form, read_seeding_params, rows_with_orders, seeding_number,
    seeding_url, time_left,
} from '@helpers/seeding'

const t = (key: string) => (ui.en as Record<string, string>)[key] ?? key

const item = (over: Partial<SeedingItem> = {}) => ({
    type_id: 519, item_name: 'Gyrostabilizer II', item_type: 'low_slot', tech: 't2', isk_30d: 100, markup_30d: 28,
    listed: 40, days_left: 6, overpriced: false, loses_isk: false, ...over,
}) as SeedingItem

const fit = (over: Partial<SeedingFit> = {}) => ({
    fitting_id: 12, fitting_name: '[FL33T] Thrasher', ship_id: 16242, isk_30d: 5, markup_30d: 10, listed: 0,
    days_left: null, missing: true, sold_30d: 3, doctrines: ['Thrashers'], ...over,
}) as SeedingFit

const order = (over: object = {}) => ({
    id: 1, character_id: 9, character_name: 'Pilot', is_mine: false,
    lines: [{ type_id: 519, fitting_id: null, quantity: 25 }], ...over,
}) as unknown as SeedingOrder

describe('seeding links', () => {
    it('leaves the defaults out of a link', () => {
        expect(seeding_url('/market/ops/', { market: 'staging', view: 'basic', item: 0 })).toBe('/market/ops/')
        expect(seeding_url('/market/ops/', { market: 'deployment', view: 'advanced' }, { item: 5 }))
            .toBe('/market/ops/?market=deployment&view=advanced&item=5')
    })

    it('reads a link, and falls back for anything it does not know', () => {
        expect(read_seeding_params(new URLSearchParams('market=deployment&view=advanced&item=519')))
            .toEqual({ market: 'deployment', view: 'advanced', item: 519 })
        expect(read_seeding_params(new URLSearchParams('market=jita&view=x&item=abc')))
            .toEqual({ market: 'staging', view: 'basic', item: 0 })
    })
})

describe('order lines', () => {
    it('writes and reads the same lines', () => {
        expect(encode_lines(parse_lines('i519:25,f12'))).toBe('i519:25,f12')
    })

    it('drops what it cannot read, and a line that is there twice', () => {
        expect(parse_lines('x1,i,i519,i519:9,<b>,f12:-4').map(line_key)).toEqual(['i519', 'f12'])
        expect(parse_lines('f12:-4')[0].quantity).toBeNull()
        expect(parse_lines(null)).toEqual([])
    })

    it('adds picks to the order the pilot has, keeping its amounts', () => {
        expect(encode_lines(merge_lines(order(), parse_lines('i519,f12')))).toBe('i519:25,f12')
        expect(encode_lines(merge_lines(undefined, parse_lines('f12')))).toBe('f12')
    })

    it('reads the dialog, without the line being removed', () => {
        const form = new FormData()
        form.set('quantity_i519', '1,200')
        form.set('quantity_f12', '1')
        form.set('quantity_bad', '1')
        form.set('haul', 'self')
        form.set('remove', 'f12')
        const { lines, haul } = read_order_form(form)
        expect(encode_lines(lines)).toBe('i519:1200')
        expect(haul).toBe('self')
        expect(read_order_form(new FormData())).toEqual({ lines: [], haul: 'freight' })
    })
})

describe('seeding numbers', () => {
    it('rounds on Basic and shows every digit on Advanced', () => {
        expect(plain_number(4401)).toBe(4400)
        expect(plain_number(7)).toBe(7)
        expect(plain_number(0)).toBe(0)
        expect(seeding_number(683, 'basic')).toBe('680')
        expect(seeding_number(894000, 'advanced')).toBe('894,000')
        expect(seeding_number(null, 'basic')).toBeNull()
    })

    it('signs the markup, and says nothing when a price is missing', () => {
        expect(markup_text(28)).toBe('+28%')
        expect(markup_text(-4)).toBe('-4%')
        expect(markup_text(0)).toBe('0%')
        expect(markup_text(null)).toBeNull()
    })

    it('says how long the stock lasts', () => {
        expect(days_text(t, { listed: 0, days_left: 0 })).toBe('Sold out')
        expect(days_text(t, { listed: 3, days_left: 0 })).toBe('<1')
        expect(days_text(t, { listed: 3, days_left: 6 })).toBe('6')
        expect(days_text(t, { listed: 3, days_left: 400 })).toBe('90+')
        expect(days_text(t, { listed: 3, days_left: null })).toBe('90+')
    })

    it('puts the markup and the days under a name on a phone', () => {
        expect(phone_line(t, item_row(item()), true)).toBe('+28%, 6 days')
        expect(phone_line(t, item_row(item({ days_left: 1 })), true)).toBe('+28%, 1 day')
        expect(phone_line(t, item_row(item({ markup_30d: null, listed: 0 })), true)).toBe('sold out')
        expect(phone_line(t, item_row(item()), false)).toBe('+28%')
    })

    it('counts a started day as a day', () => {
        const now = Date.parse('2026-12-23T12:00:00Z')
        expect(time_left(t, '2026-12-25T13:00:00Z', now)).toBe('3 days left')
        expect(time_left(t, '2026-12-23T12:05:00Z', now)).toBe('1 day left')
        expect(time_left(t, '2026-12-23T11:00:00Z', now)).toBe('1 day left')
    })
})

describe('seeding rows', () => {
    it('sorts items into the stock filters', () => {
        expect(item_row(item()).states).toEqual(['low'])
        expect(item_row(item({ days_left: 7 })).states).toEqual([])
        expect(item_row(item({ listed: 0, days_left: 0, overpriced: true })).states).toEqual(['sold_out', 'overpriced'])
    })

    it('folds items that lose ISK and fits that never sold', () => {
        expect(item_row(item({ loses_isk: true })).folded).toBe(true)
        expect(fit_row(fit()).folded).toBe(false)
        expect(fit_row(fit({ sold_30d: 0 })).folded).toBe(true)
        expect(fit_row(fit()).states).toEqual(['missing'])
        expect(fit_row(fit({ listed: 2, missing: false })).states).toEqual(['on_contract'])
    })

    it('warns about contracts with too little of their fit in them', () => {
        const text = (over: Partial<SeedingFit>) => mismatch_text(t, fit_row(fit(over)).mismatch)
        expect(text({ mismatched: 13, match_low: 57, match_high: 72 })).toBe('13 differ from the fit: 57% to 72% match')
        expect(text({ mismatched: 1, match_low: 57, match_high: 57 })).toBe('1 differs from the fit: 57% match')
        expect(text({ mismatched: 0, match_low: null, match_high: null })).toBeNull()
        expect(mismatch_text(t, item_row(item()).mismatch)).toBeNull()
    })

    it('shows an amount wanted only when it is more than one', () => {
        expect(item_row(item({ wanted: 30000 })).wanted).toBe(30000)
        expect(item_row(item({ wanted: null })).wanted).toBeNull()
        expect(fit_row(fit({ wanted: 45 })).wanted).toBe(45)
        expect(fit_row(fit({ wanted: 1 })).wanted).toBeNull()
        // An amount someone set shows even when none sold.
        expect(fit_row(fit({ sold_30d: 0, wanted: 45 })).folded).toBe(false)
        expect(fit_row(fit({ sold_30d: 0, wanted: 1 })).folded).toBe(true)
        expect(item_row(item({ loses_isk: true, wanted: 30000 })).folded).toBe(false)
        expect(item_row(item({ loses_isk: true, wanted: 1 })).folded).toBe(true)
    })

    it('adds up what pilots bring', () => {
        const [row] = rows_with_orders([item_row(item())], [order(), order({ character_id: 10, character_name: 'Other' })], 'basic')
        expect(row.on_the_way).toEqual({
            quantity: 50,
            pilots: [{ character_id: 9, character_name: 'Pilot' }, { character_id: 10, character_name: 'Other' }],
        })
    })

    it('hides what the viewer already brings on Basic only', () => {
        const mine = [order({ is_mine: true })]
        const rows = [item_row(item()), item_row(item({ type_id: 520 }))]
        expect(rows_with_orders(rows, mine, 'basic').map((row) => row.key)).toEqual(['i520'])
        expect(rows_with_orders(rows, mine, 'advanced').map((row) => row.key)).toEqual(['i519', 'i520'])
    })

    it('shows an order on the tab it brings something for, and the viewer\'s own on both', () => {
        const fits = order({ id: 2, lines: [{ type_id: null, fitting_id: 12, quantity: 1 }] })
        const mine = order({ id: 3, is_mine: true })
        const ids = (tab: 'items' | 'fits') => orders_for_tab([order(), fits, mine], tab).map(({ id }) => id)
        expect(ids('items')).toEqual([1, 3])
        expect(ids('fits')).toEqual([2, 3])
    })

    it('names a market by its system, and says what it is when there is none', () => {
        expect(market_name(t, { key: 'deployment', name: 'Assah', tracked: true })).toBe('Assah')
        expect(market_name(t, { key: 'deployment', name: '', tracked: true })).toBe('Deployment')
        expect(market_name(t, { key: 'staging', name: '', tracked: true })).toBe('Staging')
    })
})
