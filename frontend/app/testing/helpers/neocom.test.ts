import { expect, test } from 'vitest'

import { get_neocom_sections, lit_section } from '@helpers/neocom'
import type { GateContext } from '@helpers/gates'

const same_path = (path: string) => path

function gates(overrides: Partial<GateContext> = {}): GateContext {
    return {
        user_id: null,
        features: [],
        legacy_permissions: [],
        is_superuser: false,
        gate_source: 'features',
        is_alliance_member: false, led_corporations: [], led_tribe_groups: [],
        ...overrides,
    }
}

const RATTINI = { corporation_id: 98726134, name: 'Rattini Tribe' } as GateContext['led_corporations'][number]

const keys = (context: GateContext, page = '/') =>
    get_neocom_sections(context, page, same_path).map((section) => section.key)

const active = (context: GateContext, page: string) =>
    get_neocom_sections(context, page, same_path).filter((section) => section.active).map((section) => section.key)

test('a CEO who can view fleets sees every section, in menu order', () => {
    expect(keys(gates({ user_id: 1, is_superuser: true, gate_source: 'legacy', led_corporations: [RATTINI] }))).toEqual([
        'alliance', 'corporation', 'fleets', 'ships', 'learning', 'market', 'industry', 'universe',
    ])
})

test('Your corporation is only for pilots who lead one', () => {
    expect(keys(gates())).not.toContain('corporation')
})

test('Fleets follows the fleets gate', () => {
    expect(keys(gates({ user_id: 1, gate_source: 'legacy' }))).not.toContain('fleets')
})

test('loyalty points light Market, not Industry', () => {
    expect(active(gates(), '/industry/loyalty/offers/')).toEqual(['market'])
    expect(active(gates(), '/industry/orders/')).toEqual(['industry'])
})

test('a page of the corporation they lead lights Your corporation, not Alliance', () => {
    const context = gates({ led_corporations: [RATTINI] })
    const path = get_neocom_sections(context, '/', same_path).find((section) => section.key === 'corporation')!.href
    expect(active(context, path)).toEqual(['corporation'])
    expect(active(context, '/alliance/corporations/')).toEqual(['alliance'])
})

test('the home page lights nothing', () => {
    expect(active(gates(), '/')).toEqual([])
})

test('every page outside its own section lights the one it belongs to (#4122)', () => {
    const everyone = gates({ user_id: 1, is_superuser: true, gate_source: 'legacy' })
    const belongs = {
        alliance: ['/brand/', '/posts/trash/', '/media/submit/', '/surveys/', '/newsletter/', '/warzone/yc128-10/', '/amamake-market/'],
        fleets: ['/campaigns/hek/', '/brs/new/', '/voice/'],
        ships: ['/assets/corporation/'],
        learning: ['/guides/'],
        universe: ['/structures/1/', '/intel/tutorial/', '/universe/affiliations/', '/dscan/abc/'],
    }
    for (const [section, pages] of Object.entries(belongs))
        for (const page of pages) expect(active(everyone, page), page).toEqual([section])
})

test('the path of a corporation they lead starts at Alliance', () => {
    const context = gates({ led_corporations: [RATTINI] })
    const path = get_neocom_sections(context, '/', same_path).find((section) => section.key === 'corporation')!.href
    expect(lit_section(get_neocom_sections(context, path, same_path))?.key).toBe('alliance')
    expect(lit_section(get_neocom_sections(context, '/tasks/', same_path))).toBeUndefined()
})
