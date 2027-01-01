import { describe, expect, test } from 'vitest'

import { i18n } from '@helpers/i18n'
import { alliance_cards, industry_cards, market_cards, restock_line, ships_cards, tools_cards, universe_cards } from '@helpers/landing_cards'

const { t, translatePath } = i18n(new URL('https://my.minmatar.org/market/'))
const count = (items: number, ships: number) => ({ location_id: 1, location_name: 'Amamake', items, ships })

describe('the Market seeding line', () => {
    test('counts the items and ships to restock', () => {
        expect(restock_line(t, count(17, 6))).toBe('Restock 17 items and 6 ships.')
        expect(restock_line(t, count(1, 1))).toBe('Restock 1 item and 1 ship.')
    })

    test('leaves out the one that needs nothing', () => {
        expect(restock_line(t, count(17, 0))).toBe('Restock 17 items.')
        expect(restock_line(t, count(0, 6))).toBe('Restock 6 ships.')
    })

    test('says so when the market is stocked', () => {
        expect(restock_line(t, count(0, 0))).toBe('Amamake is fully stocked.')
    })

    test('is a fixed line when the count is missing', () => {
        expect(restock_line(t, null)).toBe('See what to bring to Amamake.')
    })
})

test('each landing page links to its pages', () => {
    const hrefs = (cards: { href: string }[]) => cards.map((card) => card.href)
    expect(hrefs(market_cards(t, translatePath, null))).toEqual(['/market/buyback/', '/market/freight/calculator/', '/industry/loyalty/', '/market/ops/', '/market/fitting_orders/'])
    expect(hrefs(industry_cards(t, translatePath))).toEqual(['/industry/planner/', '/industry/products/', '/industry/orders/', '/industry/blueprints/'])
    expect(hrefs(alliance_cards(t, translatePath))).toEqual(['/alliance/tribes/', '/alliance/corporations/', '/alliance/content/', '/alliance/values/', '/alliance/story/'])
})

test('Plan a build is the first Industry card', () => {
    const [first] = industry_cards(t, translatePath)
    expect(first.title).toBe('Plan a build')
    expect(first.href).toBe('/industry/planner/')
})

test('the SRP card is only for pilots who can open it', () => {
    const hrefs = (can_view_srp: boolean) => ships_cards(t, translatePath, can_view_srp).map((card) => card.href)
    expect(hrefs(true)).toEqual(['/ships/fittings/', '/ships/doctrines/', '/ships/srp/'])
    expect(hrefs(false)).toEqual(['/ships/fittings/', '/ships/doctrines/'])
})

test('the Ship orders card is only for pilots who can order', () => {
    const hrefs = (can_order: boolean) => market_cards(t, translatePath, null, can_order).map((card) => card.href)
    expect(hrefs(true).at(-1)).toBe('/market/ship-orders/')
    expect(hrefs(false)).not.toContain('/market/ship-orders/')
})

test('Our values and Our story show EVE art, not the market chart', () => {
    const [, , , values, story] = alliance_cards(t, translatePath)
    expect(values).toMatchObject({ title: 'Our values', picture: '/images/warzone-cover.jpg' })
    expect(story).toMatchObject({ title: 'Our story', picture: '/images/readiness-cover.jpg', brightness: 0.85 })
})

test('Tools shows only the cards of pages the pilot can open', () => {
    const hrefs = (gates = {}) => tools_cards(t, translatePath, gates).map((card) => card.href)
    expect(hrefs()).toEqual(['/intel/combatlog/', '/market/fitting_orders/'])
    expect(hrefs({ can_view_timers: true, can_view_moons: true, can_view_capitals: true, can_view_affiliations: true })).toEqual([
        '/universe/timers/', '/intel/moons/', '/intel/capitals/', '/universe/affiliations/', '/intel/combatlog/', '/market/fitting_orders/',
    ])
})

test('Universe has six cards in order, and only the ones the pilot can open (#4246)', () => {
    const titles = (access = {}) => universe_cards(t, translatePath, access).map((card) => card.title)
    expect(titles({ structures: true, timers: true, moons: true, affiliations: true }))
        .toEqual(['Locations', 'Structures', 'Timers', 'Moons', 'Jump planner', 'Affiliations'])
    expect(titles({ timers: true })).toEqual(['Locations', 'Timers'])
    expect(titles()).toEqual(['Locations'])
})
