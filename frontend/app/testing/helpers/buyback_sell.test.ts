import { describe, expect, it } from 'vitest'
import { buyback_groups, buyback_offer, merge_demand_products, paste_error_target, rate_percent } from '@helpers/buyback_sell'
import { jumped, offer, settings } from '../../rust/fixtures/features/buyback-sell'

const product = (type_id: number, name: string, quantity: number) => ({ type_id, name, quantity, is_ship: true })

describe('rate_percent', () => {
    it.each([[0.95, '95%'], [0.925, '92.5%'], [1, '100%'], [0.29, '29%'], [null, '—']])('writes %s as %s', (rate, text) => {
        expect(rate_percent(rate)).toBe(text)
    })
})

describe('buyback_offer', () => {
    it('puts the largest total first and splits what we leave out from names we do not know', () => {
        const answer = buyback_offer(offer.lines, 35_800_000.99)
        expect(answer.offer).toBe(35_800_000)
        expect(answer.accepted.map((line) => line.name)).toEqual(['Nanites', 'Bacteria'])
        expect(answer.left_out.map((line) => line.name)).toEqual(['Tritanium'])
        expect(answer.unknown.map((line) => line.name)).toEqual(['Compresed Scordite'])
    })

    it('keeps items refused for a price jump apart from those we never buy', () => {
        const answer = buyback_offer(jumped.lines, 35_800_000)
        expect(answer.jumped.map((line) => line.name)).toEqual(['Livestock'])
        expect(answer.left_out.map((line) => line.name)).toEqual(['Tritanium'])
        expect(answer.accepted).toHaveLength(2)
    })

    it('has no offer when we buy none of it', () => {
        expect(buyback_offer(offer.lines.filter((line) => !line.accepted), 0).offer).toBe(0)
    })

    it('calls ten billion long, and a coin less not', () => {
        expect(buyback_offer(offer.lines, 10_000_000_000).is_long).toBe(true)
        expect(buyback_offer(offer.lines, 9_999_999_999).is_long).toBe(false)
    })
})

describe('merge_demand_products', () => {
    it('counts a ship once for all grades of an ore, most ordered first', () => {
        const merged = merge_demand_products([
            { demand_products: [product(1, 'Rifter', 5), product(2, 'Sabre', 9)] },
            { demand_products: [product(1, 'Rifter', 5)] },
        ])
        expect(merged.map(({ name, quantity }) => [name, quantity])).toEqual([['Sabre', 9], ['Rifter', 5]])
    })
})

describe('buyback_groups', () => {
    it('leaves out empty categories, and puts what is in demand first', () => {
        const groups = buyback_groups(settings.accepted_items)
        expect(groups.map((group) => group.category)).toEqual(['ore', 'p1', 'p2'])
        expect(groups[2].items.map((item) => item.name)).toEqual(['Nanites', 'Livestock'])
    })

    it('puts the grades of an ore on one row', () => {
        const [ore] = buyback_groups(settings.accepted_items)
        expect(ore.items.map((item) => item.name)).toEqual(['Veldspar'])
        expect(ore.items[0].variants?.length).toBe(2)
        expect(ore.items[0].demand_products?.length).toBe(5)
    })
})

describe('paste_error_target', () => {
    it('answers under the box the paste came from, and never elsewhere', () => {
        expect(paste_error_target('buyback-paste-drawer')).toBe('#buyback-paste-drawer-error')
        expect(paste_error_target('body')).toBe('#buyback-paste-error')
        expect(paste_error_target(null)).toBe('#buyback-paste-error')
    })
})
