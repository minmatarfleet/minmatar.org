import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@helpers/api.minmatar.org/fleets', () => ({
    get_fleet_by_id: vi.fn(),
    get_fleet_access: vi.fn(),
    get_fleets_v3: vi.fn(),
    get_fleets_metrics: vi.fn(),
    get_fleet_commander_metrics: vi.fn(),
    get_fleet_users: vi.fn(),
}))
vi.mock('@helpers/fetching/characters', () => ({
    get_user_character: vi.fn(),
    get_users_character: vi.fn(),
}))
vi.mock('@helpers/fetching/doctrines', () => ({ fetch_doctrine_by_id: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/campaigns', () => ({ get_campaign: vi.fn() }))
vi.mock('@helpers/api.eveonline/routes', () => ({ get_route: vi.fn() }))
vi.mock('@helpers/sde/map', () => ({ get_system_sun_type_id: vi.fn(async () => 45041) }))
vi.mock('@helpers/date', () => ({ time_diff_text: vi.fn() }))

import { get_route } from '@helpers/api.eveonline/routes'
import { group_members_by_location } from '@helpers/fetching/fleets'

const AMAMAKE = 30002537
const MEMBER = {
    character_id: 1,
    character_name: 'Pilot',
    ship_type_id: 587,
    ship_type_name: 'Rifter',
    solar_system_id: 30002538,
    solar_system_name: 'Vard',
}

describe('group_members_by_location', () => {
    beforeEach(() => {
        vi.clearAllMocks()
    })

    it('counts jumps from the route ESI returns', async () => {
        vi.mocked(get_route).mockResolvedValue([30002538, AMAMAKE])

        const [group] = await group_members_by_location([MEMBER], AMAMAKE)

        expect(get_route).toHaveBeenCalledWith(30002538, AMAMAKE)
        expect(group.jumps).toBe(1)
    })

    it('shows no route without asking ESI when the staging system is unknown', async () => {
        // A fleet location that is not a system name gives no staging id; ESI answers 400 for /route/x/null.
        const [group] = await group_members_by_location([MEMBER], null)

        expect(get_route).not.toHaveBeenCalled()
        expect(group.jumps).toBe(-1)
    })

    it('shows no route without asking ESI when a member has no system', async () => {
        const [group] = await group_members_by_location([{ ...MEMBER, solar_system_id: null as unknown as number }], AMAMAKE)

        expect(get_route).not.toHaveBeenCalled()
        expect(group.jumps).toBe(-1)
    })

    it('shows no route instead of failing when ESI rejects the route', async () => {
        vi.mocked(get_route).mockRejectedValue(new Error('Error fetching route: HTTP error! Status: 400'))

        const groups = await group_members_by_location([MEMBER, { ...MEMBER, character_id: 2, solar_system_id: AMAMAKE, solar_system_name: 'Amamake' }], AMAMAKE)

        expect(groups.map(group => group.jumps)).toEqual([-1, -1])
    })

    it('shows no route when ESI finds none', async () => {
        vi.mocked(get_route).mockResolvedValue([])

        const [group] = await group_members_by_location([MEMBER], AMAMAKE)

        expect(group.jumps).toBe(-1)
    })
})
