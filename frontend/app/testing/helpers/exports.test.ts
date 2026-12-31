// @vitest-environment node
import { afterAll, beforeAll, beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', () => client)

import { accept_asset_offer, get_export_offer, get_exports, make_export_offer, stop_export_offer } from '@helpers/api.minmatar.org/idle_assets'
import { export_offer_path, jita_list, offer_terms, sale_contract_fields, selling_text } from '@helpers/exports'
import { exports_tabs, freight_tabs } from '@helpers/page_tabs'
import { is_noindex_path } from '@helpers/seo'
import { useTranslations } from '@i18n/utils'
import { export_run, hek_sale } from '../../rust/fixtures/features/idle_assets'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const t = useTranslations('en') as (key: any) => string
const same = (path: string) => path

beforeEach(() => client.api_request.mockReset())

test('exports: only its own pages have the tab, and search engines have none', () => {
    expect(exports_tabs(t, same).at(-1)).toEqual({ id: 'exports', label: 'Exports', href: '/market/freight/exports/' })
    expect(freight_tabs(t, same, true, true).map(({ id }) => id)).not.toContain('exports')
    expect(is_noindex_path('/market/freight/exports/')).toBe(true)
    expect(is_noindex_path(export_offer_path(7))).toBe(true)
    expect(is_noindex_path('/market/freight/calculator/')).toBe(false)
})

test('exports: how many are selling, with a rounded number of pilots asked', () => {
    expect(selling_text({ asked: 40, selling: 5 }, t)).toBe('5 of 40 pilots are selling')
    expect(selling_text({ asked: 40, selling: 1 }, t)).toBe('1 of 40 pilots is selling')
    expect(selling_text({ asked: 5, selling: 7 }, t)).toBe('7 pilots are selling')
    expect(selling_text({ asked: 0, selling: 1 }, t)).toBe('1 pilot is selling')
    expect(selling_text({ asked: 5, selling: 0 }, t)).toBe('Nobody has said yes yet')
})

test('exports: an offer’s terms, open and over', () => {
    expect(offer_terms(export_run, t, 'en')).toBe('85% of Jita, until 2 Jan 2027')
    expect(offer_terms({ ...export_run, is_open: false }, t, 'en')).toBe('85% of Jita, over')
})

test('exports: the list for Jita and the contract to make', () => {
    expect(jita_list(export_run)).toBe('Drake 12\nStabber 24')
    const fields = Object.fromEntries(sale_contract_fields(hek_sale, t).map(({ key, value, copy }) => [key, copy ?? value]))
    expect(fields).toMatchObject({ private_to: 'Vyra Kell', isk: '340000000', items: '1 Drake, 4 Stabber', station: hek_sale.station })
})

test('exports: what is sent to the API', async () => {
    await get_exports('token')
    await get_export_offer('token', 7)
    await make_export_offer('token', { location_id: 1, percent: 85, budget: 2 })
    await stop_export_offer('token', 7)
    await accept_asset_offer('token', 7, [24698])
    expect(client.api_request.mock.calls.map(([url, options]) => [String(url).split('/idle-assets')[1], options.method, options.body])).toEqual([
        ['/exports', undefined, undefined],
        ['/exports/7', undefined, undefined],
        ['/exports', 'POST', { location_id: 1, percent: 85, budget: 2 }],
        ['/exports/7/stop', 'POST', undefined],
        ['/offers/7/accept', 'POST', { type_ids: [24698] }],
    ])
})
