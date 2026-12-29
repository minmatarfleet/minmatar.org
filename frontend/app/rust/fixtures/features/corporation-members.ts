import type { CorporationMemberDetails, MemberInsights } from '@dtypes/api.minmatar.org'

/** A roster character on the Members tab, linked and with nothing to report. */
export function roster_member(overrides: Partial<CorporationMemberDetails> & Pick<CorporationMemberDetails, 'character_id' | 'character_name'>): CorporationMemberDetails {
    return {
        user_name: `user-${overrides.character_id}`,
        primary_character_id: overrides.character_id,
        primary_character_name: overrides.character_name,
        registered: true,
        exempt: false,
        esi_suspended: false,
        needs_readd: false,
        token_count: 1,
        token_level: 'Basic',
        minmatar_standing: 4.1,
        fleets_90d: 0,
        kills_90d: 0,
        voice_hours_90d: 0,
        timezone: { brackets: ['EUTZ'], secondary: [], weekend: [], source: 'activity' },
        community_status: 'active',
        can_promote: false,
        corp_joined_at: '2024-08-21T00:00:00Z',
        last_fleet_at: null,
        person_fleets_90d: null,
        weekly_fleets: [],
        top_hull_id: null,
        top_hull_name: null,
        last_mined_at: null,
        mined_m3_90d: null,
        weekly_mined_m3: null,
        mining_days_90d: null,
        mining_fleets_90d: null,
        last_mining_fleet_at: null,
        mining_scope: true,
        buyback_contracts_90d: null,
        buyback_isk_90d: null,
        buyback_m3_90d: null,
        weekly_buyback_isk: null,
        last_buyback_at: null,
        last_active_at: null,
        tribe_groups: [],
        status_history: [],
        trial_ready: false,
        trial_reason: null,
        has_alliance_history: false,
        characters_hidden: false,
        hidden_character_count: 0,
        ...overrides,
    }
}

/** What leadership's insights call answers for an active pilot. */
export function member_insights(overrides: Partial<MemberInsights> = {}): MemberInsights {
    return {
        corporation_ticker: 'FOSFO',
        on_trial: false,
        can_promote: false,
        community_status: 'active',
        status_actions: ['leave', 'alumni'],
        restore_status: null,
        trial: null,
        compare: [
            { signal: 'fleets', tier: 'well_above', percentile: 90 },
            { signal: 'kills', tier: 'below', percentile: 30 },
            { signal: 'voice', tier: 'above', percentile: 70 },
        ],
        academy: false,
        ships: {
            doctrine_fleets: 44,
            helpful_fleets: 42,
            hulls: [
                { ship_type_id: 11400, ship_name: 'Jaguar', count: 42, role: 'primary', helpful: true },
                { ship_type_id: 24696, ship_name: 'Harbinger', count: 2, role: 'off_doctrine', helpful: false },
            ],
        },
        kills: { solo: 49, small_gang: 311, fleet: 1613, losses: 22, top_ship_type_id: 11400, top_ship_name: 'Jaguar', last_kill_at: '2026-12-26T10:00:00Z' },
        ...overrides,
    }
}
