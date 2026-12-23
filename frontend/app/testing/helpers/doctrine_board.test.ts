import { describe, expect, test } from 'vitest'
import type { DoctrineBoard } from '@dtypes/api.minmatar.org'
import type { DoctrineType, DoctrineTypes, FittingItem } from '@dtypes/layout_components'
import { doctrine_places, search_entry } from '@helpers/doctrine_board'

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
            ['home', 'Amamake', [[1, true]]], ['elsewhere', null, [[2, null]]],
        ])
    })

    test('no doctrines, no places', () => {
        expect(doctrine_places([], null)).toEqual([])
    })
})

test('the search looks through every ship once, the shortest name first', () => {
    const entry = search_entry(doctrine(1, 'strategic', {
        name: 'TFIs', primary_fittings: [fit(5, 'Typhoon Fleet Issue')], support_fittings: [fit(6, 'Typhoon')],
        capitals_fittings: [fit(7, 'Archon')], alts_fittings: [fit(6, 'Typhoon')],
    }))
    expect(entry).toEqual({ name: 'tfis', ships: [[7, 'archon'], [6, 'typhoon'], [5, 'typhoon fleet issue']] })
})
