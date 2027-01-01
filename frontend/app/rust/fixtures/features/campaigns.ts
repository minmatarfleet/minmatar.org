// Fixtures for the Campaigns feature blocks (Features/Campaigns/*).
// Typed with the API types, so `npm run check` fails when the API changes and a fixture no longer fits.
import type {
    CampaignBattle,
    CampaignBattleDay,
    CampaignStructureLoss,
    CampaignWar,
    CampaignPeople,
    CampaignDetail,
    CampaignFitting,
    CampaignLeaderboardRow,
    CampaignCorporationLeaderboardRow,
    CampaignListItem,
    CampaignParty,
    CampaignPhase,
    CampaignRole,
    CampaignRoleMember,
    CampaignRoleSuggestion,
    CampaignRoleSuggestions,
    CampaignCoordinator,
    CampaignRosterCorporation,
    CampaignSite,
    CampaignStructure,
    CampaignSystemSummary,
    CampaignTotals,
    Stagings,
} from '@dtypes/api.minmatar.org'
import type { CampaignStat } from '@components/blocks/CampaignStatBar.astro'
import type { SystemCardInfo } from '@dtypes/layout_components'

const HOUR = 3_600_000
const DAY = 24 * HOUR
const iso = (offset_ms: number) => new Date(Date.now() + offset_ms).toISOString()

// XFadeScroll's Alpine data (`edge_fade`) comes from the site's footer scripts, which Storybook does not load.
// DataGrid scrolls inside XFadeScroll, so every story that renders a grid needs this shim (as DataGrid.stories.ts does).
export const ensure_edge_fade = () => {
    const w = globalThis as any
    if (w.edge_fade) return
    w.edge_fade = () => ({
        init() {
            const el = (this as any).$el as HTMLElement
            const update = () => {
                el.classList.toggle('fade-start', el.scrollLeft > 0)
                el.classList.toggle('fade-end', el.scrollLeft + el.clientWidth < el.scrollWidth - 1)
            }
            update()
            if (typeof ResizeObserver !== 'undefined') new ResizeObserver(update).observe(el)
            el.addEventListener('scroll', update, { passive: true })
        },
    })
}

// ---------------------------------------------------------------------------
// Parties
// ---------------------------------------------------------------------------

const party = (id: number, name: string, ticker: string, kind: CampaignParty['kind'], side: CampaignParty['side']): CampaignParty => ({
    id, name, ticker, kind, side,
    character_id: null,
    corporation_id: kind === 'corporation' ? id : null,
    alliance_id: kind === 'alliance' ? id : null,
    faction_id: kind === 'faction' ? id : null,
})

export const amarr_empire = party(500003, 'Amarr Empire', '', 'faction', 'enemy')
export const minmatar_republic = party(500002, 'Minmatar Republic', '', 'faction', 'ally')
export const snuffed_out = party(99002685, 'Snuffed Out', 'SNUFF', 'alliance', 'enemy')
export const hostile_parties: CampaignParty[] = [
    snuffed_out,
    party(98700001, 'Clan Vanguard of Amarr', 'CVA', 'alliance', 'enemy'),
    party(98700002, 'Holy Amarrian Defense Order', 'HADO', 'corporation', 'enemy'),
    party(98700003, 'Fourth Hostile Bloc Member', 'FHBM', 'corporation', 'enemy'),
]
export const allied_parties: CampaignParty[] = [
    party(99011978, 'Minmatar Fleet Alliance', 'FL33T', 'alliance', 'ally'),
    party(98726134, 'Rattini Tribe', 'A-RAT', 'corporation', 'ally'),
    party(98700004, 'Republic Fleet Auxiliary', 'RFA', 'corporation', 'ally'),
    party(98700005, 'Fourth Friendly Corporation', 'FFC', 'corporation', 'ally'),
]

// ---------------------------------------------------------------------------
// Systems (from rust/fixtures/sde.json)
// ---------------------------------------------------------------------------

const trend = (values: number[]) => values.map((v, i) => ({
    captured_at: iso(-(values.length - i) * 6 * HOUR),
    contested_percent: v,
    victory_points: Math.round(v * 30),
}))

const system = (over: Partial<CampaignSystemSummary> & Pick<CampaignSystemSummary, 'id' | 'name' | 'solar_system_id'>): CampaignSystemSummary => ({
    role: 'Frontline',
    goal: 'Hold the line',
    priority: 'medium',
    is_fw_objective: true,
    contested_percent: 42,
    contested_change_24h: 3,
    victory_points: 1260,
    victory_points_threshold: 3000,
    operational_state: 'vulnerable',
    contested_updated_at: iso(-12 * 60_000),
    advantage_updated_at: iso(-40 * 60_000),
    occupier_faction_id: 500002,
    owner_faction_id: 500002,
    advantage_basis: 'reading',
    advantage_source: 'pilot',
    advantage_our_pct: 58,
    advantage_enemy_pct: 42,
    advantage_net_pct: 16,
    advantage_age_minutes: 40,
    advantage_is_stale: false,
    kills_24h: 31,
    losses_24h: 14,
    kills_change_24h: 6,
    trend: trend([30, 33, 37, 39, 42]),
    status_chip: 'gaining',
    ...over,
})

export const campaign_systems: CampaignSystemSummary[] = [
    system({ id: 1, name: 'Amamake', solar_system_id: 30002537, role: 'Staging', goal: 'Keep the freeport and the complexes ours', priority: 'high', contested_percent: 61, status_chip: 'holding' }),
    system({ id: 2, name: 'Auga', solar_system_id: 30002542, role: 'Frontline', goal: 'Flip Auga before downtime', priority: 'high', contested_percent: 78, contested_change_24h: 11, status_chip: 'gaining' }),
    system({ id: 3, name: 'Huola', solar_system_id: 30003067, goal: 'Deny Amarr advantage', priority: 'medium', contested_percent: 24, contested_change_24h: -5, victory_points: 480, status_chip: 'losing', occupier_faction_id: 500003 }),
    system({ id: 4, name: 'Vard', solar_system_id: 30002538, goal: 'Support', priority: 'low', is_fw_objective: false, contested_percent: null, contested_change_24h: null, victory_points: null, victory_points_threshold: null, advantage_basis: 'unknown', advantage_source: 'manager', advantage_our_pct: null, advantage_enemy_pct: null, advantage_net_pct: null, advantage_age_minutes: null, advantage_updated_at: null, contested_updated_at: null, trend: [], status_chip: 'holding' }),
]

// ---------------------------------------------------------------------------
// Campaign list items (CampaignCard)
// ---------------------------------------------------------------------------

const list_item = (over: Partial<CampaignListItem> & Pick<CampaignListItem, 'id' | 'slug' | 'name'>): CampaignListItem => ({
    undisclosed: false,
    short_code: 'AMA',
    tagline: 'Keep Amamake free and the complexes cycling.',
    kind: 'faction_warfare',
    status: 'active',
    start_at: iso(-12 * DAY),
    end_at: iso(16 * DAY),
    cover_image_url: '',
    systems: campaign_systems,
    areas: [],
    parties: [amarr_empire, minmatar_republic],
    structures_remaining: 0,
    structures_destroyed: 0,
    next_timer_at: null,
    pilots: 412,
    kills: 1904,
    isk_destroyed: 128_400_000_000,
    ...over,
})

export const active_faction_warfare = list_item({
    id: 1, slug: 'amamake-defense', name: 'Amamake Defense',
    parties: [amarr_empire, ...allied_parties.slice(0, 1)],
})
export const active_strategic = list_item({
    id: 3, slug: 'snuffed-out-sovereignty', name: 'Operation Hostile Takeover', short_code: 'OHT',
    kind: 'strategic',
    tagline: 'Strip Snuffed Out of the Vard-Auga structure chain.',
    parties: [...hostile_parties, ...allied_parties],
    structures_remaining: 7, structures_destroyed: 3,
    next_timer_at: iso(26 * HOUR),
})
export const upcoming_campaign = list_item({
    id: 4, slug: 'huola-recapture', name: 'Huola Recapture', short_code: 'HUO',
    status: 'scheduled',
    tagline: 'Opens when the next warzone tick lands.',
    start_at: iso(5.5 * DAY), end_at: iso(33 * DAY),
    pilots: 0, kills: 0, isk_destroyed: 0,
})
/** An undisclosed campaign as a member gets it: a start time and nothing else. */
export const undisclosed_campaign = list_item({
    id: 0, slug: 'a1b2c3d4e5f6', name: 'Upcoming Campaign', short_code: '',
    undisclosed: true, kind: '', status: 'scheduled', tagline: '',
    start_at: iso(7 * DAY), end_at: iso(7 * DAY),
    systems: [], parties: [], pilots: 0, kills: 0, isk_destroyed: 0,
})
export const launching_campaign = list_item({
    id: 5, slug: 'vard-pickets', name: 'Vard Pickets', short_code: 'VAR',
    status: 'draft',
    start_at: iso(-HOUR), end_at: iso(14 * DAY),
    pilots: 0, kills: 0, isk_destroyed: 0,
})
export const completed_campaign = list_item({
    id: 6, slug: 'amamake-defense-october', name: 'Amamake Defense (October)', short_code: 'AMA',
    status: 'completed',
    start_at: iso(-60 * DAY), end_at: iso(-30 * DAY),
    kills: 6120, isk_destroyed: 512_000_000_000,
})
export const long_name_campaign = list_item({
    id: 7, slug: 'long-named-campaign',
    name: 'The Grand Combined Minmatar and Republic Fleet Joint Defense of the Heimatar and Metropolis Frontier Systems',
    tagline: 'A very long tagline that goes on to describe every single objective the leadership wants the whole alliance to understand before undocking, in a single paragraph.',
    parties: [
        party(98700010, 'The Imperial Amarrian Domain Combined Fleet Command', 'THEIMPERIAL', 'alliance', 'enemy'),
        party(98700011, 'Minmatar Republic Fleet Joint Command Allies', 'MR', 'alliance', 'ally'),
    ],
})
export const bare_campaign = list_item({
    id: 8, slug: 'bare', name: 'Bare Campaign', tagline: '', parties: [],
    cover_image_url: 'https://images.evetech.net/types/587/render?size=512',
})

// ---------------------------------------------------------------------------
// Campaign detail
// ---------------------------------------------------------------------------

export const campaign_totals: CampaignTotals = {
    pilots: 412, kills: 1904, losses: 633, isk_destroyed: 128_400_000_000, isk_lost: 41_200_000_000,
    complexes: 288, advantage_sites: 74, advantage_generated: 5120, structure_kills: 12, capital_kills: 2,
    structures_destroyed: 3, structures_remaining: 7, active_today: 96,
}

export const campaign_detail = (over: Partial<CampaignDetail> = {}): CampaignDetail => ({
    id: 1, slug: 'amamake-defense', name: 'Amamake Defense', short_code: 'AMA',
    undisclosed: false, redacted: false, viewer_role: 'member', coordination_ready: false, coordinator_scopes: [],
    tagline: 'Keep Amamake free and the complexes cycling.',
    description_md: '', cover_image_url: '',
    kind: 'faction_warfare', status: 'active',
    start_at: iso(-12 * DAY), end_at: iso(16 * DAY),
    commander_order_text: '', commander_order_is_draft: false,
    systems: campaign_systems, areas: [], parties: [amarr_empire, minmatar_republic],
    structures: [], fittings: [],
    totals: campaign_totals,
    standing_fleet_up: false, standing_fleet_members: 0, standing_fleet_boss: null,
    // The faction_warfare preset (backend campaigns.models.FEATURE_PRESETS).
    features: {
        weekly_progress: true, structures: false, timers: false, theater: true,
        fleets: true, destruction: false, pilots: true,
    },
    paused_at: null,
    ...over,
})

// ---------------------------------------------------------------------------
// Leaderboards
// ---------------------------------------------------------------------------

const PILOTS: [number, string][] = [
    [2112954532, "Kel'dar Atram"],
    [2112954533, 'Vorlak Hegen'],
    [2112954534, 'Sabrina Thule'],
    [2112954535, 'Orin Skarsgaard'],
    [2112954536, 'Tahlia Brinn'],
    [2112954537, 'Dagr Vollmer'],
    [2112954538, 'Hesper Okonjo'],
    [2112954539, 'Ragnar Estevan'],
    [2112954540, 'Ilsa Ketterick'],
    [2112954541, 'Bjorn Aldaris'],
    [2112954542, 'Maren Quillfeather'],
    [2112954543, 'Torvald Rensfield'],
    [2112954544, 'Yara Dunmoor'],
    [2112954545, 'Cassian Verrelli'],
    [2112954546, 'Nils Heimdahl'],
    [2112954547, 'Odessa Marrowind'],
    [2112954548, 'Pelle Anscombe'],
    [2112954549, 'Rurik Valdane'],
    [2112954550, 'Sunniva Torsdal'],
    [2112954551, 'Eirik Jamaroth'],
]

export const leaderboard_rows = (count: number, top = 87): CampaignLeaderboardRow[] =>
    PILOTS.slice(0, count).map(([character_id, character_name], i) => ({
        rank: i + 1,
        user_id: 1000 + i,
        character_id,
        character_name,
        value: Math.max(1, Math.round(top * Math.pow(0.82, i))),
    }))

export const leaderboard_busy: CampaignLeaderboardRow[] = leaderboard_rows(20)
export const leaderboard_podium: CampaignLeaderboardRow[] = leaderboard_rows(3, 41)
export const leaderboard_single: CampaignLeaderboardRow[] = leaderboard_rows(1, 12)
export const leaderboard_empty: CampaignLeaderboardRow[] = []
export const leaderboard_edge: CampaignLeaderboardRow[] = [
    { rank: 1, user_id: 1, character_id: 2112954532, character_name: "Kel'dar Atram", value: 64 },
    { rank: 2, user_id: 2, character_id: null, character_name: '', value: 40 },
    { rank: 3, user_id: 3, character_id: 2112954533, character_name: 'Maximilian Bartholomew-Featherstonehaugh the Third of Heimatar', value: 31 },
    { rank: 4, user_id: 4, character_id: 2112954534, character_name: 'Zed', value: 0 },
]

export const corporation_rows: CampaignCorporationLeaderboardRow[] = [
    { rank: 1, corporation_id: 98726134, corporation_name: 'Rattini Tribe', pilots: 63, value: 482 },
    { rank: 2, corporation_id: 98700004, corporation_name: 'Republic Fleet Auxiliary', pilots: 41, value: 317 },
    { rank: 3, corporation_id: 98700020, corporation_name: 'Tribal Liberation Front Veterans', pilots: 28, value: 240 },
    { rank: 4, corporation_id: 98700021, corporation_name: 'Sebiestor Welfare Reserve', pilots: 19, value: 151 },
    { rank: 5, corporation_id: 98700022, corporation_name: 'Krusual Frontier Scouts', pilots: 12, value: 96 },
    { rank: 6, corporation_id: 98700023, corporation_name: 'Brutor Rifters Club', pilots: 7, value: 44 },
    { rank: 7, corporation_id: null, corporation_name: '', pilots: 1, value: 3 },
]

export const corporation_roster: CampaignRosterCorporation[] = [
    { corporation_id: 98726134, corporation_name: 'Rattini Tribe', pilots: 63, active_pilots: 51, kills: 612, losses: 188, isk_destroyed: 41_300_000_000, complexes: 96, advantage_sites: 24, fleets_attended: 301, last_active_day: iso(-HOUR).slice(0, 10) },
    { corporation_id: 98700004, corporation_name: 'Republic Fleet Auxiliary', pilots: 41, active_pilots: 29, kills: 388, losses: 121, isk_destroyed: 27_800_000_000, complexes: 71, advantage_sites: 18, fleets_attended: 214, last_active_day: iso(-DAY).slice(0, 10) },
    { corporation_id: 98700020, corporation_name: 'Tribal Liberation Front Veterans', pilots: 28, active_pilots: 6, kills: 140, losses: 71, isk_destroyed: 9_100_000_000, complexes: 22, advantage_sites: 3, fleets_attended: 88, last_active_day: iso(-6 * DAY).slice(0, 10) },
    { corporation_id: null, corporation_name: '', pilots: 2, active_pilots: 0, kills: 0, losses: 0, isk_destroyed: 0, complexes: 0, advantage_sites: 0, fleets_attended: 0, last_active_day: null },
]

// ---------------------------------------------------------------------------
// Sites
// ---------------------------------------------------------------------------

const site = (i: number, over: Partial<CampaignSite>): CampaignSite => ({
    id: i,
    occurred_at: iso(-i * 47 * 60_000),
    site_kind: 'complex',
    amount_lp: 0,
    system: 'Amamake',
    character_id: PILOTS[i % PILOTS.length][0],
    character_name: PILOTS[i % PILOTS.length][1],
    plex_class: '',
    plex_size: '',
    confidence: '',
    ...over,
})

export const sites_typical: CampaignSite[] = [
    site(1, { system: 'Amamake', plex_size: 'Medium', amount_lp: 36_000, plex_class: 'Defensive', confidence: 'high' }),
    site(2, { system: 'Auga', plex_size: 'Small', amount_lp: 9_000, plex_class: 'Offensive', confidence: 'medium' }),
    site(3, { system: 'Huola', site_kind: 'advantage_site' }),
    site(4, { system: 'Vard', site_kind: 'propaganda_beacon' }),
    site(5, { system: 'Amamake', site_kind: 'rendezvous_point' }),
    site(6, { system: 'Auga', site_kind: 'supply_cache' }),
    site(7, { system: 'Huola', site_kind: 'listening_outpost' }),
    site(8, { system: 'Vard', site_kind: 'battlefield' }),
    site(9, { system: 'Amamake', amount_lp: 1_240, confidence: 'low' }),
]

export const sites_busy: CampaignSite[] = Array.from({ length: 25 }, (_, i) =>
    site(i + 1, i % 3 === 0
        ? { system: ['Amamake', 'Auga', 'Huola', 'Vard'][i % 4], site_kind: 'advantage_site' }
        : { system: ['Amamake', 'Auga', 'Huola', 'Vard'][i % 4], plex_size: ['Small', 'Medium', 'Large'][i % 3], amount_lp: [9_000, 36_000, 90_000][i % 3], plex_class: 'Defensive', confidence: 'high' }))

export const sites_edge: CampaignSite[] = [
    site(1, { character_id: null, character_name: '', site_kind: 'unmapped_site_kind', system: 'Amamake' }),
    site(2, { character_name: 'Maximilian Bartholomew-Featherstonehaugh the Third of Heimatar', plex_size: 'Large', amount_lp: 90_000 }),
]

// ---------------------------------------------------------------------------
// Structures
// ---------------------------------------------------------------------------

const structure = (id: number, over: Partial<CampaignStructure>): CampaignStructure => ({
    id,
    name: `Amamake - Structure ${id}`,
    structure_type: 'astrahus',
    type_id: null,
    solar_system_id: 30002537,
    system_name: 'Amamake',
    corporation_id: 98700001,
    corporation_name: 'Clan Vanguard of Amarr',
    alliance_id: 99002685,
    alliance_name: 'Snuffed Out',
    related_alliance_id: null,
    related_alliance_name: '',
    owner_alliance_id: 99002685,
    owner_alliance_ticker: 'SNUFF',
    affiliation: 'hostile',
    status: 'anchored',
    source: 'recon',
    fitting: '',
    reinforce_hour: null,
    timer_id: null,
    timer_at: null,
    destroyed_at: null,
    killmail_id: null,
    ...over,
})

export const structures_typical: CampaignStructure[] = [
    structure(1, { name: 'Amamake - Freeport', structure_type: 'azbel', affiliation: 'friendly', corporation_name: 'Rattini Tribe', alliance_name: 'Minmatar Fleet Alliance', owner_alliance_id: 99011978, owner_alliance_ticker: 'MINMATAR', fitting: 'Market + Cap Ship Assembly' }),
    structure(2, { name: 'Auga - Forward Keep', structure_type: 'fortizar', system_name: 'Auga', solar_system_id: 30002542, status: 'reinforced', reinforce_hour: 18, timer_at: iso(30 * HOUR), related_alliance_name: 'Clan Vanguard of Amarr', fitting: 'Doomsday' }),
    structure(3, { name: 'Vard - Jump Gate', structure_type: 'ansiblex_jump_gate', system_name: 'Vard', solar_system_id: 30002538, status: 'anchored', reinforce_hour: 3 }),
    structure(4, { name: 'Huola - Old Keep', structure_type: 'astrahus', system_name: 'Huola', solar_system_id: 30003067, status: 'destroyed', destroyed_at: iso(-2 * DAY), killmail_id: 123456789 }),
    structure(5, { name: 'Amamake - Moon Drill', structure_type: 'metenox_moon_drill', affiliation: 'neutral', corporation_name: '', alliance_name: '', owner_alliance_id: null, owner_alliance_ticker: '', status: 'unanchored' }),
]

export const structures_single: CampaignStructure[] = [structures_typical[1]]

export const structures_busy: CampaignStructure[] = Array.from({ length: 14 }, (_, i) =>
    structure(i + 10, {
        name: `${['Amamake', 'Auga', 'Huola', 'Vard'][i % 4]} - Citadel ${i + 1}`,
        system_name: ['Amamake', 'Auga', 'Huola', 'Vard'][i % 4],
        structure_type: ['astrahus', 'raitaru', 'athanor', 'tatara', 'azbel'][i % 5],
        affiliation: (['hostile', 'friendly', 'neutral'] as const)[i % 3],
        status: (['anchored', 'reinforced', 'destroyed', 'unanchored'] as const)[i % 4],
        reinforce_hour: i % 2 === 0 ? (i * 3) % 24 : null,
        timer_at: i % 4 === 1 ? iso((i + 3) * HOUR) : null,
        destroyed_at: i % 4 === 2 ? iso(-i * HOUR) : null,
        fitting: i % 5 === 0 ? 'Standup fit' : '',
    }))

export const structures_edge: CampaignStructure[] = [
    structure(30, {
        name: 'Amamake - A Structure With An Extraordinarily Long Name That Keeps Going And Going',
        corporation_name: 'The Imperial Amarrian Domain Combined Fleet Command Holdings',
        related_alliance_name: 'Minmatar Republic Fleet Joint Command Allies International',
        reinforce_hour: 0,
        timer_at: iso(4 * HOUR),
    }),
    structure(31, { name: 'Unknown Deployable', structure_type: 'mystery_deployable', type_id: 35840 }),
]

// ---------------------------------------------------------------------------
// Fittings
// ---------------------------------------------------------------------------

const fitting = (id: number, order: number, ship_name: string, role_label: string, srp_eligible = true, fitting_id = 9000 + id): CampaignFitting => ({
    id, fitting_id, name: `${ship_name} - ${role_label || 'Fleet'}`, ship_name, role_label, srp_eligible, order,
    enabled: true, ship_id: null, doctrine_id: null, doctrine_name: '',
})

export const fittings_typical: CampaignFitting[] = [
    fitting(1, 1, 'Hurricane Fleet Issue', 'DPS'),
    fitting(2, 2, 'Scimitar', 'Logistics'),
    fitting(3, 3, 'Sabre', 'Interdictor', false),
    fitting(4, 4, 'Rifter', 'Academy Frigate'),
    fitting(5, 5, 'Vagabond', ''),
]

export const fittings_single: CampaignFitting[] = [fitting(1, 1, 'Stabber Fleet Issue', 'Logi Anchor')]

export const fittings_edge: CampaignFitting[] = [
    fitting(1, 1, 'Typhoon', 'Doctrine Battleship With A Remarkably Long Role Label Nobody Asked For'),
    fitting(2, 2, 'Muninn', '', true),
    { id: 3, fitting_id: 0, name: 'Broken link', ship_name: 'Ghost', role_label: 'Hidden because no fitting id', srp_eligible: true, order: 3, enabled: true, ship_id: null, doctrine_id: null, doctrine_name: '' },
]

// ---------------------------------------------------------------------------
// SystemCard
// ---------------------------------------------------------------------------

export const system_cards: Record<string, SystemCardInfo> = {
    amamake: { system_name: 'Amamake', system_id: 30002537, sun_type_id: 3802, distance_yl: 0, region_name: 'Heimatar', constellation_name: 'Hed', security: 0.4388, moons_count: 11, progress: 61 },
    auga: { system_name: 'Auga', system_id: 30002542, sun_type_id: 45039, distance_yl: 0.42, region_name: 'Heimatar', constellation_name: 'Hed', security: 0.3855, moons_count: 7, progress: 78 },
    huola: { system_name: 'Huola', system_id: 30003067, sun_type_id: 3803, distance_yl: 6.18, region_name: 'The Bleak Lands', constellation_name: 'Sasen', security: 0.3702, moons_count: 0, progress: 24 },
    vard: { system_name: 'Vard', system_id: 30002538, sun_type_id: 3801, distance_yl: 1.07, region_name: 'Heimatar', constellation_name: 'Hed', security: 0.3791, moons_count: 4, progress: 0 },
    lowsec_edge: { system_name: 'Old Man Star', system_id: 30005000, sun_type_id: 3802, distance_yl: 12.5, region_name: 'Essence', constellation_name: 'Vieres', security: 0.3357, moons_count: 3, progress: 100 },
}

// ---------------------------------------------------------------------------
// CampaignStatBar
// ---------------------------------------------------------------------------

export const stat_bar_stats: CampaignStat[] = [
    { label: 'Pilots', value: '412', title: 'Pilots who took part' },
    { label: 'Kills', value: '1,904' },
    { label: 'Losses', value: '633' },
    { label: 'ISK destroyed', value: '128.4b', title: '128,400,000,000 ISK' },
    { label: 'Complexes', value: '288' },
    { label: 'Active today', value: '96' },
]

// Campaign roles (Roles tab, CampaignRolesPanel): Coordinator, FC, Diplomat and Recon from the coordination Discord.
// On the server when Discord gave them the role; can be messaged when signed in.
const role_member = (id: number, fields: Partial<CampaignRoleMember>): CampaignRoleMember => {
    const source = fields.source ?? 'discord'
    const signed_in = fields.signed_in ?? true
    return {
        id,
        source,
        discord_user_id: String(1_000 + id),
        discord_name: '',
        character_id: null,
        character_name: '',
        corporation_name: '',
        alliance_name: '',
        signed_in,
        on_server: source === 'discord',
        can_invite: signed_in,
        invited_at: null,
        can_mail: false,
        mail_sending: false,
        mailed_at: null,
        mail_error: null,
        grant_error: null,
        ...fields,
    }
}
const READS: Record<string, string[]> = {
    coordinator: ['fittings', 'fleets', 'sides', 'structures', 'timers'],
    fc: ['fittings', 'fleets', 'structures', 'timers'],
    diplomat: ['sides'],
    recon: ['structures', 'timers'],
    it: [],
}
const EDITS: Record<string, string[]> = {
    coordinator: ['discord', 'roles', 'sides', 'structures', 'timers'],
    fc: ['fleets'],
    diplomat: ['sides'],
    recon: ['structures', 'timers'],
    it: ['discord'],
}
const campaign_role = (kind: string, label: string, members: CampaignRoleMember[], fields: Partial<CampaignRole> = {}): CampaignRole => ({
    kind,
    label,
    discord_role_id: String(7_000 + label.length),
    discord_role_name: label,
    synced_at: iso(-12 * 60_000),
    sync_error: '',
    reads: READS[kind],
    edits: EDITS[kind],
    members,
    ...fields,
})

export const campaign_roles_typical: CampaignRole[] = [
    campaign_role('coordinator', 'Coordinator', [
        role_member(1, { character_id: 2112625428, character_name: 'BearThatCares', corporation_name: 'Minmatar Fleet Associates', alliance_name: 'Minmatar Fleet Alliance', discord_name: 'bearthatcares' }),
        role_member(2, { character_id: 95465499, character_name: 'Ivan Kurchatov', corporation_name: 'Sebiestor Field Sappers', alliance_name: 'Minmatar Fleet Alliance' }),
    ]),
    campaign_role('fc', 'FC', [
        role_member(3, { character_id: 1338057886, character_name: 'Henri Gray', corporation_name: 'Minmatar Fleet Associates', alliance_name: 'Minmatar Fleet Alliance' }),
        role_member(4, { discord_name: 'allied-fc', signed_in: false }),
        role_member(5, { source: 'site', discord_user_id: null, character_id: 93475128, character_name: 'Arvid Holm', corporation_name: 'Tribal Liberation Force', signed_in: false, can_invite: true }),
    ]),
    campaign_role('diplomat', 'Diplomat', [
        role_member(6, { character_id: 90000001, character_name: 'Sanna Rek', corporation_name: 'Republic Diplomatic Corps' }),
    ]),
    campaign_role('recon', 'Recon', [
        role_member(7, { character_id: 90000002, character_name: 'Quiet Kestrel', corporation_name: 'Sebiestor Field Sappers' }),
    ]),
    campaign_role('it', 'IT', [
        role_member(8, { character_id: 90000003, character_name: 'Tech Rook', corporation_name: 'Republic Signals Corps', discord_name: 'ally-tech' }),
    ]),
]

export const GRANT_ERROR = "The bot can't give this role: move its role above FC or give it Manage Roles."

/** Discord refused to give the pending FC (Arvid Holm) the role. */
export const campaign_roles_grant_failed: CampaignRole[] = campaign_roles_typical.map((role) => ({
    ...role,
    members: role.members.map((member) => member.source === 'site' ? { ...member, on_server: true, grant_error: GRANT_ERROR } : member),
}))

export const campaign_roles_unsynced: CampaignRole[] = campaign_roles_typical.map((role) => ({
    ...role,
    discord_role_id: null,
    discord_role_name: '',
    synced_at: null,
    sync_error: 'No Discord role picked',
    members: [],
}))

export const campaign_discord_roles = [
    { id: '7011', name: 'Coordinator' },
    { id: '7002', name: 'FC' },
    { id: '7008', name: 'Diplomat' },
    { id: '7005', name: 'Recon' },
    { id: '7100', name: 'Line member' },
]

// The Settings tab's Coordinators section (CampaignCoordinatorsPanel): a coalition
// campaign whose coordination server holds four alliances' pilots.
const FL33T = { corporation_name: 'Rattini Tribe', alliance_name: 'Minmatar Fleet Alliance' }
const COA = { corporation_name: 'Cryonic Origin', alliance_name: 'Cryonic Origin Alliance' }
const FRONT = { corporation_name: 'Nisroc Angels', alliance_name: 'The Obsidian Front - Reborn' }

export const campaign_coordinator_roles: CampaignRole[] = [
    campaign_role('coordinator', 'Coordinator', [
        role_member(11, { discord_user_id: '704', discord_name: '[FL33T] BearThatCares', character_id: 634915984, character_name: 'BearThatCares', ...FL33T }),
    ]),
    campaign_role('fc', 'FC', [
        role_member(12, { discord_user_id: '709', discord_name: '[FRONT] Aiel Bladesire', character_id: 1177885977, character_name: 'Aiel Bladesire', corporation_name: 'Quafe Commandos', alliance_name: FRONT.alliance_name, signed_in: false }),
        role_member(13, { discord_user_id: '707', discord_name: '[FL33T] Khermes', character_id: 90146672, character_name: 'Khermes', ...FL33T }),
    ]),
    campaign_role('diplomat', 'Diplomat', [
        role_member(14, { source: 'site', discord_user_id: null, character_id: 2113754774, character_name: 'Mudaro Rogers', ...COA, signed_in: false, can_invite: true }),
    ], { discord_role_id: null, discord_role_name: '' }),
    campaign_role('recon', 'Recon', []),
    campaign_role('it', 'IT', [
        role_member(15, { discord_user_id: '710', discord_name: '[FRONT] Fallum Thenek', character_id: 2112938046, character_name: 'Fallum Thenek', ...FRONT, signed_in: false }),
    ]),
]

/** The coalition roster with a pending FC whom Discord refused the role. */
export const campaign_coordinator_roles_grant_failed: CampaignRole[] = campaign_coordinator_roles.map((role) => role.kind !== 'fc' ? role : {
    ...role,
    members: [
        ...role.members,
        role_member(16, { source: 'site', discord_user_id: null, character_id: 2116316440, character_name: 'Galius Corsonto', ...FL33T, on_server: true, can_invite: true, grant_error: GRANT_ERROR }),
    ],
})

const suggestion = (id: number, fields: Partial<CampaignRoleSuggestion>): CampaignRoleSuggestion => ({
    discord_user_id: String(id),
    discord_name: '',
    character_id: null,
    character_name: '',
    corporation_name: '',
    alliance_name: '',
    match: '',
    tag: '',
    tag_check: '',
    avatar_url: '',
    roles: [],
    ...fields,
})

export const campaign_coordination_members: CampaignRoleSuggestions = {
    available: true,
    own_server: true,
    members: [
        suggestion(700, { discord_name: '[CAMELOT] TerrorByte R', tag: 'CAMELOT' }),
        suggestion(701, { discord_name: '[COA] Mudaro Rogers', tag: 'COA', match: 'esi', tag_check: 'match', character_id: 2113754774, character_name: 'Mudaro Rogers', ...COA, roles: ['diplomat'] }),
        suggestion(702, { discord_name: '[COA] Skora Vel', tag: 'COA', match: 'esi', tag_check: 'match', character_id: 2123189900, character_name: 'Skora Vel', ...COA }),
        suggestion(703, { discord_name: '[FL33T] Barret Smythe', tag: 'FL33T', match: 'site', tag_check: 'match', character_id: 154198067, character_name: 'Barret Smythe', corporation_name: 'Soltech Armada', alliance_name: FL33T.alliance_name }),
        suggestion(704, { discord_name: '[FL33T] BearThatCares', tag: 'FL33T', match: 'linked', tag_check: 'match', character_id: 634915984, character_name: 'BearThatCares', ...FL33T, roles: ['coordinator'] }),
        suggestion(705, { discord_name: '[FL33T] Casper Sullivan', tag: 'FL33T', match: 'site', tag_check: 'match', character_id: 2120307642, character_name: 'Casper Sullivan', ...FL33T }),
        suggestion(706, { discord_name: '[FL33T] Fariius', tag: 'FL33T', match: 'site', tag_check: 'match', character_id: 299286127, character_name: 'Fariius', ...FL33T }),
        suggestion(707, { discord_name: '[FL33T] Khermes', tag: 'FL33T', match: 'linked', tag_check: 'match', character_id: 90146672, character_name: 'Khermes', ...FL33T, roles: ['fc'] }),
        suggestion(708, { discord_name: '[FL33T] treges', tag: 'FL33T', match: 'esi', tag_check: 'match', character_id: 365375372, character_name: 'treges', corporation_name: 'Every Little Helps.', alliance_name: FL33T.alliance_name }),
        suggestion(709, { discord_name: '[FRONT] Aiel Bladesire', tag: 'FRONT', match: 'esi', tag_check: 'match', character_id: 1177885977, character_name: 'Aiel Bladesire', corporation_name: 'Quafe Commandos', alliance_name: FRONT.alliance_name, roles: ['fc'] }),
        suggestion(710, { discord_name: '[FRONT] Fallum Thenek', tag: 'FRONT', match: 'esi', tag_check: 'match', character_id: 2112938046, character_name: 'Fallum Thenek', ...FRONT, roles: ['it'] }),
        suggestion(711, { discord_name: '[FRONT] Ynot E', tag: 'FRONT' }),
        suggestion(712, { discord_name: '[FRONT] Crispy', tag: 'FRONT', match: 'esi', tag_check: 'mismatch', character_id: 146978457, character_name: 'Crispy', corporation_name: 'Pator Tech School' }),
        suggestion(713, { discord_name: 'nightowl', match: 'site', character_id: 2114275173, character_name: 'Nightowl', corporation_name: 'Republic Military School' }),
    ],
}

export const campaign_coordination_no_server: CampaignRoleSuggestions = { available: false, own_server: false, members: [] }

export const campaign_legacy_coordinators: CampaignCoordinator[] = [
    { id: 1, character_id: 1532073385, character_name: 'Broseph Rap', corporation_name: 'The Dark Tribe', alliance_name: 'Minmatar Fleet Alliance', signed_in: true, discord_servers: [], can_mail: false, mail_sending: false, mailed_at: null, mail_error: null },
]

/** Nobody on the site owns these characters: never mailed, mailed, and refused by EVE. */
export const MAIL_ERROR = 'EVE refused the mail: they charge for mail from people they don\'t know.'
export const campaign_coordinators_not_signed_in: CampaignCoordinator[] = [
    { id: 2, character_id: 2113754774, character_name: 'Mudaro Rogers', ...COA, signed_in: false, discord_servers: [], can_mail: true, mail_sending: false, mailed_at: null, mail_error: null },
    { id: 3, character_id: 1177885977, character_name: 'Aiel Bladesire', corporation_name: 'Quafe Commandos', alliance_name: FRONT.alliance_name, signed_in: false, discord_servers: [], can_mail: true, mail_sending: false, mailed_at: '2025-12-24T19:00:00Z', mail_error: null },
    { id: 4, character_id: 90146672, character_name: 'Khermes', ...FL33T, signed_in: false, discord_servers: [], can_mail: true, mail_sending: true, mailed_at: null, mail_error: null },
]
export const campaign_coordinator_roles_mail_failed: CampaignRole[] = campaign_coordinator_roles.map((role) => role.kind !== 'recon' ? role : {
    ...role,
    members: [
        role_member(17, { source: 'site', discord_user_id: null, character_id: 2116316440, character_name: 'Galius Corsonto', signed_in: false, can_mail: true, mail_error: MAIL_ERROR }),
    ],
})

// DeploymentUpdate: what /api/structures/locations/stagings answers.
const forward_station = {
    location_id: 60003760,
    name: 'Jita IV - Moon 4 - Caldari Navy Assembly Plant',
    short_name: 'Jita IV - Moon 4',
    solar_system_name: 'Jita',
    type_id: 1529,
}

/** An alliance or campaign member: the station and the campaign. */
export const deployment_member: Stagings = {
    home: null,
    deployments: [forward_station],
    campaigns: [{ slug: 'jita-push', name: 'Jita Push', locations: [forward_station] }],
}

/** Everyone else: the campaign, never the station. */
export const deployment_public: Stagings = {
    home: null,
    deployments: [],
    campaigns: [{ slug: 'jita-push', name: 'Jita Push', locations: [] }],
}

/** A campaign with its own picture on the card. */
export const deployment_providence: Stagings = {
    home: null,
    deployments: [],
    campaigns: [{ slug: 'second-providence-war', name: 'Second Providence War', locations: [] }],
}

/** A deployment that serves no campaign. */
export const deployment_without_campaign: Stagings = {
    home: null,
    deployments: [forward_station],
    campaigns: [],
}


/** The People tab as a campaign member sees it: coordinators, FCs and diplomats. */
export const people_member: CampaignPeople = {
    is_member: true,
    groups: [
        { kind: 'coordinator', label: 'Coordinators', people: [
            { character_id: 2116680063, character_name: 'BearThatCares', corporation_name: 'Rattini Tribe', alliance_name: 'Minmatar Fleet Alliance' },
        ] },
        { kind: 'fc', label: 'Fleet commanders', people: [
            { character_id: 2119123456, character_name: 'Kaa Volkov', corporation_name: 'Sebiestor Field Sappers', alliance_name: 'Minmatar Fleet Alliance' },
            { character_id: 2119987654, character_name: 'Rhea Tarn', corporation_name: 'Wizards & Warlocks', alliance_name: 'Minmatar Fleet Alliance' },
        ] },
        { kind: 'diplomat', label: 'Diplomats', people: [
            { character_id: null, character_name: 'smoothtalker', corporation_name: '', alliance_name: '' },
        ] },
    ],
}

/** The People tab for someone outside the campaign: diplomats only. */
export const people_public: CampaignPeople = {
    is_member: false,
    groups: [people_member.groups[2]],
}


// CampaignWarProgress, CampaignBattleCard, CampaignBattleList, CampaignStructureLossCard
// From the Second Providence War's first days (killfeed, Dec 2026).

const fl33t = { alliance_id: 99011978, name: 'Minmatar Fleet Alliance', ticker: 'FL33T' }
const camelot = { alliance_id: 99012464, name: 'C A M E L O T', ticker: '' }
const front = { alliance_id: 99013187, name: 'The Obsidian Front - Reborn', ticker: 'FRONT' }
const cryonic = { alliance_id: 99013786, name: 'Cryonic Origin Alliance', ticker: '' }

export const war_typical: CampaignWar = {
    isk_destroyed: 6_060_000_000,
    isk_lost: 4_550_000_000,
    kills: 50,
    losses: 34,
    efficiency: 57,
    battles: 3,
    allies: [fl33t, camelot, front, cryonic],
    enemies: [
        { alliance_id: 1988009451, name: 'Curatores Veritatis Alliance', ticker: 'CVA' },
        { alliance_id: 99010240, name: 'The Curatores Veritatis Auxiliary', ticker: '' },
        { alliance_id: 99014575, name: 'Space Hussars', ticker: '' },
        { alliance_id: 99013177, name: 'Pillars of Liberty', ticker: '' },
        { alliance_id: 1220922756, name: 'Red Alliance', ticker: '' },
    ],
    can_add_report: true,
}

export const war_empty: CampaignWar = {
    isk_destroyed: 0,
    isk_lost: 0,
    kills: 0,
    losses: 0,
    efficiency: null,
    battles: 0,
    allies: [],
    enemies: [],
    can_add_report: false,
}

const battle = (overrides: Partial<CampaignBattle>): CampaignBattle => ({
    id: 1,
    source: 'feed',
    report_status: '',
    report_url: '',
    started_at: iso(-10 * HOUR),
    ended_at: iso(-9 * HOUR),
    solar_system_id: 30003729,
    solar_system_name: 'KBP7-G',
    other_system_names: [],
    killmail_count: 65,
    pilot_count: 78,
    isk_destroyed: 11_520_000_000,
    kind: 'battle',
    npsi: false,
    third_party: false,
    our_pilot_count: 41,
    their_pilot_count: 37,
    allies: [camelot],
    brtools_url: 'https://br.evetools.org/related/30003729/202611301700',
    brtools_links: [
        { solar_system_id: 30003729, solar_system_name: 'KBP7-G', url: 'https://br.evetools.org/related/30003729/202611301700' },
    ],
    systems: [
        { solar_system_id: 30003729, solar_system_name: 'KBP7-G', started_at: iso(-10 * HOUR), isk_destroyed: 11_520_000_000, allies: [camelot], brtools_url: 'https://br.evetools.org/related/30003729/202611301700', ended_at: null, isk_ours: 11_520_000_000, links: [{ hour: iso(-10 * HOUR), url: 'https://br.evetools.org/related/30003729/202611301700' }] },
    ],
    can_remove: false,
    isk_ours: overrides.isk_destroyed ?? 11_520_000_000,
    size: 'large',
    mixed_sides: false,
    allied_count: 0,
    near_battle: null,
    undisclosed_phase: false,
    sides_known: true,
    battle_report_slug: '',
    ...overrides,
})

export const battle_feed = battle({})

export const battle_report = battle({
    id: 2,
    source: 'report',
    report_status: 'imported',
    report_url: 'https://br.evetools.org/br/6b0dbf11ef09ed58e1b0bff0',
    other_system_names: ['XHQ-7V'],
    brtools_links: [
        { solar_system_id: 30003729, solar_system_name: 'KBP7-G', url: 'https://br.evetools.org/related/30003729/202611301700' },
        { solar_system_id: 30003730, solar_system_name: 'XHQ-7V', url: 'https://br.evetools.org/related/30003730/202611301800' },
    ],
    systems: [
        { solar_system_id: 30003729, solar_system_name: 'KBP7-G', started_at: iso(-10 * HOUR), isk_destroyed: 3_610_000_000, allies: [fl33t, camelot, front], brtools_url: 'https://br.evetools.org/related/30003729/202611301700', ended_at: null, isk_ours: 3_610_000_000, links: [{ hour: iso(-10 * HOUR), url: 'https://br.evetools.org/related/30003729/202611301700' }] },
        { solar_system_id: 30003730, solar_system_name: 'XHQ-7V', started_at: iso(-9.5 * HOUR), isk_destroyed: 1_210_000_000, allies: [fl33t, cryonic], brtools_url: 'https://br.evetools.org/related/30003730/202611301800', ended_at: null, isk_ours: 1_210_000_000, links: [{ hour: iso(-9.5 * HOUR), url: 'https://br.evetools.org/related/30003730/202611301800' }] },
    ],
    pilot_count: 79,
    isk_destroyed: 4_820_000_000,
    allies: [fl33t, camelot, front, cryonic],
    can_remove: true,
})

export const battle_pending = battle({
    id: 3,
    source: 'report',
    report_status: 'needs_link',
    report_url: 'https://br.evetools.org/br/6b0dbf11ef09ed58e1b0bff1',
    started_at: null,
    killmail_count: 0,
    pilot_count: 0,
    isk_destroyed: 0,
    allies: [],
    brtools_url: '',
    brtools_links: [],
    systems: [],
})

const structure_loss = (overrides: Partial<CampaignStructureLoss>): CampaignStructureLoss => ({
    killmail_id: 131_000_001,
    killmail_time: iso(-6 * HOUR),
    solar_system_id: 30003730,
    solar_system_name: 'G-5EN2',
    type_id: 35833,
    type_name: 'Fortizar',
    alliance_id: 1988009451,
    alliance_name: 'Curatores Veritatis Alliance',
    alliance_ticker: 'CVA',
    isk_value: 13_400_000_000,
    killed_by: 'us',
    zkillboard_url: 'https://zkillboard.com/kill/131000001/',
    ...overrides,
})

export const structure_loss_ours = structure_loss({})

export const structure_loss_third_party = structure_loss({
    killmail_id: 131_000_002,
    killmail_time: iso(-20 * HOUR),
    solar_system_name: 'JEIV-E',
    type_id: 35832,
    type_name: 'Astrahus',
    isk_value: 1_900_000_000,
    killed_by: 'third_party',
    zkillboard_url: 'https://zkillboard.com/kill/131000002/',
})

export const structure_loss_unknown_owner = structure_loss({
    killmail_id: 131_000_003,
    solar_system_name: '',
    type_id: null,
    type_name: '',
    alliance_id: null,
    alliance_name: '',
    alliance_ticker: '',
    isk_value: 0,
})

// CampaignStructureLossList: a full page of 25, newest first, and a short last page.
export const structure_losses_page: CampaignStructureLoss[] = Array.from({ length: 25 }, (_, index) => structure_loss({
    killmail_id: 131_100_000 + index,
    killmail_time: iso(-(index + 1) * HOUR),
    solar_system_name: ['G-5EN2', 'JEIV-E', 'Amamake', 'Kamela'][index % 4],
    type_id: index % 3 === 0 ? 35833 : 35832,
    type_name: index % 3 === 0 ? 'Fortizar' : 'Astrahus',
    isk_value: index % 3 === 0 ? 13_400_000_000 : 1_900_000_000,
    killed_by: index % 4 === 1 ? 'third_party' : 'us',
    zkillboard_url: `https://zkillboard.com/kill/${131_100_000 + index}/`,
}))

export const structure_losses_short: CampaignStructureLoss[] = [
    structure_loss_ours,
    structure_loss_third_party,
    structure_loss_unknown_owner,
]

export const battles_typical: CampaignBattle[] = [
    battle_report,
    battle_feed,
    battle({
        id: 4, started_at: iso(-30 * HOUR), solar_system_name: 'Kamela', solar_system_id: 30003069, pilot_count: 7, isk_destroyed: 250_000_000, allies: [fl33t],
        brtools_url: 'https://br.evetools.org/related/30003069/202611291200',
        brtools_links: [{ solar_system_id: 30003069, solar_system_name: 'Kamela', url: 'https://br.evetools.org/related/30003069/202611291200' }],
        systems: [{ solar_system_id: 30003069, solar_system_name: 'Kamela', started_at: iso(-30 * HOUR), isk_destroyed: 250_000_000, allies: [fl33t], brtools_url: 'https://br.evetools.org/related/30003069/202611291200', ended_at: null, isk_ours: 250_000_000, links: [{ hour: iso(-30 * HOUR), url: 'https://br.evetools.org/related/30003069/202611291200' }] }],
    }),
    battle_pending,
]

/** Our side mostly pilots outside our alliances: NPSI, with our alliances after it. */
export const battle_npsi = battle({
    id: 5, npsi: true, solar_system_name: 'TXW-EI', solar_system_id: 30003731, allies: [fl33t, front],
    brtools_url: 'https://br.evetools.org/related/30003731/202611301500',
    brtools_links: [{ solar_system_id: 30003731, solar_system_name: 'TXW-EI', url: 'https://br.evetools.org/related/30003731/202611301500' }],
    systems: [{ solar_system_id: 30003731, solar_system_name: 'TXW-EI', started_at: iso(-12 * HOUR), isk_destroyed: 5_900_000_000, allies: [fl33t, front], brtools_url: 'https://br.evetools.org/related/30003731/202611301500', ended_at: null, isk_ours: 5_900_000_000, links: [{ hour: iso(-12 * HOUR), url: 'https://br.evetools.org/related/30003731/202611301500' }] }],
})

/** No ally on any mail: listed, never counted. */
export const battle_third_party = battle({
    id: 6, third_party: true, solar_system_name: 'PNQY-Y', solar_system_id: 30003732, allies: [cryonic],
    brtools_url: 'https://br.evetools.org/related/30003732/202611291400',
    brtools_links: [{ solar_system_id: 30003732, solar_system_name: 'PNQY-Y', url: 'https://br.evetools.org/related/30003732/202611291400' }],
    systems: [{ solar_system_id: 30003732, solar_system_name: 'PNQY-Y', started_at: iso(-28 * HOUR), isk_destroyed: 6_100_000_000, allies: [cryonic], brtools_url: 'https://br.evetools.org/related/30003732/202611291400', ended_at: null, isk_ours: 6_100_000_000, links: [{ hour: iso(-28 * HOUR), url: 'https://br.evetools.org/related/30003732/202611291400' }] }],
})

/** The Battles filter: ours, NPSI and a third party's fight. */
export const battles_with_npsi: CampaignBattle[] = [battle_npsi, battle_feed, battle_third_party]

/** The Kills filter: our smaller fights. */
export const battles_kills: CampaignBattle[] = [
    battle({
        id: 7, kind: 'kills', solar_system_name: 'Kamela', solar_system_id: 30003069, pilot_count: 6, our_pilot_count: 4, their_pilot_count: 2, isk_destroyed: 180_000_000, allies: [fl33t],
        brtools_url: 'https://br.evetools.org/related/30003069/202611291200',
        brtools_links: [{ solar_system_id: 30003069, solar_system_name: 'Kamela', url: 'https://br.evetools.org/related/30003069/202611291200' }],
        systems: [{ solar_system_id: 30003069, solar_system_name: 'Kamela', started_at: iso(-30 * HOUR), isk_destroyed: 180_000_000, allies: [fl33t], brtools_url: 'https://br.evetools.org/related/30003069/202611291200', ended_at: null, isk_ours: 180_000_000, links: [{ hour: iso(-30 * HOUR), url: 'https://br.evetools.org/related/30003069/202611291200' }] }],
    }),
]

/* The Battles tab redesign: fixed dates, so day headings stay put. */
const kbp_link = (hour: string) => `https://br.evetools.org/related/30003729/${hour}`

/** 52B destroyed over two systems and three hours: Major, a chooser for BR ≈. */
export const battle_major = battle({
    id: 21, started_at: '2026-12-13T18:17:00Z', ended_at: '2026-12-13T20:40:00Z', pilot_count: 229, our_pilot_count: 62, their_pilot_count: 167, battle_report_slug: 'k3x9q2',
    isk_destroyed: 71_400_000_000, isk_ours: 52_300_000_000, size: 'huge', other_system_names: ['XHQ-7V'], allies: [fl33t, camelot, front],
    brtools_url: kbp_link('202612131800'),
    systems: [
        { solar_system_id: 30003729, solar_system_name: 'KBP7-G', started_at: '2026-12-13T18:17:00Z', ended_at: '2026-12-13T20:40:00Z', isk_destroyed: 60_100_000_000, isk_ours: 44_000_000_000, allies: [fl33t, camelot, front],
            brtools_url: kbp_link('202612131800'),
            links: [
                { hour: '2026-12-13T18:00:00Z', url: kbp_link('202612131800') },
                { hour: '2026-12-13T19:00:00Z', url: kbp_link('202612131900') },
                { hour: '2026-12-13T20:00:00Z', url: kbp_link('202612132000') },
            ] },
        { solar_system_id: 30003730, solar_system_name: 'XHQ-7V', started_at: '2026-12-13T19:05:00Z', ended_at: '2026-12-13T19:40:00Z', isk_destroyed: 11_300_000_000, isk_ours: 8_300_000_000, allies: [fl33t],
            brtools_url: 'https://br.evetools.org/related/30003730/202612131900',
            links: [{ hour: '2026-12-13T19:00:00Z', url: 'https://br.evetools.org/related/30003730/202612131900' }] },
    ],
})

/** A three-way fight: pilots of one group on both sides. */
export const battle_mixed = battle({
    id: 22, started_at: '2026-12-13T14:02:00Z', ended_at: '2026-12-13T14:40:00Z', pilot_count: 96, our_pilot_count: 51, their_pilot_count: 45,
    isk_destroyed: 6_200_000_000, isk_ours: 3_900_000_000, size: 'medium', mixed_sides: true, allies: [fl33t, cryonic],
    solar_system_name: 'Kamela', solar_system_id: 30003069, other_system_names: [],
    brtools_url: 'https://br.evetools.org/related/30003069/202612131400',
    systems: [{ solar_system_id: 30003069, solar_system_name: 'Kamela', started_at: '2026-12-13T14:02:00Z', ended_at: '2026-12-13T14:40:00Z', isk_destroyed: 6_200_000_000, isk_ours: 3_900_000_000, allies: [fl33t, cryonic],
        brtools_url: 'https://br.evetools.org/related/30003069/202612131400', links: [{ hour: '2026-12-13T14:00:00Z', url: 'https://br.evetools.org/related/30003069/202612131400' }] }],
})

/** An added report whose killmails' pilots haven't loaded. */
export const battle_sides_unknown = battle({
    id: 23, source: 'report', report_status: 'imported', report_url: 'https://br.evetools.org/br/6b0dbf11ef09ed58e1b0bff0', can_remove: true,
    started_at: '2026-12-12T21:10:00Z', ended_at: '2026-12-12T22:00:00Z', pilot_count: 140, our_pilot_count: 0, their_pilot_count: 0, sides_known: false,
    isk_destroyed: 14_800_000_000, isk_ours: 9_100_000_000, size: 'medium', allies: [],
    systems: [{ solar_system_id: 30003729, solar_system_name: 'KBP7-G', started_at: '2026-12-12T21:10:00Z', ended_at: '2026-12-12T22:00:00Z', isk_destroyed: 14_800_000_000, isk_ours: 9_100_000_000, allies: [],
        brtools_url: kbp_link('202612122100'), links: [{ hour: '2026-12-12T21:00:00Z', url: kbp_link('202612122100') }] }],
    brtools_url: kbp_link('202612122100'),
})

/** A third party's fight next to ours: listed, never counted. */
export const battle_near = battle({
    id: 24, third_party: true, started_at: '2026-12-13T19:02:00Z', ended_at: '2026-12-13T19:30:00Z', pilot_count: 31, our_pilot_count: 0, their_pilot_count: 31,
    isk_destroyed: 2_400_000_000, isk_ours: 0, size: 'small', allies: [], solar_system_name: 'Kamela', solar_system_id: 30003069,
    near_battle: { id: 21, started_at: '2026-12-13T18:17:00Z', allies: [fl33t, camelot] },
    brtools_url: 'https://br.evetools.org/related/30003069/202612131900',
    systems: [{ solar_system_id: 30003069, solar_system_name: 'Kamela', started_at: '2026-12-13T19:02:00Z', ended_at: '2026-12-13T19:30:00Z', isk_destroyed: 2_400_000_000, isk_ours: 0, allies: [],
        brtools_url: 'https://br.evetools.org/related/30003069/202612131900', links: [{ hour: '2026-12-13T19:00:00Z', url: 'https://br.evetools.org/related/30003069/202612131900' }] }],
})

/** The ISK per EVE day those battles add up to. */
export const battle_days: CampaignBattleDay[] = [
    { day: '2026-12-13', battles: 2, isk_ours: 56_200_000_000, third_party_battles: 2, isk_third_party: 4_100_000_000 },
    { day: '2026-12-12', battles: 1, isk_ours: 9_100_000_000, third_party_battles: 0, isk_third_party: 0 },
    { day: '2026-12-11', battles: 0, isk_ours: 0, third_party_battles: 3, isk_third_party: 7_600_000_000 },
]

/** Default view, newest first: Sunday's two battles, Saturday's report, Friday's third parties only. */
export const battles_redesign: CampaignBattle[] = [battle_major, battle_mixed, battle_sides_unknown]

/** The Second Providence War's timeline: two lead-up phases, then the war on the campaign's own dates. */
export const campaign_phases: CampaignPhase[] = [
    { title: 'CVA oversteps in lowsec', description: 'Amarr loyalists push past the old lines in the warzone all summer.', start_at: '2026-06-01T00:00:00Z', end_at: '2026-11-01T00:00:00Z', campaign_dates: false },
    { title: 'FL33T probes Providence', description: 'Scouts map the region and test the response times.', start_at: '2026-11-01T00:00:00Z', end_at: '2026-11-29T18:00:00Z', campaign_dates: false },
    { title: 'FL33T declares war on Providence', description: 'The deployment begins.', start_at: '2026-11-29T18:00:00Z', end_at: '2027-04-01T00:00:00Z', campaign_dates: true },
]
