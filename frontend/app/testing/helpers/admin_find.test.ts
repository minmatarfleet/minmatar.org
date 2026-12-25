import { expect, test } from 'vitest'

import type { ManageSettingFound } from '@dtypes/api.minmatar.org'
import type { AdminNavArea } from '@helpers/admin'
import { found_groups, marked_parts } from '@helpers/admin_find'
import { i18n } from '@helpers/i18n'

const { t } = i18n(new URL('https://my.minmatar.org/admin/'))

const entry = (id: string, label: string, href: string) => ({ id, label, href, active: false })
const AREAS: AdminNavArea[] = [
    { id: 'tribes', label: 'Tribes', icon: 'tribes', href: '/tasks/settings/tribes/', active: false, entries: [] },
    {
        id: 'market', label: 'Market', icon: 'market', active: false,
        entries: [entry('freight_routes', 'Freight', '/market/freight/routes/'), entry('buyback', 'Buyback', '/market/buyback/settings/')],
    },
    { id: 'learning', label: 'Learning', icon: 'learning', active: false, entries: [entry('guides', 'Guides', '/learning/manage/?screen=guides')] },
]
const setting = (screen: string, label: string, value: unknown = null, unit = '', section = ''): ManageSettingFound =>
    ({ screen, label, value, unit, section })
const find = (query: string, ...found: ManageSettingFound[]) => found_groups(AREAS, found, query, t, 'en')

test('settings are under their screen, in the order of the list', () => {
    const groups = find('jita',
        setting('buyback', 'Surplus, share of Jita buy', 70, '%'),
        setting('freight_routes', 'Jita → Amarr', 200, 'ISK per m³', 'routes'),
    )
    expect(groups.map((group) => group.label)).toEqual(['Freight', 'Buyback'])
    expect(groups[0].rows).toEqual([
        { label: 'Jita → Amarr', href: '/market/freight/routes/?section=routes', value: '200', unit: 'ISK per m³' },
    ])
    expect(groups[1].rows[0]).toMatchObject({ value: '70', unit: '%', href: '/market/buyback/settings/' })
})

test('the two ways of a route are one row, with both prices only when they differ', () => {
    const [freight] = find('jita',
        setting('freight_routes', 'Jita → Rens', 300, 'ISK per m³'),
        setting('freight_routes', 'Rens → Jita', 350, 'ISK per m³'),
        setting('freight_routes', 'Jita → Hek', 300, 'ISK per m³'),
        setting('freight_routes', 'Hek → Jita', 300, 'ISK per m³'),
        setting('freight_routes', 'Jita → Agil', 500, 'ISK per m³'),
        setting('freight_routes', 'Agil → Jita', 'Off'),
    )
    expect(freight.rows.map((row) => [row.label, row.value])).toEqual([
        ['Jita ⇄ Rens', '300 / 350'], ['Jita ⇄ Hek', '300'], ['Jita → Agil', '500'], ['Agil → Jita', 'Off'],
    ])
})

test('a screen is found by its own name, also an area that is one screen', () => {
    expect(find('freight')).toEqual([{ id: 'freight_routes', label: 'Freight', href: '/market/freight/routes/', rows: [] }])
    expect(find('tribe').map((group) => group.href)).toEqual(['/tasks/settings/tribes/'])
    expect(find('market')).toEqual([])
})

test('a section is added to an address that already has a query', () => {
    expect(find('x', setting('guides', 'x', null, '', 'a'))[0].rows).toEqual([{ label: 'x', href: '/learning/manage/?screen=guides&section=a' }])
})

test('a list named like its screen is only the screen, and LP prices open on the desk', () => {
    const areas: AdminNavArea[] = [{ id: 'market', label: 'Market', icon: 'market', active: false, entries: [entry('lp_desk', 'LP desk', '/market/lp/desk/')] }]
    const [desk] = found_groups(areas, [setting('lp_desk', 'LP desk'), setting('lp_desk', '24th Imperial Crusade', 900, 'ISK per LP', 'prices')], 'lp', t, 'en')
    expect(desk.rows.map((row) => [row.label, row.href])).toEqual([['24th Imperial Crusade', '/market/lp/desk/?prices']])
})

test('what matched is marked, whatever its case, and symbols are only text', () => {
    expect(marked_parts('In demand, share of Jita buy', 'jita')).toEqual([
        { text: 'In demand, share of ', match: false }, { text: 'Jita', match: true }, { text: ' buy', match: false },
    ])
    expect(marked_parts('Rens (Brutor)', '(')).toEqual([
        { text: 'Rens ', match: false }, { text: '(', match: true }, { text: 'Brutor)', match: false },
    ])
    expect(marked_parts('Rens', '')).toEqual([{ text: 'Rens', match: false }])
})
