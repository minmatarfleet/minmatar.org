// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { amamake_destinations, freight_popular_routes, freight_systems } from '../../rust/fixtures/features/freight'

vi.mock('@helpers/sde/map', () => ({
    get_system_security: vi.fn(async () => 0.4),
}))

vi.mock('@helpers/api.minmatar.org/freights', () => ({
    get_contracts: vi.fn(),
    get_freight_destinations: vi.fn(async () => amamake_destinations),
    get_freight_quote_options: vi.fn(async () => ({ corporations: [], can_mark_urgent: false, express_fee: 0, express_expiration_days: 1, express_days_to_complete: 1 })),
    get_freight_systems: vi.fn(async () => freight_systems),
    get_freight_popular_routes: vi.fn(),
}))

const api = await import('@helpers/api.minmatar.org/freights')
const { fetch_freight_calculator } = await import('@helpers/fetching/freights')
const popular = vi.mocked(api.get_freight_popular_routes)

beforeEach(() => {
    popular.mockReset()
})

describe('fetch_freight_calculator popular routes', () => {
    it('opens with the popular routes', async () => {
        popular.mockResolvedValue(freight_popular_routes)
        const data = await fetch_freight_calculator('token', null)
        expect(data.popular).toEqual(freight_popular_routes)
        expect(popular).toHaveBeenCalledWith('token')
    })

    it('opens without popular routes when they fail to load', async () => {
        popular.mockRejectedValue(new Error('down'))
        vi.spyOn(console, 'log').mockImplementation(() => {})
        const data = await fetch_freight_calculator('token', null)
        expect(data.popular).toEqual([])
        expect(data.from.system_id).toBe(30000142)
    })
})
