import { describe, expect, test } from 'vitest'
import type { DoctrineSkillPlans } from '@dtypes/api.minmatar.org'
import type { DoctrineType, FittingItem } from '@dtypes/layout_components'
import type { FleetCompositionEntry } from '@helpers/api.minmatar.org/fleets'
import { best_state, doctrine_groups, doctrine_viewer, ship_look, ship_titles, short_fit_name, viewer_fit } from '@helpers/doctrine_groups'
import { composition_groups, entry_look, listed_once, ship_mark } from '@helpers/fleet_ships'
import { useTranslations } from '@i18n/utils'

const t = useTranslations('en')

const fit = (id: number, extra: Partial<FittingItem> = {}): FittingItem => ({
    id, fitting_name: `[FL33T] Fit ${id}`, fitting_type: '', ship_type: 'Battleship', ship_name: `Hull ${id}`, ship_id: id, eft_format: '', ...extra,
})

const doctrine = (lists: Partial<DoctrineType>): DoctrineType => ({
    id: 1, name: 'D', type: 'strategic', description: '', created_at: new Date(0), updated_at: new Date(0), location_ids: [],
    primary_fittings: [], secondary_fittings: [], support_fittings: [], utility_fittings: [], alts_fittings: [], capitals_fittings: [], ...lists,
})

const pilot = (name: string, state: 'ready' | 'can_fly' | 'not_yet' | 'unrated', missing = 0) => ({
    character_id: 1, name, rated: state !== 'unrated', ready: state === 'ready', unlocked: state === 'ready' || state === 'can_fly',
    missing: Array.from({ length: missing }, (_, index) => ({ name: `Skill ${index}` })),
}) as DoctrineSkillPlans['fittings'][number]['characters'][number]

const ids = (fittings: { id: number }[]) => fittings.map(({ id }) => id)

describe('a doctrine by fleet role', () => {
    test("roles in the guides' order, core ships first and Academy last, then capital classes and alts", () => {
        const groups = doctrine_groups(doctrine({
            support_fittings: [fit(3, { doctrine_role: 'remote-repair' }), fit(4, { doctrine_role: 'damage' })],
            primary_fittings: [fit(1, { doctrine_role: 'damage' })],
            secondary_fittings: [fit(2, { doctrine_role: 'damage' })],
            capitals_fittings: [
                fit(10), fit(11, { capital_class: 'dread' }), fit(12, { capital_class: 'dread', capital_order: 'secondary' }),
                fit(13, { capital_class: 'fax' }), fit(14, { capital_class: 'dread', capital_order: 'primary' }),
            ],
            alts_fittings: [fit(9)],
        }))
        expect(groups.map((group) => [group.key, ids(group.fittings)])).toEqual([
            ['damage', [1, 4, 2]], ['remote-repair', [3]], ['dread', [14, 12, 11]], ['fax', [13]], ['capitals', [10]], ['alts', [9]],
        ])
        expect(groups.map(({ guide_slug }) => guide_slug)).toEqual(['damage-guide', expect.any(String), 'dreadnought-guide', 'force-auxiliary-carrier-guide', null, null])
    })

    test('a capital outside the capitals list still goes under its class, an alt stays an alt', () => {
        const groups = doctrine_groups(doctrine({
            primary_fittings: [fit(1, { doctrine_role: 'damage', capital_class: 'dread' })],
            alts_fittings: [fit(2, { capital_class: 'dread' })],
        }))
        expect(groups.map((group) => [group.key, ids(group.fittings)])).toEqual([['dread', [1]], ['alts', [2]]])
    })

    test("a fit without a role still shows, and one listed twice shows once as everyone's", () => {
        const groups = doctrine_groups(doctrine({
            support_fittings: [fit(5), fit(6, { doctrine_role: 'fleet-support' })],
            secondary_fittings: [fit(6, { doctrine_role: 'fleet-support' }), fit(7, { doctrine_role: 'fleet-support' })],
        }))
        expect(groups).toHaveLength(1)
        expect(groups[0].key).toBe('fleet-support')
        expect(groups[0].fittings.map(({ id, academy, academy_only }) => [id, academy, academy_only]))
            .toEqual([[5, false, false], [6, true, false], [7, true, true]])
    })

    test('a doctrine with no fits has no groups', () => {
        expect(doctrine_groups(doctrine({}))).toEqual([])
    })
})

describe('the viewer', () => {
    test('their closest pilot counts, and one whose skills were never read says nothing', () => {
        expect(best_state([pilot('A', 'not_yet', 1), pilot('B', 'can_fly', 9), pilot('C', 'ready')])).toBe('ready')
        expect(best_state([pilot('A', 'not_yet'), pilot('B', 'unrated')])).toBe('not_yet')
        expect(best_state([pilot('A', 'unrated')])).toBeNull()
        expect(best_state([])).toBeNull()
    })

    test('signed out, or when the check failed, is a member nothing is known about', () => {
        expect(doctrine_viewer(null)).toEqual({ academy: false, states: new Map(), srp: new Map() })
    })

    test('members leave Academy ships, and never lose one of their own to its skills', () => {
        const viewer = { academy: false, states: new Map([[1, 'not_yet' as const]]), srp: new Map() }
        expect(viewer_fit(fit(1), viewer)).toBe('open')
        expect(viewer_fit(fit(2, { academy: true, academy_only: true }), viewer)).toBe('academy_only')
        expect(viewer_fit(fit(2, { academy: true }), viewer)).toBe('open')
    })

    test("academy pilots leave what they can't fly yet, never their own ships or unchecked ones", () => {
        const viewer = { academy: true, states: new Map([[1, 'not_yet' as const], [2, 'not_yet' as const], [3, 'can_fly' as const]]), srp: new Map() }
        expect(viewer_fit(fit(1), viewer)).toBe('cant_fly_yet')
        expect(viewer_fit(fit(2, { academy: true }), viewer)).toBe('open')
        expect(viewer_fit(fit(3), viewer)).toBe('open')
        expect(viewer_fit(fit(4), viewer)).toBe('open')
    })
})

describe("a ship's outline", () => {
    test("red only for the capital to bring first, green only for the viewer's Academy ships", () => {
        expect(ship_look(false, 'primary', 'open')).toEqual({ tone: 'primary', label: 'primary', faded: false })
        expect(ship_look(false, 'secondary', 'open')).toEqual({ tone: 'plain', label: 'secondary', faded: false })
        expect(ship_look(false, null, 'open')).toEqual({ tone: 'plain', label: null, faded: false })
        expect(ship_look(true, null, 'open')).toEqual({ tone: 'academy', label: 'academy', faded: false })
        expect(ship_look(true, null, 'academy_only')).toEqual({ tone: 'academy-faded', label: 'academy', faded: true })
        // Out of the pilot's reach: the order still shows, without the color.
        expect(ship_look(false, 'primary', 'cant_fly_yet')).toEqual({ tone: 'plain', label: 'primary', faded: true })
    })

    test('a hull there twice is told apart by its fits', () => {
        const titles = ship_titles([fit(1, { ship_id: 9, ship_name: 'Apostle' }), fit(2, { ship_id: 9, ship_name: 'Apostle' }), fit(3)])
        expect([...titles.values()]).toEqual(['Fit 1', 'Fit 2', 'Hull 3'])
    })
})

test('the alliance tag is dropped from a fit name, never the whole name', () => {
    expect(short_fit_name('[FL33T] AC Tempest')).toBe('AC Tempest')
    expect(short_fit_name('AC Tempest')).toBe('AC Tempest')
    expect(short_fit_name('[FL33T]')).toBe('[FL33T]')
})

describe("a fleet's ships by fleet role", () => {
    const entry = (key: string, role: string, extra: Partial<FleetCompositionEntry> = {}) =>
        ({ key, role, ship_group: 'Battleship', doctrine_role: null, ...extra }) as FleetCompositionEntry

    test("the headings are the doctrine page's, with the Academy last in each", () => {
        const groups = composition_groups([
            entry('f:1', 'capitals', { ship_group: 'Dreadnought', capital_class: 'dread' }),
            entry('f:6', 'capitals', { ship_group: 'Dreadnought', capital_class: 'dread', capital_order: 'primary' }),
            entry('f:7', 'capitals', { ship_group: 'Titan' }),
            entry('f:2', 'alts'),
            entry('f:8', 'secondary', { doctrine_role: 'remote-repair' }),
            entry('f:3', 'support', { doctrine_role: 'remote-repair' }),
            entry('f:4', 'primary', { doctrine_role: 'damage' }),
            entry('f:5', 'primary', { doctrine_role: 'damage', ship_group: 'Force Auxiliary', capital_class: 'fax' }),
        ], t)
        expect(groups.map(({ title, entries }) => [title, entries.map(({ key }) => key)])).toEqual([
            ['Damage', ['f:4']],
            ['Remote Repair', ['f:3', 'f:8']],
            ['Dreads', ['f:6', 'f:1']],
            ['FAX', ['f:5']],
            ['Capitals', ['f:7']],
            ['Alts', ['f:2']],
        ])
    })

    test("a ship listed for the Academy and for everyone is there once, as everyone's", () => {
        expect(listed_once([entry('f:1', 'secondary'), entry('f:1', 'support'), entry('f:2', 'secondary')]).map(({ key, role }) => [key, role]))
            .toEqual([['f:1', 'support'], ['f:2', 'secondary']])
    })

    test('outlines and marks match the doctrine page', () => {
        expect(ship_mark(entry('a', 'capitals', { capital_order: 'primary' }), t)).toBe('Primary')
        expect(ship_mark(entry('b', 'secondary'), t)).toBe('Minmatar Fleet Academy')
        expect(ship_mark(entry('c', 'support'), t)).toBeNull()
        expect(entry_look(entry('d', 'secondary', { viewer_fit: 'academy_only' })).tone).toBe('academy-faded')
        expect(entry_look(entry('e', 'primary', { viewer_fit: 'cant_fly_yet' })).faded).toBe(true)
    })
})
