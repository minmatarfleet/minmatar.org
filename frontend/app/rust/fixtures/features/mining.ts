import type { MiningGoals, MiningMonth } from '@dtypes/api.minmatar.org'

const pilot = (user_id: number, name: string) => ({ user_id, name, character_id: null })
const row = (user_id: number, name: string, value: number) => ({ ...pilot(user_id, name), value })

/** A member on 25 December, with the approved mockup's numbers. */
export const mining_member: MiningMonth = {
    month: '2026-12',
    as_of: '2026-12-25',
    warming: false,
    total_m3: 112_700_000,
    same_days_previous_m3: 87_100_000,
    goal: { m3: 220_000_000, status: 'confirmed' },
    next_fleet: { id: 1, start_time: '2026-12-26T18:00:00Z', fc_name: 'Anka Threll' },
    can_manage: false,
    you: {
        character_id: 1,
        grant_character_id: null,
        user_id: 99,
        mined_m3: 1_800_000,
        previous_m3: 2_400_000,
        previous_same_days_m3: 1_500_000,
        buyback_m3: 1_300_000,
        fleets_led: 0,
        fleets_joined: 4,
        has_mining_access: true,
        characters_counted: 1,
        characters_total: 1,
        uncounted_names: [],
        places: { mined: 17, buyback: 12, fleets_led: null },
    },
    lists: {
        mined: [row(1, 'Vex Harkonen', 9_400_000), row(2, 'Tira Solenne', 8_100_000), row(3, 'Dorn Kavari', 6_600_000), row(4, 'Mel Ostrakon', 5_200_000), row(5, 'Juno Ferrat', 4_900_000)],
        buyback: [row(2, 'Tira Solenne', 7_700_000), row(1, 'Vex Harkonen', 6_000_000), row(6, 'Sable Ruun', 4_400_000), row(5, 'Juno Ferrat', 3_100_000), row(7, 'Orin Vasquel', 2_800_000)],
        fleets_led: [row(3, 'Dorn Kavari', 11), row(1, 'Vex Harkonen', 7), row(8, 'Anka Threll', 4), row(4, 'Mel Ostrakon', 3), row(6, 'Sable Ruun', 1)],
        improved: [row(9, 'Pell Amaranth', 640_000), row(10, 'Kesh Vantor', 510_000), row(99, 'You', 400_000)],
        first_fleet: [
            { ...pilot(11, 'Ilo Brandt'), value: '2026-12-12' },
            { ...pilot(12, 'Nyx Corrigan'), value: '2026-12-19' },
            { ...pilot(13, 'Rhea Dunmar'), value: '2026-12-23' },
        ],
    },
}

/** December confirmed, January waiting for a chief. */
export const mining_goals: MiningGoals = {
    goals: [
        { month: '2026-12', goal_m3: 220_000_000, proposed_m3: 200_000_000, reasoning: '', status: 'confirmed' },
        { month: '2027-01', goal_m3: null, proposed_m3: 225_000_000, reasoning: 'October 231M, November 215M, December on track for 140M. Middle month 215M, plus 5% = 225M.', status: 'proposed' },
    ],
}

export const mining_goals_empty: MiningGoals = {
    goals: [{ month: '2027-01', goal_m3: null, proposed_m3: null, reasoning: '', status: null }],
}
