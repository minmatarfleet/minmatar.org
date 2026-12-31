import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'

import type { LoyaltyPurchase } from '@dtypes/api.minmatar.org'
import { i18n } from '@helpers/i18n'
import {
    current_purchase,
    current_sale,
    parse_purchase,
    purchase_goods,
    purchase_rows,
    purchase_tracker,
    sale_destinations,
    sale_rows,
    sale_tracker,
    sell_from,
    corporation_seller,
    was_turned_down,
} from '@helpers/loyalty_trade'
import { loyalty_purchase as purchase, loyalty_sale as sale, loyalty_sale_with_buyer as sold } from '../../rust/fixtures/features/industry'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL('https://example.test/'))
const NOW = new Date('2026-12-23T12:00:00Z')
const bought = (changes: Partial<LoyaltyPurchase>): LoyaltyPurchase => ({ ...purchase, ...changes })
const states = (steps: { state: string }[]) => steps.map((step) => step.state)

describe('current_sale and current_purchase', () => {
    it('show an active order, whatever came after it', () => {
        const done = { ...sold, id: 1, status: 'completed', completed_at: '2026-12-23T11:00:00Z' }
        expect(current_sale([done, sale], false, NOW)).toBe(sale)
        expect(current_sale([done, sale], true, NOW)).toBe(sale)
    })

    it('show a finished order for a day, until the pilot starts over', () => {
        const done = { ...sold, status: 'completed', completed_at: '2026-12-23T11:00:00Z' }
        expect(current_sale([done], false, NOW)).toBe(done)
        expect(current_sale([done], true, NOW)).toBeNull()
        expect(current_sale([{ ...done, completed_at: '2026-12-22T11:00:00Z' }], false, NOW)).toBeNull()
        const filled = bought({ status: 'completed', status_changed_at: '2026-12-23T11:00:00Z' })
        expect(current_purchase([filled], false, NOW)).toBe(filled)
        expect(current_purchase([filled], true, NOW)).toBeNull()
    })

    it('put withdrawn and turned down orders away, and say we turned one down', () => {
        const refused = bought({ status: 'cant_fill', status_changed_at: '2026-12-23T11:00:00Z' })
        expect(current_sale([{ ...sale, status: 'cancelled' }], false, NOW)).toBeNull()
        expect(current_purchase([refused], false, NOW)).toBeNull()
        expect(was_turned_down([refused], NOW)).toBe(true)
        expect(was_turned_down([bought({ status: 'withdrawn', status_changed_at: '2026-12-23T11:00:00Z' })], NOW)).toBe(false)
        expect(was_turned_down([bought({ status: 'refunded', status_changed_at: '2026-12-23T11:00:00Z' })], NOW)).toBe(true)
        expect(was_turned_down([], NOW)).toBe(false)
    })
})

describe('sale_tracker', () => {
    it('follows a sale from finding a buyer to paid', () => {
        const finding = sale_tracker(t, 'en', sale)
        expect(finding.title).toBe('Finding a buyer')
        expect(states(finding.steps)).toEqual(['done', 'now', 'todo', 'todo'])

        const sending = sale_tracker(t, 'en', sold)
        expect(sending.title).toBe('Send your LP by Thu 24 Dec')
        expect(sending.steps[1]).toMatchObject({ title: 'Buyer found', note: 'Quiet Harbour Holdings' })
        expect(states(sending.steps)).toEqual(['done', 'done', 'now', 'todo'])

        expect(states(sale_tracker(t, 'en', { ...sold, status: 'awaiting_isk' }).steps)).toEqual(['done', 'done', 'done', 'now'])
        const paid = sale_tracker(t, 'en', { ...sold, status: 'completed' })
        expect(paid.title).toBe('1,260,000,000 ISK is in your wallet')
        expect(states(paid.steps)).toEqual(['done', 'done', 'done', 'done'])
    })

    it('lists every buyer of a split sale with their own amount', () => {
        const [first] = sold.claims!
        const split = { ...sold, claims: [{ ...first, amount: 800_000 }, { ...first, amount: 1_000_000, destination_corporation_name: 'Boreal Foundry', destination_corporation_id: null }] }
        expect(sale_destinations(split)).toEqual([
            { name: 'Quiet Harbour Holdings', corporation_id: 98429201, amount: 800_000 },
            { name: 'Boreal Foundry', corporation_id: null, amount: 1_000_000 },
        ])
        expect(sale_tracker(t, 'en', split).steps[1].note).toBe('Quiet Harbour Holdings, Boreal Foundry')
    })

    it('sends the LP where the team corrected it to', () => {
        const corrected = { ...sold, destination_character_name: 'Boreal Foundry', destination_corporation_id: 98700002 }
        expect(sale_destinations(corrected)).toEqual([{ name: 'Boreal Foundry', corporation_id: 98700002, amount: 1_800_000 }])
        const only_claim = { ...sold, destination_character_name: '' }
        expect(sale_destinations(only_claim)[0].name).toBe('Quiet Harbour Holdings')
    })
})

describe('selling from a corporation', () => {
    it('sends a character or a corporation, never both', () => {
        expect(sell_from('634915984')).toEqual({ seller_character_id: 634915984 })
        expect(sell_from(corporation_seller(98700001))).toEqual({ seller_corporation_id: 98700001 })
        // Nothing picked: the API refuses character 0.
        expect(sell_from('')).toEqual({ seller_character_id: 0 })
    })

    it('starts the sale at the corporation and pays the pilot', () => {
        const { steps } = sale_tracker(t, 'en', { ...sale, seller_character_id: null, seller_corporation_id: 98700001 })
        expect(steps[0].image).toContain('/corporations/98700001/')
        expect(steps[3].image).toContain('/characters/634915984/')
    })
})

describe('purchase_tracker', () => {
    it('asks for the ISK first, then says we send the LP', () => {
        const paying = purchase_tracker(t, purchase)
        expect(paying.title).toBe('Send the ISK in a contract')
        expect(states(paying.steps)).toEqual(['done', 'now', 'todo'])
        const sending = purchase_tracker(t, bought({ status: 'isk_received' }))
        expect(sending.title).toBe('Your LP is on its way')
        expect(states(sending.steps)).toEqual(['done', 'done', 'now'])
        expect(purchase_tracker(t, bought({ status: 'completed' })).title).toBe('Boreal Foundry has your LP')
    })

    it('waits for our answer first when the order opened a ticket', () => {
        const answering = bought({ status: 'answering' })
        expect(purchase_tracker(t, answering).title).toBe('Opening your ticket')
        const open = purchase_tracker(t, bought({ status: 'answering', ticket_url: 'https://discord.com/channels/1/2' }))
        expect(open.title).toBe('Your ticket is open')
        expect(states(open.steps)).toEqual(['done', 'now', 'todo', 'todo'])
    })

    it('keeps a name with $& in it as it is', () => {
        expect(purchase_tracker(t, bought({ status: 'completed', send_to_name: 'Cash $& Carry' })).title).toBe('Cash $& Carry has your LP')
    })
})

describe('what an order was for', () => {
    it('counts blueprints', () => {
        const item = { type_id: 1, name: 'Firetail', lp_cost: 4_000 }
        expect(purchase_goods(t, purchase)).toBe('810,000 LP')
        expect(purchase_goods(t, { delivery: 'blueprints', quantity: 4_000, items: [{ ...item, quantity: 1 }] })).toBe('1 blueprint')
        expect(purchase_goods(t, { delivery: 'blueprints', quantity: 84_000, items: [{ ...item, quantity: 20 }, { ...item, quantity: 1 }] })).toBe('21 blueprints')
    })

    it('lists only paid sales and filled orders, today by name', () => {
        const paid = { ...sold, status: 'completed', completed_at: '2026-12-14T12:00:00Z' }
        expect(sale_rows(t, 'en', [sale, { ...sale, status: 'cancelled' }, paid], NOW)).toEqual([
            expect.objectContaining({ date: 'Mon 14 Dec', buyer: 'Quiet Harbour Holdings', lp: 1_800_000, isk: 1_260_000_000 }),
        ])
        expect(purchase_rows(t, 'en', [purchase, bought({ status: 'completed', status_changed_at: '2026-12-23T01:00:00Z' })], NOW)).toEqual([
            expect.objectContaining({ date: 'Today', lp: 810_000, isk: 567_000_000 }),
        ])
    })
})

describe('parse_purchase', () => {
    const form = (values: Record<string, string>) => {
        const data = new FormData()
        Object.entries(values).forEach(([key, value]) => data.set(key, value))
        return data
    }

    it('sends LP to the corporation and blueprints to the character', () => {
        const values = { loyalty_point_id: '1', quantity: '218000', total_isk: '152600000', ship_17732: '2', ship_17713: '0', corporation: '98', character: '90' }
        expect(parse_purchase(form({ ...values, delivery: 'lp' }))).toEqual({
            loyalty_point_id: 1, delivery: 'lp', quantity: 218_000, items: [{ type_id: 17732, quantity: 2 }], send_to_id: 98, total_isk: 152_600_000,
        })
        expect(parse_purchase(form({ ...values, delivery: 'blueprints' })).send_to_id).toBe(90)
    })

    it('reads a broken form as nothing picked', () => {
        expect(parse_purchase(form({ delivery: 'x', ship_: '1', ship_a: '2' }))).toEqual({
            loyalty_point_id: 0, delivery: 'lp', quantity: 0, items: [], send_to_id: 0, total_isk: 0,
        })
    })
})
