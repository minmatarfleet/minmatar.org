import { describe, expect, it } from 'vitest'

import {
    applications_tabs,
    assets_tabs,
    blueprints_tabs,
    buyback_tabs,
    freight_tabs,
    order_tabs,
    orders_tabs,
    posts_tabs,
    products_tabs,
    propaganda_tabs,
    timers_tabs,
    tribes_tabs,
} from '@helpers/page_tabs'

const t = (key: string) => `t:${key}`
const translatePath = (path: string) => `/en${path}`

describe('page tab groups', () => {
    it('each group links every sibling page once, through translatePath', () => {
        const groups = {
            orders: orders_tabs(t, translatePath),
            timers: timers_tabs(t, translatePath),
            posts: posts_tabs(t, translatePath),
            propaganda: propaganda_tabs(t, translatePath),
            blueprints: blueprints_tabs(t, translatePath),
            products: products_tabs(t, translatePath),
            buyback: buyback_tabs(t, translatePath, true),
            freight: freight_tabs(t, translatePath, true),
            applications: applications_tabs(t, translatePath),
            assets: assets_tabs(t, translatePath, { corporation: true, alliance: true, settings: true }),
        }
        for (const tabs of Object.values(groups)) {
            expect(tabs.length).toBeGreaterThan(1)
            expect(new Set(tabs.map((tab) => tab.id)).size).toBe(tabs.length)
            for (const tab of tabs) {
                expect(tab.href.startsWith('/en/')).toBe(true)
                expect(tab.label.startsWith('t:')).toBe(true)
            }
        }
        expect(groups.timers.map((tab) => tab.href)).toEqual(['/en/intel/timers/active/', '/en/intel/timers/history/'])
        expect(assets_tabs(t, translatePath).map((tab) => tab.id)).toEqual(['mine'])
        expect(groups.assets.map((tab) => tab.id)).toEqual(['mine', 'corporation', 'alliance', 'settings'])
        expect(groups.propaganda[0].href).toBe('/en/alliance/content/')
        expect(groups.applications[1].href).toBe('/en/alliance/corporations/applications/records/')
    })

    it('orders are the open ones and the history, with no summary over all of them', () => {
        expect(orders_tabs(t, translatePath).map((tab) => tab.href)).toEqual(['/en/industry/orders/', '/en/industry/orders/history/'])
    })

    it('buyback settings is a gear at the end, for buyback managers only', () => {
        expect(buyback_tabs(t, translatePath, false).map((tab) => tab.id)).toEqual(['sell', 'buy', 'history'])
        expect(buyback_tabs(t, translatePath, true).at(-1)).toMatchObject({ id: 'settings', icon: 'cog' })
    })

    it('tribes are a tab each after All, and the gear is for whoever sets tribes up', () => {
        const tribes = [{ slug: 'capitals', name: 'Capitals' }]
        expect(tribes_tabs(t, translatePath, tribes, false).map((tab) => tab.href)).toEqual(['/en/alliance/tribes/', '/en/alliance/tribes/?tribe=capitals'])
        expect(tribes_tabs(t, translatePath, tribes, true).at(-1)).toMatchObject({ href: '/en/alliance/tribes/admin/', icon: 'cog' })
    })

    it('an order has three tabs, and a gear for its managers', () => {
        expect(order_tabs(t, translatePath, 57, false).map((tab) => tab.href)).toEqual([
            '/en/industry/orders/57/',
            '/en/industry/orders/57/coordinators/',
            '/en/industry/orders/57/loyalty-points/',
        ])
        expect(order_tabs(t, translatePath, 57, true).at(-1)).toMatchObject({ href: '/en/industry/orders/57/settings/', icon: 'cog' })
    })

    it('Fittings comes after Items, for a pilot with ships to fit on the order', () => {
        expect(order_tabs(t, translatePath, 57, true, true).map((tab) => tab.id)).toEqual(['items', 'fittings', 'coordinators', 'loyalty_points', 'settings'])
        expect(order_tabs(t, translatePath, 57, false, true)[1].href).toBe('/en/industry/orders/57/fittings/')
    })

    it('freight settings is a gear at the end, for freight managers only', () => {
        expect(freight_tabs(t, translatePath, false).map((tab) => tab.id)).toEqual(['calculator', 'contracts', 'history'])
        expect(freight_tabs(t, translatePath, true).at(-1)).toEqual({
            id: 'settings', label: 't:freight.routes.link', href: '/en/market/freight/routes/', icon: 'cog',
        })
    })

    it('Ships shows only to pilots who can see it', () => {
        expect(freight_tabs(t, translatePath, false, true).map((tab) => tab.id)).toEqual(['calculator', 'ships', 'contracts', 'history'])
    })

    it('products tabs show their counts, and none when the products could not be loaded', () => {
        const counted = products_tabs(t, translatePath, { produced: 33, harvested: 0, imported: 46 })
        expect(counted.map((tab) => tab.meta)).toEqual(['33', '0', '46'])
        expect(counted[1].href).toBe('/en/industry/products?strategy=harvested')

        expect(products_tabs(t, translatePath).map((tab) => tab.meta)).toEqual([undefined, undefined, undefined])
    })
})
