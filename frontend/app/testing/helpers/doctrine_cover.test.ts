// @vitest-environment node
// The doctrine cards showed a logistics ship: the Core list often has those first.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ get_doctrines: vi.fn(), get_doctrine_by_id: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/doctrines', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/doctrines')>()),
    ...api,
}))
vi.mock('@helpers/fetching/ships', () => ({
    get_fitting_item: async ({ id, ship_id, eft_format }: { id: number, ship_id: number, eft_format: string }) =>
        ({ id, ship_id, eft_format, ship_name: eft_format.slice(1).split(',')[0] }),
}))

import DoctrineTile from '@components/blocks/DoctrineTile.astro'
import type { DoctrineType, FittingItem } from '@dtypes/layout_components'
import { doctrine_cover } from '@helpers/doctrine_cover'
import { sort_doctrines } from '@helpers/doctrine_order'
import { fetch_doctrine_covers } from '@helpers/fetching/doctrines'
import { fetch_doctrine_names } from '@helpers/fetching/fleet_schedule'

const fit = (ship_name: string, ship_id: number, doctrine_role: FittingItem['doctrine_role'], ship_type = 'Battleship') =>
    ({ id: ship_id, ship_id, ship_name, ship_type, doctrine_role, eft_format: `[${ship_name}, a fit]` }) as FittingItem

const AUGOROR = fit('Augoror', 625, 'remote-repair', 'Cruiser')
const APOC_NAVY = fit('Apocalypse Navy Issue', 17726, 'damage')
const ABADDON = fit('Abaddon', 24692, 'damage')
const INQUISITOR = fit('Inquisitor', 590, 'remote-repair', 'Frigate')
const THRASHER_FI = fit('Thrasher Fleet Issue', 73794, 'damage', 'Destroyer')
const EXEQUROR = fit('Exequror', 634, 'remote-repair', 'Cruiser')
const HARBINGER = fit('Harbinger', 24696, 'damage', 'Combat Battlecruiser')

const doctrine = (id: number, name: string, ...primary_fittings: FittingItem[]) => ({
    id, name, type: 'non_strategic', description: '', location_ids: [], primary_fittings,
    secondary_fittings: [], support_fittings: [], utility_fittings: [], alts_fittings: [], capitals_fittings: [],
}) as unknown as DoctrineType

const abaddons = doctrine(71, 'Abaddons', AUGOROR, APOC_NAVY, ABADDON)
const destroyers = doctrine(66, 'Artillery Destroyers', INQUISITOR, THRASHER_FI)
const harbingers = doctrine(69, 'Harbingers', EXEQUROR, HARBINGER)

describe('the ship a doctrine is pictured with', () => {
    it('is its damage ship, not the logistics listed before it', () => {
        expect(doctrine_cover(destroyers)?.ship_name).toBe('Thrasher Fleet Issue')
        expect(doctrine_cover(harbingers)?.ship_name).toBe('Harbinger')
    })

    it('is the damage ship the doctrine is named after, when it has several', () => {
        expect(doctrine_cover(abaddons)?.ship_name).toBe('Abaddon')
    })

    it('is never a logistics ship the name happens to hold', () => {
        expect(doctrine_cover(doctrine(1, 'Exequror Harbs', EXEQUROR, HARBINGER))?.ship_name).toBe('Harbinger')
    })

    it('reads the ship from the fit when the API gives no ship name', () => {
        const raw = abaddons.primary_fittings.map(({ ship_name: _, ...rest }) => rest)
        expect(doctrine_cover({ name: 'Abaddons', primary_fittings: raw })?.ship_id).toBe(ABADDON.ship_id)
    })

    it('is the first ship when none does damage, and nothing for an empty list', () => {
        expect(doctrine_cover(doctrine(1, 'Logi', AUGOROR, EXEQUROR))?.ship_name).toBe('Augoror')
        expect(doctrine_cover(doctrine(1, 'Empty'))).toBeUndefined()
    })
})

describe('where it is used', () => {
    it('the card on the doctrine list', async () => {
        const container = await AstroContainer.create()
        const render = (item: DoctrineType) => container.renderToString(DoctrineTile, {
            props: { item: { doctrine: item, ready: true } },
            request: new Request('http://localhost/ships/doctrines/list/'),
        })
        expect(await render(abaddons)).toMatch(/<img[^>]*src="[^"]*\/24692\//)
        // Only a support ship: still pictured.
        expect(await render({ ...doctrine(1, 'Empty'), support_fittings: [HARBINGER] })).toMatch(/<img[^>]*src="[^"]*\/24696\//)
    })

    it('the row of doctrines at the foot of a page', async () => {
        api.get_doctrines.mockResolvedValue([abaddons, destroyers, doctrine(1, 'Empty')])
        const covers = await fetch_doctrine_covers()
        expect(covers.map(({ primary_fittings }) => primary_fittings.map(({ ship_id }) => ship_id)))
            .toEqual([[ABADDON.ship_id], [THRASHER_FI.ship_id], []])
    })

    it('the fleet schedule', async () => {
        api.get_doctrine_by_id.mockResolvedValue(harbingers)
        const names = await fetch_doctrine_names([{ doctrine_id: 69 }] as Parameters<typeof fetch_doctrine_names>[0])
        expect(names[69].ship_id).toBe(HARBINGER.ship_id)
    })

    it('the order of the list: by the size of that ship', () => {
        expect(sort_doctrines([abaddons, harbingers, destroyers]).map(({ name }) => name))
            .toEqual(['Artillery Destroyers', 'Harbingers', 'Abaddons'])
        // Listed by its Exequror, Harbingers came before the cruisers.
        const cruisers = doctrine(68, 'Cruisers', fit('Omen', 2006, 'damage', 'Cruiser'))
        expect(sort_doctrines([harbingers, cruisers]).map(({ name }) => name)).toEqual(['Cruisers', 'Harbingers'])
    })
})
