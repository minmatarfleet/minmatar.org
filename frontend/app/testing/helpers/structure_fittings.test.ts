// Structure fits (#3652): Upwell structures are hulls too, with a service rack.
import { MARKET_HUB, CLONING_CENTER, EINHERJI, FUEL, FORTIZAR, RIFTER, STRUCTURE_EFT } from './structure_sde'
import { describe, expect, it } from 'vitest'

import { parse_eft_for_render } from '@helpers/fit_parser'
import { fitting_render_groups } from '@helpers/fitting_render_groups'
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

    it('shows the service rack as its own group', async () => {
        const groups = await fitting_render_groups(
            { eft_format: STRUCTURE_EFT, minimum_pod: '', recommended_pod: '' },
            useTranslations('en'),
        )

        expect(groups.filter(group => group.modules.length > 0).map(group => group.name)).toEqual(['High Power', 'Rig Slot', 'Service Slots', 'Cargo Hold'])
    })
})
