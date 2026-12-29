import { describe, expect, test } from 'vitest'

import { i18n } from '@helpers/i18n'
import { freight_tabs, learning_tabs, loyalty_tabs, order_tabs, orders_tabs, products_tabs } from '@helpers/page_tabs'
import { current_link_tab, page_path, start_at_section } from '@helpers/page_path'

const { t } = i18n(new URL('http://localhost/'))
const same = (path: string) => path
const base = { t, lang: 'en' }
const names = (trail?: { page_title: string }[]) => trail?.map((crumb) => crumb.page_title)

const INDUSTRY = { page_title: 'Industry', accumulated_path: '/industry/' }
const MARKET = { page_title: 'Market', accumulated_path: '/market/' }

describe('the path ends with the open tab', () => {
    test('Freight, whose trail comes from the address', () => {
        const tabs = freight_tabs(t, same, false)
        expect(page_path({ ...base, pathname: '/market/freight/contracts/', title: 'Freight', tabs }).breadcrumb_page_title).toBe('Contracts')
        expect(page_path({ ...base, pathname: '/market/freight/calculator/', title: 'Freight', tabs }).breadcrumb_page_title).toBeUndefined()
    })

    test('Supply Chain, whose tabs share one address', () => {
        const page = {
            ...base, pathname: '/industry/products/', title: 'Supply Chain', tabs: products_tabs(t, same),
            breadcrumbs: [INDUSTRY, { page_title: 'Supply Chain', accumulated_path: '/industry/products/' }],
        }
        expect(names(page_path({ ...page, active_tab: 'materials' }).breadcrumbs)).toEqual(['Industry', 'Supply Chain', 'Materials'])
        expect(names(page_path({ ...page, active_tab: 'ships' }).breadcrumbs)).toEqual(['Industry', 'Supply Chain'])
    })

    test('the page before the tab links to its first tab', () => {
        const { breadcrumbs } = page_path({
            ...base, pathname: '/industry/loyalty/buy/', title: 'Loyalty Points', active_tab: 'buy',
            tabs: loyalty_tabs(t, same, '/industry/loyalty/buy/', { can_manage: false, can_edit_settings: false }),
            breadcrumbs: [MARKET, { page_title: 'Loyalty Points', accumulated_path: '/industry/loyalty/buy/' }],
        })
        expect(names(breadcrumbs)).toEqual(['Market', 'Loyalty Points', 'Buy LP'])
        expect(breadcrumbs![1].accumulated_path).toBe('/industry/loyalty/')
    })

    test('one order, whose tabs are under its own address', () => {
        const { breadcrumbs } = page_path({
            ...base, pathname: '/industry/orders/7/coordinators/', title: 'Order #7', tabs: order_tabs(t, same, 7, false),
            breadcrumbs: [INDUSTRY, { page_title: 'Orders', accumulated_path: '/industry/orders/' }, { page_title: 'Order #7', accumulated_path: '/industry/orders/7/coordinators/' }],
        })
        expect(names(breadcrumbs)).toEqual(['Industry', 'Orders', 'Order #7', 'Coordinators'])
    })

    test('a page already named after its tab is not named twice', () => {
        const { breadcrumbs } = page_path({
            ...base, pathname: '/industry/orders/history/', title: 'Orders history', tabs: orders_tabs(t, same),
            breadcrumbs: [INDUSTRY, { page_title: 'Orders', accumulated_path: '/industry/orders/' }, { page_title: 'Orders history', accumulated_path: '/industry/orders/history/' }],
        })
        expect(names(breadcrumbs)).toEqual(['Industry', 'Orders', 'History'])
    })
})

describe('the path uses page names', () => {
    test('an address without a name takes the page title', () => {
        expect(page_path({ ...base, pathname: '/alliance/campaigns/auga-yc128/', title: 'Auga Siege Report · YC128' }).breadcrumb_page_title).toBe('Auga Siege Report · YC128')
        expect(page_path({ ...base, pathname: '/industry/planner/', title: 'What do you want to build?', breadcrumb_page_title: 'Build planner' }).breadcrumb_page_title).toBe('Build planner')
    })

    test('an address with a name keeps it', () => {
        expect(page_path({ ...base, pathname: '/ships/', title: 'Something else' }).breadcrumb_page_title).toBeUndefined()
    })

    test('Skill plans is named as its tab, not its address', () => {
        expect(page_path({ ...base, pathname: '/learning/skillplans/', title: 'Learning Center', tabs: learning_tabs(t, same) }).breadcrumb_page_title).toBe('Skill plans')
    })
})

test('the section goes first, once', () => {
    const dscan = { page_title: 'D-scan', accumulated_path: '/dscan/' }
    const universe = { page_title: 'Universe', accumulated_path: '/universe/' }
    expect(names(start_at_section([dscan], universe))).toEqual(['Universe', 'D-scan'])
    expect(names(start_at_section([universe, dscan], universe))).toEqual(['Universe', 'D-scan'])
    expect(names(start_at_section([dscan], undefined))).toEqual(['D-scan'])
    expect(start_at_section([], universe)).toEqual([])
})

test('the open tab is the one named, else the longest address the page is under', () => {
    const tabs = freight_tabs(t, same, false)
    expect(current_link_tab(tabs, '/market/freight/contracts/history/')?.id).toBe('history')
    expect(current_link_tab(tabs, '/market/freight/contracts/history/', 'contracts')?.id).toBe('contracts')
    expect(current_link_tab(tabs, '/market/', 'nope')).toBeUndefined()
})
