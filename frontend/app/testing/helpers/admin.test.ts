import { expect, test } from 'vitest'

import { admin_nav, can_open_admin, has_own_nav, on_admin_page } from '@helpers/admin'
import type { GateContext } from '@helpers/gates'
import { i18n } from '@helpers/i18n'

const { t } = i18n(new URL('https://my.minmatar.org/admin/'))
const same_path = (path: string) => path

const RATTINI = { corporation_id: 98726134, name: 'Rattini Tribe' } as GateContext['led_corporations'][number]
const CARRIERS = { group_id: 12, tribe_id: 3, name: 'Capitals / Carriers' }

function gates(overrides: Partial<GateContext> = {}): GateContext {
    return {
        user_id: 1,
        features: [],
        legacy_permissions: [],
        is_superuser: false,
        gate_source: 'features',
        led_corporations: [],
        led_tribe_groups: [],
        is_alliance_member: false,
        ...overrides,
    }
}

const superuser = gates({ is_superuser: true, gate_source: 'legacy' })
const areas = (context: GateContext, current = {}, waiting = 0) => admin_nav(context, t, same_path, current, waiting)

test('a pilot with nothing to manage has no Admin', () => {
    expect(can_open_admin(gates())).toBe(false)
    expect(areas(gates())).toEqual([])
})

test('a signed-out visitor has no Admin, whatever the gates say', () => {
    expect(can_open_admin(gates({ user_id: null, is_superuser: true, gate_source: 'legacy' }))).toBe(false)
})

test('leading a corporation or a tribe group is enough to open Admin', () => {
    expect(can_open_admin(gates({ led_corporations: [RATTINI] }))).toBe(true)
    expect(can_open_admin(gates({ led_tribe_groups: [CARRIERS] }))).toBe(true)
})

test('a superuser sees the ten areas in the order of the design', () => {
    expect(areas(superuser).map((area) => area.label)).toEqual([
        'Corporations', 'Tribes', 'Fleets', 'Ships', 'Market', 'Industry', 'Learning', 'Content', 'Pilots', 'Site', 'Changes',
    ])
})

test('someone with one screen sees only its area and Changes, open on that screen', () => {
    const [market, ...others] = areas(gates({ features: ['freight.manage'] }), { screen: 'freight_routes' })
    expect(others.map((area) => area.id)).toEqual(['changes'])
    expect(market.active).toBe(true)
    expect(market.entries.map(({ id, href, active }) => ({ id, href, active }))).toEqual([
        { id: 'freight_routes', href: '/market/freight/routes/', active: true },
    ])
})

test('a site screen and a corporation go in the areas together', () => {
    const list = areas(gates({ features: ['freight.manage'], led_corporations: [RATTINI] }))
    expect(list.map((area) => area.id)).toEqual(['corporations', 'market', 'changes'])
    expect(list[0].entries[0]).toMatchObject({ label: 'Rattini Tribe', href: '/admin/corporations/98726134/' })
})

test('a CEO or chief with nothing else gets their own corporation and groups with their sections', () => {
    const list = areas(
        gates({ led_corporations: [RATTINI], led_tribe_groups: [CARRIERS] }),
        { corporation_id: 98726134, section: 'requirements' },
    )
    expect(list.map((area) => area.label)).toEqual(['Rattini Tribe', 'Capitals / Carriers', 'Changes'])
    expect(list.map((area) => area.active)).toEqual([true, false, false])
    expect(has_own_nav(gates({ led_corporations: [RATTINI] }))).toBe(true)
    expect(has_own_nav(superuser)).toBe(false)
    expect(list[0].entries.filter((entry) => entry.active).map((entry) => entry.href)).toEqual([
        '/admin/corporations/98726134/?section=requirements',
    ])
    expect(list[1].entries[0].href).toMatch(/^\/admin\/tribes\/3\/12\/\?section=/)
})

test('a corporation someone does not lead is lit under "All corporations"', () => {
    const [corporations] = areas(superuser, { corporation_id: 1 })
    expect(corporations.entries.filter((entry) => entry.active).map((entry) => entry.id)).toEqual(['corporations'])
})

test('settings screens count as Admin at their own address, and pages beside them do not', () => {
    expect(on_admin_page('/admin/', same_path)).toBe(true)
    expect(on_admin_page('/market/freight/routes/', same_path)).toBe(true)
    expect(on_admin_page('/market/freight/routes', same_path)).toBe(true)
    expect(on_admin_page('/market/freight/', same_path)).toBe(false)
    expect(on_admin_page('/learning/', same_path)).toBe(false)
})

test('a superuser gets the tribe groups they are a chief of under Tribes', () => {
    const tribes = areas(gates({ is_superuser: true, gate_source: 'legacy', led_tribe_groups: [CARRIERS] }), { tribe_group_id: 12 })[1]
    expect(tribes.entries[0]).toMatchObject({ label: 'Capitals / Carriers', href: '/admin/tribes/3/12/', active: true })
})

test('Changes is last, and lit only when it is open', () => {
    const last = (current = {}) => areas(gates({ led_tribe_groups: [CARRIERS] }), current).at(-1)
    expect(last()).toMatchObject({ id: 'changes', href: '/admin/changes/', active: false, apart: 'last' })
    expect(last({ changes: true })?.active).toBe(true)
})

test('To approve is first with its count, and only while something waits', () => {
    const chief = gates({ led_tribe_groups: [CARRIERS] })
    expect(areas(chief).some((area) => area.id === 'approve')).toBe(false)
    expect(areas(chief, { approve: true }, 3)[0]).toMatchObject({ id: 'approve', href: '/admin/approve/', count: 3, active: true })
    // Someone with nothing in Admin gets no list for it either: a request they asked for has its own link.
    expect(areas(gates({}), {}, 3)).toEqual([])
})

test('only superusers get Assistants', () => {
    const has = (context: GateContext) => areas(context).some((area) => area.entries.some((entry) => entry.href === '/admin/assistants/'))
    expect(has(gates({ is_superuser: true, gate_source: 'legacy' }))).toBe(true)
    expect(has(gates({ features: ['tasks.manage'], gate_source: 'features' }))).toBe(false)
})
