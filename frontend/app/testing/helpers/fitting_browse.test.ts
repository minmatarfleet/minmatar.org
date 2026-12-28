// Which fits the fittings page lists, and where it opens (#3802).
import { describe, expect, it } from 'vitest'
import type { FittingItem } from '@dtypes/layout_components'
import { browse_areas, browse_fits, browse_shows, browse_sizes, browse_start, download_ids, fittings_xml_url } from '@helpers/fitting_browse'

const t = (key: string) => ({ 'fitting.tag.kite': 'Kite', 'fitting.tag.solo': 'Solo', 'fitting.tag.nullsec': 'Nullsec' })[key] ?? key

let next_id = 0
const fit = (name: string, extra: Partial<FittingItem> = {}) => ({
    id: ++next_id, fitting_name: name, ship_id: 587, ship_name: 'Rifter', ship_type: 'Frigate', tags: [], areas: [], style: null, ...extra,
}) as FittingItem

const names = (fittings: FittingItem[]) => browse_fits(fittings, t).map(({ name }) => name)
const start = (query: string, last?: string) => browse_start(new URLSearchParams(query), last, t)

describe('the order and place of a fit', () => {
    it('puts new player friendly first, then tech 1, then the rest', () => {
        expect(names([
            fit('Wolf', { ship_meta: 'Tech II' }),
            fit('Rifter'),
            fit('Firetail', { ship_meta: 'Faction', tags: ['new_player_friendly'] }),
        ])).toEqual(['Firetail', 'Rifter', 'Wolf'])
    })

    it('lists a fit in every area it has, a structure under Structures and the rest under Other', () => {
        const areas = browse_fits([
            fit('A', { areas: ['solo', 'pve'] }),
            fit('B'),
            fit('C', { areas: ['no_such_area'] }),
            fit('D', { is_structure: true, areas: ['solo'] }),
        ], t).map((item) => item.areas)
        expect(areas).toEqual([['solo', 'pve'], ['other'], ['other'], ['structures']])
    })

    it('offers Other only while a fit is in it', () => {
        const offered = (fittings: FittingItem[]) => browse_areas(browse_fits(fittings, t)).map(({ id }) => id)
        expect(offered([fit('A', { areas: ['solo'] })])).not.toContain('other')
        expect(offered([fit('A', { areas: ['solo'] })])).toContain('structures')
        expect(offered([fit('A')])).toContain('other')
    })

    it('offers four areas in the row and the rest in More', () => {
        const areas = browse_areas(browse_fits([fit('A')], t))
        const ids = (more: boolean) => areas.filter((area) => area.more === more).map(({ id }) => id)
        expect(ids(false)).toEqual(['solo', 'small_gang', 'fleet_composition', 'capitals'])
        expect(areas.map(({ id }) => id)).toEqual([...ids(false), ...ids(true)])
        expect(ids(true)).toEqual(['faction_warfare', 'industry', 'exploration', 'pve', 'structures', 'other'])
    })
})

describe('ship sizes', () => {
    const many = (count: number, extra: Partial<FittingItem> = {}) => Array.from({ length: count }, (_, i) => fit(`Fit ${i}`, { areas: ['solo'], ...extra }))

    it('are offered with counts once an area has many fits of more than one size', () => {
        const fits = browse_fits([...many(12), ...many(1, { ship_type: 'Cruiser' })], t)
        expect(browse_sizes(fits, 'solo')).toEqual([{ size: 'frigate', count: 12 }, { size: 'cruiser', count: 1 }])
        expect(browse_sizes(fits, 'pve')).toEqual([])
    })

    it('are left out for few fits, one size, or a hull without a size', () => {
        expect(browse_sizes(browse_fits([...many(11), ...many(1, { ship_type: 'Cruiser' })], t), 'solo')).toEqual([])
        expect(browse_sizes(browse_fits(many(20), t), 'solo')).toEqual([])
        expect(browse_sizes(browse_fits([...many(12), ...many(1, { ship_type: 'Cruiser' }), ...many(1, { ship_type: 'Mystery' })], t), 'solo')).toEqual([])
    })
})

describe('what is shown', () => {
    const [kite] = browse_fits([fit('Arty Wolf', { ship_name: 'Wolf', ship_type: 'Assault Frigate', areas: ['solo'], style: 'kite', tags: ['solo', 'kite'] })], t)

    it('follows the area and the size', () => {
        expect(browse_shows(kite, { area: 'solo', size: null, query: '' })).toBe(true)
        expect(browse_shows(kite, { area: 'solo', size: 'cruiser', query: ' ' })).toBe(false)
        expect(browse_shows(kite, { area: 'pve', size: null, query: '' })).toBe(false)
        expect(browse_shows(kite, { area: null, size: null, query: '' })).toBe(false)
    })

    it('searches every area, for every word in any order', () => {
        for (const query of ['kite frigate', 'FRIGATE  arty', 'solo wolf'])
            expect(browse_shows(kite, { area: 'pve', size: 'cruiser', query }), query).toBe(true)
        expect(browse_shows(kite, { area: 'solo', size: null, query: 'kite cruiser' })).toBe(false)
    })
})

describe('the download', () => {
    it('links the given fits, or every fit', () => {
        expect(fittings_xml_url([4, 12])).toBe('/api/fittings/fittings.xml?ids=4&ids=12')
        expect(fittings_xml_url()).toBe('/api/fittings/fittings.xml')
    })

    it('leaves structures out', () => {
        const fits = browse_fits([fit('Kite', { id: 1, areas: ['solo'] }), fit('Home', { id: 2, is_structure: true })], t)
        expect(download_ids(fits)).toEqual([1])
    })
})

describe('where the page opens', () => {
    it('asks on a first visit, then opens on the last pick', () => {
        expect(start('')).toEqual({ area: null, query: '' })
        expect(start('', 'pve')).toEqual({ area: 'pve', query: '' })
        expect(start('area=solo', 'pve')).toEqual({ area: 'solo', query: '' })
        expect(start('area=nonsense', 'nonsense')).toEqual({ area: null, query: '' })
    })

    it('still understands the links from before', () => {
        expect(start('tag=faction_warfare')).toEqual({ area: 'faction_warfare', query: '' })
        expect(start('ship_type=structures')).toEqual({ area: 'structures', query: '' })
        expect(start('tag=nullsec')).toEqual({ area: null, query: 'Nullsec' })
        expect(start('ship_type=Assault+Frigate', 'solo')).toEqual({ area: 'solo', query: 'Assault Frigate' })
        expect(start('tag=-1&ship_type=-1', 'solo')).toEqual({ area: 'solo', query: '' })
        expect(start('q=+rifter+&tag=solo')).toEqual({ area: 'solo', query: 'rifter' })
    })
})
