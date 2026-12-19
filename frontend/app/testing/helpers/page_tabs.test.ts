import { describe, expect, it } from 'vitest'

import {
    applications_tabs,
    blueprints_tabs,
    orders_tabs,
    posts_tabs,
    products_tabs,
    propaganda_tabs,
    timers_tabs,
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
            applications: applications_tabs(t, translatePath),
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
        expect(groups.propaganda[0].href).toBe('/en/alliance/content/')
        expect(groups.applications[1].href).toBe('/en/alliance/corporations/applications/records/')
    })

    it('products tabs show their counts, and none when the products could not be loaded', () => {
        const counted = products_tabs(t, translatePath, { produced: 33, harvested: 0, imported: 46 })
        expect(counted.map((tab) => tab.meta)).toEqual(['33', '0', '46'])
        expect(counted[1].href).toBe('/en/industry/products?strategy=harvested')

        expect(products_tabs(t, translatePath).map((tab) => tab.meta)).toEqual([undefined, undefined, undefined])
    })
})
