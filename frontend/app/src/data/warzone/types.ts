export type WarzoneMilitiaId = 'minmatar' | 'amarr' | 'gallente' | 'caldari' // pragma: allowlist secret

/** A system holder, including the pirate insurgencies that can take a system. */
export type WarzoneHolderId = WarzoneMilitiaId | 'angel' | 'guristas'

export type WarzoneZoneId = 'amarr-minmatar' | 'gallente-caldari' // pragma: allowlist secret

export type WarzoneMilitiaScoreboard = {
    militia: WarzoneMilitiaId
    occupancy_net: number
    systems_held: number
    enlisted_pilots: number
    enlisted_pilots_label: string
    active_pilots: number
    active_pilots_label: string
    /** Month-over-month change in active pilots (optional trend indicator). */
    active_pilots_vs?: number
    /** Warzone killmails the militia was on this month (full period). */
    kills: number
    /** Month-over-month change in kills (optional trend indicator). */
    kills_vs?: number
    victory_points_last_week: number
    victory_points_last_week_label: string
}

export type WarzoneFightPin = {
    system: string
    date_label: string
    dek: string
    ships: number
    isk_label: string
    vs_last_month: number
    links: readonly { href: string; label: string }[]
}

export type WarzoneOccupancyChange = {
    date_label: string
    system: string
    taken_by: WarzoneHolderId
    /** Who held it before this flip. Omitted on older issues; the other militia is assumed. */
    previous_owner?: WarzoneHolderId | null
    ships: number
    vs_last_month: number
    isk_label: string
    holds_today: WarzoneHolderId
    dotlan_href: string
    zkill_href: string
}

export type WarzoneTrafficRow = {
    system: string
    system_id?: number
    href: string | null
    front: string
    ships: number
    vs_last_month: number
    isk?: number
    isk_label: string
    holds_today: WarzoneHolderId
}

export type WarzoneFrontCard = {
    name: string
    regions: string
    occupancy_label: string
    ships: number
    ships_label: string
    /** Month-over-month change in ships destroyed on this front (optional). */
    ships_vs?: number
    hottest_system: string
    dek: string
}

export type WarzoneFocusLink = {
    href: string
    label: string
}

export type WarzoneEngagementSlice = {
    label: string
    value: number
}

export type WarzonePilot = {
    characterId: number
    name: string
    killmails: number
    /** Alliance name, or corporation name when the pilot has no alliance. */
    affiliation: string
    affiliation_id: number
    affiliation_kind: 'alliance' | 'corporation'
    /** Pilot was not active in the warzone the prior month. */
    is_new?: boolean
}

export type WarzonePilotBoard = {
    title: string
} & Partial<Record<WarzoneMilitiaId, readonly WarzonePilot[]>> // pragma: allowlist secret

export type WarzoneShip = {
    typeId: number
    name: string
    count: number
}

export type WarzoneShipBoard = {
    title: string
    ships: readonly WarzoneShip[]
}

export type WarzoneGroup = {
    id: number
    kind: 'alliance' | 'corporation'
    name: string
    killmails: number
    /** Month-over-month percentage change in killmails; null when new (no baseline). */
    killmails_pct?: number | null
    /** Rank change vs prior month's board (positive = moved up); null when off it. */
    rank_delta?: number | null
    /** Group was not on the prior month's board (new entrant to the leaderboard). */
    new_to_board?: boolean
    /** Group did not appear in the warzone the prior month. */
    is_new?: boolean
    isk_destroyed: number
    ships_lost: number
    militia: WarzoneMilitiaId | null
    /** Display faction: 'Minmatar', 'Amarr', 'Angel Cartel', 'Guristas', or 'Neutral'. */
    faction: string
    /** Dominant faction id (empire or pirate), or null if none. */
    faction_id: number | null
    /** Share of the group's kills this month that happened in the warzone. */
    fw_share: number
    /** Pilots in the group today (ESI member_count, summed over an alliance's corps); absent on older issues. */
    pilots?: number | null
}

export type WarzoneInvolvementStep = {
    title: string
    text: string
    href: string
    label: string
}

export type WarzoneMethodologyEntry = {
    label: string
    text: string
}

export type WarzoneIssue = {
    slug: string
    /** Which faction-warfare warzone this issue covers. Defaults to the Amarr–Minmatar zone. */ // pragma: allowlist secret
    zone?: WarzoneZoneId
    /**
     * Month-over-month arrows. False for the first issue of a zone, which has
     * no prior month to compare.
     */
    show_deltas?: boolean
    permalink_path: string
    cover_image: string
    published_at: Date
    period_utc: string
    /** Short name of the month being compared against, e.g. "June". */
    previous_period_label: string
    esi_as_of: string
    who_won: string
    opening: string
    sampled_ships: number
    sampled_isk: number
    /** Month-over-month change in sampled ships / ISK destroyed (optional trend). */
    sampled_ships_vs?: number
    sampled_isk_vs?: number
    focus_name?: string
    occupancy_changes: number
    occupancy_net_amarr: number
    systems_that_moved: number
    occupancy_dek: string
    scoreboard: readonly WarzoneMilitiaScoreboard[]
    fights: readonly WarzoneFightPin[]
    occupancy: readonly WarzoneOccupancyChange[]
    system_stats: { system: string, isk: number }[]
    traffic: readonly WarzoneTrafficRow[]
    traffic_footnote: string
    /** Subtitle of the Two fronts section. Defaults to "almost all of the fighting was on one of them". */
    fronts_dek?: string
    fronts: readonly WarzoneFrontCard[]
    focus?: {
        title: string
        window_label: string
        dek: readonly string[]
        ships: number
        isk: number
        unique_pilots: number
        flip_label: string
        minmatar_pilots: number
        minmatar_ships: number
        amarr_pilots: number
        amarr_ships: number
        amarr_isk: number
        minmatar_isk: number
        other_ships: number
        other_isk: number
        engagement_mix: readonly WarzoneEngagementSlice[]
        small_gang_kills: number
        closing: string
        links: readonly WarzoneFocusLink[]
        /** Internal path or external URL for the "read the full report" button. */
        campaign_path: string
        /** Optional override for the focus-section dek (defaults to a siege line). */
        section_dek?: string
        /** Optional override for the focus CTA button label. */
        cta_label?: string
    }
    fleet: {
        tracked_fleets: number
        untracked_forms_lower_bound: number
        largest_public_pickup: number
        dek: string
    }
    pilots: {
        /** Where the boards come from and what they cover. */
        scope: string
        boards: readonly WarzonePilotBoard[]
    }
    top_ships: {
        boards: readonly WarzoneShipBoard[]
    }
    groups: {
        scope: string
        rows: readonly WarzoneGroup[]
    }
    get_involved: {
        steps: readonly WarzoneInvolvementStep[]
        actions: readonly WarzoneFocusLink[]
        /** Guide slugs from the learning catalog, in display order. */
        featured_guides: readonly string[]
    }
    methodology: readonly WarzoneMethodologyEntry[]
}
