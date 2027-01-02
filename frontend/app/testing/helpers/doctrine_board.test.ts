import { describe, expect, test } from 'vitest'
import type { DoctrineBoard } from '@dtypes/api.minmatar.org'
import type { DoctrineType, DoctrineTypes, FittingItem } from '@dtypes/layout_components'
import { doctrine_places, doctrine_tabs, each_doctrine_once } from '@helpers/doctrine_board'

const fit = (ship_id: number, ship_name: string) => ({ id: ship_id, ship_id, ship_name, fitting_name: ship_name, ship_type: 'Cruiser' }) as FittingItem
const doctrine = (id: number, type: DoctrineTypes = 'non_strategic', extra: Partial<DoctrineType> = {}): DoctrineType => ({
    id, name: `Doctrine ${id}`, type, description: '', created_at: new Date(0), updated_at: new Date(0), location_ids: [],
    primary_fittings: [fit(id, `Hull ${id}`)], secondary_fittings: [], support_fittings: [], utility_fittings: [], alts_fittings: [], capitals_fittings: [], ...extra,
})
const listed = (places: ReturnType<typeof doctrine_places>) => places.map(({ kind, name, items }) => [kind, name, items.map(({ doctrine, ready }) => [doctrine.id, ready])])

describe('the doctrines by place', () => {
    test('keeps the places as the backend gives them, strategic ones first in each', () => {
        const board: DoctrineBoard = { places: [
            { kind: 'deployed', name: 'Providence', doctrines: [{ doctrine_id: 1, ready: false }] },
            { kind: 'home', name: 'Amamake', doctrines: [{ doctrine_id: 2, ready: null }, { doctrine_id: 3, ready: true }] },
        ] }
        expect(listed(doctrine_places([doctrine(1), doctrine(2), doctrine(3, 'strategic')], board))).toEqual([
            ['deployed', 'Providence', [[1, false]]],
            ['home', 'Amamake', [[3, true], [2, null]]],
        ])
    })

    test('without a board every doctrine is listed, with no state and no place named', () => {
        expect(listed(doctrine_places([doctrine(1), doctrine(2)], null))).toEqual([['home', null, [[1, null], [2, null]]]])
    })

    test("one the board doesn't have yet is still listed, and one that is gone is not", () => {
        const board: DoctrineBoard = { places: [{ kind: 'home', name: 'Amamake', doctrines: [{ doctrine_id: 1, ready: true }, { doctrine_id: 9, ready: true }] }] }
        expect(listed(doctrine_places([doctrine(1), doctrine(2)], board))).toEqual([
            ['home', 'Amamake', [[1, true], [2, null]]],
        ])
    })

    test('a doctrine flown from two places is in both, and once in the row of doctrines', () => {
        const board: DoctrineBoard = { places: [
            { kind: 'deployed', name: 'Providence', doctrines: [{ doctrine_id: 1, ready: true }] },
            { kind: 'deployed', name: 'Assah', doctrines: [{ doctrine_id: 1, ready: true }] },
            { kind: 'home', name: 'Amamake', doctrines: [{ doctrine_id: 1, ready: true }, { doctrine_id: 2, ready: false }] },
        ] }
        const places = doctrine_places([doctrine(1), doctrine(2)], board)
        expect(listed(places)).toEqual([
            ['deployed', 'Providence', [[1, true]]], ['deployed', 'Assah', [[1, true]]], ['home', 'Amamake', [[1, true], [2, false]]],
        ])
        expect(listed(each_doctrine_once(places))).toEqual([['deployed', 'Providence', [[1, true]]], ['home', 'Amamake', [[2, false]]]])
    })

    test("one the board doesn't have yet gets the home tab when only a deployment is listed", () => {
        const board: DoctrineBoard = { places: [{ kind: 'deployed', name: null, doctrines: [{ doctrine_id: 1, ready: null }] }] }
        expect(listed(doctrine_places([doctrine(1), doctrine(2)], board))).toEqual([['deployed', null, [[1, null]]], ['home', null, [[2, null]]]])
    })

    test('no doctrines, no places', () => {
        expect(doctrine_places([], null)).toEqual([])
    })
})

describe('the tabs', () => {
    const place = (kind: 'deployed' | 'home', name: string) => ({ kind, name, items: [] })
    const places = [place('deployed', 'Providence'), place('deployed', 'Assah'), place('home', 'Amamake')]

    test('each place has its own, and none of them names it in the address', () => {
        expect(doctrine_tabs(places, null).tabs.map(({ id }) => id)).toEqual(['deployed', 'deployed-2', 'home'])
    })

    test('the asked one is open, or the first when there is no such tab', () => {
        expect(doctrine_tabs(places, 'home').open?.place.name).toBe('Amamake')
        expect(doctrine_tabs(places, 'deployed-2').open?.place.name).toBe('Assah')
        for (const asked of [null, '', 'assah']) expect(doctrine_tabs(places, asked).open?.place.name).toBe('Providence')
        expect(doctrine_tabs(places.slice(2), 'deployed').open?.place.name).toBe('Amamake')
        expect(doctrine_tabs([], 'home').open).toBeUndefined()
    })
})
