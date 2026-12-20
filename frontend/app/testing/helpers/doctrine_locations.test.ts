import { expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_doctrines: vi.fn(),
    get_locations_by_ids: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/doctrines', () => ({ get_doctrines: api.get_doctrines, get_doctrine_by_id: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/locations', () => ({ get_locations_by_ids: api.get_locations_by_ids }))
vi.mock('@helpers/fetching/ships', () => ({ get_fitting_item: vi.fn() }))

import { fetch_doctrines } from '@helpers/fetching/doctrines'

test('doctrine locations are looked up as the signed-in pilot, so member stagings are named', async () => {
    api.get_doctrines.mockResolvedValue([{
        id: 1, name: 'Doctrine', description: '', type: 'strategic', location_ids: [60003760],
        primary_fittings: [], secondary_fittings: [], support_fittings: [], utility_fittings: [],
        alts_fittings: [], capitals_fittings: [], sig_ids: [],
    }])
    api.get_locations_by_ids.mockResolvedValue([{ location_id: 60003760, location_name: 'Staging' }])

    await fetch_doctrines('pilot-token')

    expect(api.get_locations_by_ids).toHaveBeenCalledWith([60003760], 'pilot-token')
})
