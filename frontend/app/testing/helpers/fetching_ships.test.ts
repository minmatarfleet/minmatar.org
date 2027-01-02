import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Fitting } from '@dtypes/api.minmatar.org'

const { get_ship_info } = vi.hoisted(() => ({ get_ship_info: vi.fn() }))
vi.mock('@helpers/sde/ships', () => ({ get_ship_info }))
vi.mock('@helpers/api.minmatar.org/ships', () => ({ get_fittings: vi.fn() }))

import { get_fitting_item } from '@helpers/fetching/ships'

const fitting = (eft_format:string) => ({
    id: 493,
    name: '[FL33T] Naga Navy Issue',
    ship_id: 95630,
    eft_format,
}) as Fitting

describe('get_fitting_item ship name', () => {
    beforeEach(() => get_ship_info.mockReset())

    it('names a hull the SDE does not have from the fit itself', async () => {
        get_ship_info.mockResolvedValue(null)
        const item = await get_fitting_item(fitting('[Naga Navy Issue, [FL33T] Naga Navy Issue]\r\n\r\nDamage Control II'))
        expect(item.ship_name).toBe('Naga Navy Issue')
    })

    it('prefers the SDE name when it has the hull', async () => {
        get_ship_info.mockResolvedValue({ name: 'Naga', type: 'Attack Battlecruiser', meta: 'Tech I', is_structure: false })
        const item = await get_fitting_item(fitting('[Old Name, Fit]'))
        expect(item.ship_name).toBe('Naga')
        expect(item.ship_type).toBe('Attack Battlecruiser')
    })

    it('shows the error only when the fit names no hull either', async () => {
        get_ship_info.mockResolvedValue(null)
        expect((await get_fitting_item(fitting(''))).ship_name).toBe('[ Error parsing ship name ]')
    })
})
