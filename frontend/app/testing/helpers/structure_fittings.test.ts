// Structure fits (#3652): Upwell structures are hulls too, with a service rack.
import { BARRAGE, WARRIOR, BARE_STRUCTURE, MARKET_HUB, CLONING_CENTER, EINHERJI, FUEL, FORTIZAR, RIFTER, STRUCTURE_EFT } from './structure_sde'
import { describe, expect, it } from 'vitest'

import { parse_eft_for_render } from '@helpers/fit_parser'
import { parse_eft } from '@helpers/eft'
import { fitting_contents } from '@helpers/fitting_contents'
import { get_ship_hulls, get_ship_info } from '@helpers/sde/ships'
import { useTranslations } from '@i18n/utils'

describe('structure hulls in the SDE', () => {
    it('names a structure and marks it as one', async () => {
        expect(await get_ship_info(FORTIZAR)).toMatchObject({ name: 'Fortizar', type: 'Citadel', is_structure: true })
        expect(await get_ship_info(RIFTER)).toMatchObject({ name: 'Rifter', is_structure: false })
    })

    it('keeps structures out of the hulls a pilot can fly', async () => {
        expect((await get_ship_hulls()).map(hull => hull.name)).toEqual(['Rifter'])
    })
})

describe('parse_eft_for_render on a structure fit', () => {
    it('reads the service rack, with empty slots', async () => {
        const fitting = await parse_eft_for_render(STRUCTURE_EFT)

        expect(fitting?.capabilities.service_slots).toBe(5)
        expect(fitting?.service_slots?.map(module => module?.id ?? null)).toEqual([MARKET_HUB, CLONING_CENTER, null])
        expect(fitting?.high_slots?.map(module => module.name)).toEqual(['Standup Anticapital Missile Launcher I'])
    })

    it('puts fighters and fuel in cargo, not drones', async () => {
        const fitting = await parse_eft_for_render(STRUCTURE_EFT)

        expect(fitting?.drones).toBeUndefined()
        expect(fitting?.cargohold).toEqual([
            { id: EINHERJI, name: 'Standup Einherji I', amount: 6 },
            { id: FUEL, name: 'Nitrogen Fuel Block', amount: 500 },
        ])
    })

    it('does not read a stack as a service module when the rack is left out', async () => {
        const fitting = await parse_eft_for_render(
            '[Fortizar, No services]\n\n\n\nStandup Anticapital Missile Launcher I\n\nStandup M-Set Ammunition Rig I\n\nNitrogen Fuel Block x5',
        )

        expect(fitting?.service_slots ?? []).toEqual([])
        expect(fitting?.cargohold).toEqual([{ id: FUEL, name: 'Nitrogen Fuel Block', amount: 5 }])
    })

    it('rejects a weapon in the service rack', async () => {
        await expect(parse_eft_for_render('[Fortizar, Wrong]\n\n\n\n\n\nStandup Anticapital Missile Launcher I'))
            .rejects.toThrow('is not Service Slot')
    })

    it('gives a ship no service rack', async () => {
        const fitting = await parse_eft_for_render('[Rifter, Test]\n\n\n\n200mm AutoCannon II\n\n\nNitrogen Fuel Block x5')

        expect(fitting?.service_slots).toBeUndefined()
        expect(fitting?.cargohold).toEqual([{ id: FUEL, name: 'Nitrogen Fuel Block', amount: 5 }])
    })

    it('puts the service rack on the ring and the fuel in the hold', async () => {
        const { slots, groups } = await fitting_contents(
            { eft_format: STRUCTURE_EFT, minimum_pod: '', recommended_pod: '' },
            useTranslations('en'),
        )

        expect(slots.some(slot => slot.rack === 'services' && slot.module)).toBe(true)
        expect(groups.map(group => group.name)).toEqual(['Cargo hold'])
    })
})

describe('structure fit edge cases', () => {
    const service_ids = async (eft: string) =>
        (await parse_eft_for_render(eft))?.service_slots?.map(module => module?.id ?? null)
    const hub = (line: string) => `[Fortizar, X]\n\n\n\n\n\n${line}`

    it('parses LF, CRLF and trailing spaces alike', async () => {
        const expected = await parse_eft_for_render(STRUCTURE_EFT)
        const lines = STRUCTURE_EFT.split('\r\n')

        expect(await parse_eft_for_render(lines.join('\n'))).toEqual(expected)
        expect(await parse_eft_for_render(lines.map(line => `${line}  `).join('\r\n'))).toEqual(expected)
    })

    it('reads a lowercase empty service slot as empty', async () => {
        expect(await service_ids(hub('Standup Market Hub I\n[empty service slot]'))).toEqual([MARKET_HUB, null])
    })

    it('keeps an offline service module in the rack', async () => {
        const fitting = await parse_eft_for_render(hub('Standup Market Hub I /OFFLINE'))

        // Same as a ship's offline module: kept in its rack and marked offline.
        expect(fitting?.service_slots).toEqual([expect.objectContaining({ id: MARKET_HUB, name: 'Standup Market Hub I', offline: true })])
    })

    it('keeps a rack that is entirely empty', async () => {
        expect(await service_ids(hub('[Empty Service slot]\n[Empty Service slot]'))).toEqual([null, null])
    })

    it('accepts a header with nothing under it', async () => {
        const fitting = await parse_eft_for_render('[Fortizar, Empty hull]')

        expect(fitting?.capabilities.service_slots).toBe(5)
        expect(fitting?.service_slots ?? []).toEqual([])
    })

    it('puts a single fighter and structure ammo in cargo', async () => {
        const fitting = await parse_eft_for_render('[Fortizar, X]\n\n\n\n\n\n\n\nStandup Einherji I\nBarrage S x10')

        expect(fitting?.service_slots ?? []).toEqual([])
        expect(fitting?.drones).toBeUndefined()
        expect(fitting?.cargohold?.map(item => [item.id, item.amount])).toEqual([[EINHERJI, 1], [BARRAGE, 10]])
    })

    it('gives a structure without service slots no rack', async () => {
        const fitting = await parse_eft_for_render('[Bare Citadel, X]\n\n\n\n\n\nNitrogen Fuel Block x5')

        expect(fitting?.service_slots ?? []).toEqual([])
        expect(fitting?.cargohold?.map(item => item.id)).toEqual([FUEL])
        expect((await get_ship_info(BARE_STRUCTURE))?.is_structure).toBe(true)
    })

    it('leaves a ship with drones alone', async () => {
        const fitting = await parse_eft_for_render('[Rifter, X]\n\n\n\n200mm AutoCannon II\n\n\nWarrior II x5\n\nBarrage S x100')

        expect(fitting?.drones?.map(item => [item.id, item.amount])).toEqual([[WARRIOR, 5]])
        expect(fitting?.cargohold?.map(item => item.id)).toEqual([BARRAGE])
        expect(fitting?.service_slots).toBeUndefined()
    })

    it('does not count an empty service slot as a module when editing', () => {
        const parsed = parse_eft(STRUCTURE_EFT)

        expect(parsed.ship).toBe('Fortizar')
        expect(parsed.modules.map(module => module.name).filter(name => /empty/i.test(name))).toEqual([])
        expect(parsed.cargo.map(item => item.name)).toEqual(['Standup Einherji I', 'Nitrogen Fuel Block'])
    })
})
