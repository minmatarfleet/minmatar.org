import { describe, expect, it } from 'vitest'
import { page_under_prices, parse_prices, price_steps, rate_getter } from '@helpers/loyalty_prices'
import { loyalty_tabs } from '@helpers/page_tabs'
import { loyalty_trade_currency } from '../../rust/fixtures/features/industry'

describe('price_steps and rate_getter', () => {
    it('lists the price of any amount, then the discounts from small to large', () => {
        const volume_discounts = [...loyalty_trade_currency.volume_discounts].reverse()
        expect(price_steps({ ...loyalty_trade_currency, volume_discounts })).toEqual([
            { from: 0, rate: 750, label: '' },
            { from: 5_000_000, rate: 740, label: '5M+' },
            { from: 10_000_000, rate: 725, label: '10M+' },
        ])
        expect(price_steps({ sell_isk_per_lp: 750, volume_discounts: [{ from_lp: 2_250_000, isk_per_lp: 745 }] })[1].label).toBe('2.25M+')
        expect(price_steps({ sell_isk_per_lp: null, volume_discounts: [] })).toEqual([])
    })

    it('gives the whole order the last price it reaches, as the server does', () => {
        const rate = (lp: number, steps = price_steps(loyalty_trade_currency)) =>
            new Function(`return ({ lp: ${lp}, ${rate_getter(steps)} }).rate`)()
        expect([0, 4_999_999, 5_000_000, 9_999_999, 10_000_000, 50_000_000].map((lp) => rate(lp))).toEqual([750, 750, 740, 740, 725, 725])
        expect(rate(1, [])).toBe(0)
    })
})

describe('parse_prices', () => {
    it('reads the dialog, commas and all', () => {
        const form = new FormData()
        for (const [name, value] of [
            ['default_isk_per_lp', '700'], ['sell_isk_per_lp', '750'],
            ['discount_from_lp', '5,000,000'], ['discount_isk_per_lp', '740'],
            ['discount_from_lp', '10,000,000'], ['discount_isk_per_lp', '725'],
            ['conversion_fee_percent', '10'], ['purchase_contract_to', 'Boreal Foundry'], ['allow_buy', 'on'],
        ]) form.append(name, value)
        expect(parse_prices(form)).toEqual({
            default_isk_per_lp: 700,
            sell_isk_per_lp: 750,
            volume_discounts: [{ from_lp: 5_000_000, isk_per_lp: 740 }, { from_lp: 10_000_000, isk_per_lp: 725 }],
            conversion_fee_percent: 10,
            purchase_contract_to: 'Boreal Foundry',
            allow_buy: true,
            allow_sell: false,
        })
    })

    it('sends no discounts when every row was removed', () => {
        expect(parse_prices(new FormData())).toMatchObject({ volume_discounts: [], purchase_contract_to: '', allow_buy: false })
    })
})

describe('the gear', () => {
    it('opens the prices over the page it is on, for whoever may set them', () => {
        const tabs = (rights: object) => loyalty_tabs((key) => key, (path) => path, '/industry/loyalty/buy/', rights)
        expect(tabs({ can_edit_settings: true }).at(-1)).toMatchObject({ href: '/industry/loyalty/buy/?prices=1', icon: 'cog' })
        expect(tabs({ can_manage: true }).map((tab) => tab.id)).toEqual(['sell', 'buy', 'desk'])
    })

    it('goes back to that page without opening again', () => {
        expect(page_under_prices('https://example.test/industry/loyalty/buy/?prices=1', '/x/')).toBe('/industry/loyalty/buy/')
        expect(page_under_prices('https://example.test/industry/loyalty/?order=4&prices=1', '/x/')).toBe('/industry/loyalty/?order=4')
        expect(page_under_prices(null, '/x/')).toBe('/x/')
    })
})
