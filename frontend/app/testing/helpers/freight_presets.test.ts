// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { amamake_destinations, freight_presets, freight_systems } from '../../rust/fixtures/features/freight'

vi.mock('@helpers/sde/map', () => ({
    get_system_security: vi.fn(async () => 0.4),
}))

vi.mock('@helpers/api.minmatar.org/freights', () => ({
    get_contracts: vi.fn(),
    get_freight_destinations: vi.fn(async () => amamake_destinations),
    get_freight_quote_options: vi.fn(async () => ({ corporations: [], can_mark_urgent: false, express_fee: 0, express_expiration_days: 1, express_days_to_complete: 1 })),
    get_freight_systems: vi.fn(async () => freight_systems),
    get_freight_presets: vi.fn(),
}))

const api = await import('@helpers/api.minmatar.org/freights')
const { fetch_freight_calculator } = await import('@helpers/fetching/freights')
const presets = vi.mocked(api.get_freight_presets)

beforeEach(() => {
    presets.mockReset()
})

describe('fetch_freight_calculator presets', () => {
    it('opens with the alliance presets', async () => {
        presets.mockResolvedValue(freight_presets)
        const data = await fetch_freight_calculator('token', null)
        expect(data.presets).toEqual(freight_presets)
        expect(presets).toHaveBeenCalledWith('token')
    })

    it('opens without presets when they fail to load', async () => {
        presets.mockRejectedValue(new Error('down'))
        vi.spyOn(console, 'log').mockImplementation(() => {})
        const data = await fetch_freight_calculator('token', null)
        expect(data.presets).toEqual([])
        expect(data.from.system_id).toBe(30000142)
    })
})
