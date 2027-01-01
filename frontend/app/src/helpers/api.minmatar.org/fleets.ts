import type { CapitalClass, CapitalOrder, ViewerFit } from '@helpers/doctrine_groups'
import type { FleetRoleSlug } from '@/data/fleet-roles/types'
import type { BattleScope } from '@helpers/fleet_fights'
import type {
    FleetMember,
    Fleet,
    FleetDetail,
    UserActiveFleet,
    FleetRequest,
    Audience,
    Location,
    FleetLocation,
    FleetUsers,
    FleetStatus,
    FleetPatchRequest,
    FleetMetrics,
    FleetCommanderMetrics,
    FleetCommander,
    FleetPingPreview,
    FleetPingPreviewRequest,
    FleetCampaignHost,
    RestrictedResponse,
    ApiResponse,
    ApiRequest,
    FleetSrpLoss,
} from '@dtypes/api.minmatar.org'
import { api_request, api_response, api_status_is } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/fleets`

export async function get_locations(access_token:string) {
    return await api_request<Location[]>(`${API_ENDPOINT}/v2/locations`, {
        token: access_token,
        error: 'Error fetching fleet locations',
    })
}

/** The fleet form-up locations, with the staging and deployment flags. */
export async function get_form_up_locations(access_token:string) {
    return await api_request<FleetLocation[]>(`${API_ENDPOINT}/v2/locations`, {
        token: access_token,
        error: 'Error fetching fleet locations',
    })
}

/** Where a flash form forms up: where your fleet boss is docked, else the staging. */
export async function get_default_form_up_location(access_token:string) {
    const response = await api_request<ApiResponse<'EveFleetLocationDefaultResponse'>>(`${API_ENDPOINT}/v2/locations/default`, {
        token: access_token,
        error: 'Error fetching the default form-up location',
    })
    return response?.location_id ?? null
}

/** Campaigns the pilot schedules allied fleets for; [] for alliance FCs. */
export async function get_campaign_hosts(access_token:string) {
    return await api_request<FleetCampaignHost[]>(`${API_ENDPOINT}/campaign-hosts`, {
        token: access_token,
        error: 'Error fetching fleet campaign hosts',
    })
}

export async function get_audiences(access_token:string) {
    return await api_request<Audience[]>(`${API_ENDPOINT}/audiences`, {
        token: access_token,
        error: 'Error fetching fleet audiences',
    })
}

/** `host_group_id` lists one tribe group's fleets (those the viewer can see). */
export async function get_fleets_v3(access_token:string, status:FleetStatus, host_group_id?:number | null, campaign_id?:number | null) {
    const group = host_group_id ? `&host_group_id=${host_group_id}` : ''
    const campaign = campaign_id ? `&campaign_id=${campaign_id}` : ''

    return await api_request<Fleet[]>(`${API_ENDPOINT}/v3?fleet_filter=${status}${group}${campaign}`, {
        token: access_token,
        error: 'Error fetching fleets',
    })
}

/**
 * A fleet, or the group that hosts it when it is a members-only tribe
 * group fleet the viewer can't see (403 RestrictedResponse). Other errors,
 * including a plain 403, throw.
 */
export async function get_fleet_access(access_token:string, id:number):Promise<
    { fleet: FleetDetail, restricted: null } | { fleet: null, restricted: RestrictedResponse }
> {
    const response = await api_response(`${API_ENDPOINT}/${id}`, {
        token: access_token,
        error: 'Error fetching fleet',
        allow: [403],
    })
    const body = await response.json()

    if (response.status === 403) {
        if (body?.host_group)
            return { fleet: null, restricted: body as RestrictedResponse }

        throw new Error('Error fetching fleet: HTTP error! Status — 403', { cause: 403 })
    }

    return { fleet: body as FleetDetail, restricted: null }
}

/** The Discord start ping these fleet form fields would send (same builder as the real ping). */
export async function preview_fleet_ping(access_token:string, fleet:FleetPingPreviewRequest) {
    return await api_request<FleetPingPreview>(`${API_ENDPOINT}/ping-preview`, {
        method: 'POST',
        token: access_token,
        body: fleet,
        error: 'Error previewing fleet ping',
    })
}

/**
 * `fleet.campaign_id` is forwarded as-is: an id attaches the fleet to that
 * campaign, `null` schedules it unattached. The API answers 400 when the
 * campaign is not `scheduled`/`active` or does not exist.
 */
export async function create_fleet(access_token:string, fleet:FleetRequest) {
    return await api_request<Fleet>(API_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: fleet,
        error: 'Error creating fleet',
    })
}

/**
 * `fleet.campaign_id` is only sent when it is set on the payload: `null`
 * detaches the campaign, an id re-attaches it, and leaving it `undefined`
 * (JSON.stringify drops it) leaves the current campaign untouched.
 */
export async function update_fleet(access_token:string, fleet:FleetPatchRequest, fleet_id: number) {
    return await api_request<Fleet>(`${API_ENDPOINT}/${fleet_id}`, {
        method: 'PATCH',
        token: access_token,
        body: fleet,
        error: 'Error updating fleet',
    })
}

/** The new fleet, the fleet it was copied from, and the settings left off. */
export type FleetCopy = ApiResponse<'EveFleetCopyResponse'>

/**
 * Schedules a copy of the fleet at `start_time`. Throws with the backend's
 * reason unprefixed, so the dialog can show it to the FC as is.
 */
export async function copy_fleet(access_token:string, fleet_id:number, start_time:string) {
    return await api_request<FleetCopy>(`${API_ENDPOINT}/${fleet_id}/copy`, {
        method: 'POST',
        token: access_token,
        body: { start_time },
    })
}

export async function get_fleet_by_id(access_token:string, id:number) {
    return await api_request<FleetDetail>(`${API_ENDPOINT}/${id}`, {
        token: access_token,
        error: 'Error fetching fleet',
    })
}

export async function delete_fleet(access_token:string, id:number) {
    return await api_status_is(`${API_ENDPOINT}/${id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error deleting fleet',
    })
}

/** Without location_id the fleet forms up at the staging. */
export async function start_fleet_now(access_token: string, fc_character_id?: number, location_id?: number): Promise<Fleet> {
    const body = {
        ...(fc_character_id != null && { fc_character_id }),
        ...(location_id != null && { location_id }),
    }
    return await api_request<Fleet>(`${API_ENDPOINT}/start-now`, {
        method: 'POST',
        token: access_token,
        body: Object.keys(body).length > 0 ? body : undefined,
    })
}

/** Without fc_character_id the backend uses the main, else whichever character is fleet boss. */
export async function start_fleet(access_token:string, fleet_id:number, fc_character_id?:number) {
    return await api_status_is(`${API_ENDPOINT}/${fleet_id}/tracking`, {
        method: 'POST',
        token: access_token,
        body: fc_character_id != null ? { fc_character_id } : undefined,
        error: 'Error starting the fleet',
    })
}

/** The viewer's characters that are in an in-game fleet, and who is boss (ESI, one call per character). */
export async function get_my_active_fleets(access_token:string) {
    return await api_request<UserActiveFleet[]>(`${API_ENDPOINT}/current`, {
        token: access_token,
        error: 'Error fetching your in-game fleets',
    })
}

export async function get_fleet_members(access_token:string, id:number) {
    return await api_request<FleetMember[]>(`${API_ENDPOINT}/${id}/members`, {
        token: access_token,
        error: 'Error fetching fleet members',
    })
}

export async function get_fleet_users(access_token:string, fleet_id:number) {
    return await api_request<FleetUsers[]>(`${API_ENDPOINT}/${fleet_id}/users`, {
        token: access_token,
        error: 'Error fetching fleet',
    })
}

export interface FleetRoleVolunteer {
    id: number
    character_id: number
    character_name: string
    role: string
    subtype: string | null
    quantity: number | null
    solar_system_id?: number | null
    solar_system_name?: string | null
}

export async function get_fleet_role_volunteers(access_token: string, fleet_id: number): Promise<FleetRoleVolunteer[]> {
    return await api_request<FleetRoleVolunteer[]>(`${API_ENDPOINT}/${fleet_id}/role-volunteers`, {
        token: access_token,
    })
}

export async function create_fleet_role_volunteer(
    access_token: string,
    fleet_id: number,
    payload: { character_id: number; role: string; subtype?: string | null; quantity?: number | null }
): Promise<FleetRoleVolunteer> {
    return await api_request<FleetRoleVolunteer>(`${API_ENDPOINT}/${fleet_id}/role-volunteers`, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function delete_fleet_role_volunteer(access_token: string, fleet_id: number, volunteer_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/role-volunteers/${volunteer_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function refresh_fleet_motd(access_token: string, fleet_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/refresh-motd`, {
        method: 'POST',
        token: access_token,
    })
}

export async function preping(access_token:string, fleet_id:number) {
    return await api_status_is(`${API_ENDPOINT}/${fleet_id}/preping`, {
        method: 'POST',
        token: access_token,
        error: 'Error creating pre-ping',
    })
}

/** The metrics of one fleet, of several, or (slow to count) of every fleet of the year. */
export async function get_fleets_metrics(access_token:string, fleet_id?:number | number[]) {
    const query = Array.isArray(fleet_id)
        ? `?${fleet_id.map(id => `fleet_ids=${id}`).join('&')}`
        : fleet_id ? `?fleet_id=${fleet_id}` : ''
    return await api_request<FleetMetrics[]>(`${API_ENDPOINT}/metrics${query}`, {
        token: access_token,
        error: 'Error fetching fleet metrics',
    })
}

export async function get_fleet_commander_metrics(access_token:string) {
    return await api_request<FleetCommanderMetrics[]>(`${API_ENDPOINT}/commander-metrics`, {
        token: access_token,
        error: 'Error fetching fleet commander metrics',
    })
}
export async function get_fleet_commanders(access_token:string) {
    return await api_request<FleetCommander[]>(`${API_ENDPOINT}/commanders`, {
        token: access_token,
        error: 'Error fetching fleet commanders',
    })
}

// --- Cyno system assignment (on a pilot volunteered in a cyno fit) ----------

export async function assign_fleet_ship_volunteer_system(
    access_token: string,
    fleet_id: number,
    ship_volunteer_id: number,
    payload: { solar_system_id: number | null; solar_system_name: string | null }
): Promise<FleetShipVolunteer> {
    return await api_request<FleetShipVolunteer>(`${API_ENDPOINT}/${fleet_id}/ship-volunteers/${ship_volunteer_id}`, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}

// --- Fleet roles, worked out from ships --------------------------------------

export type BurstKind = 'armor' | 'shield' | 'skirmish' | 'information' | 'mining'

export interface FleetRolePilot {
    character_id: number
    character_name: string
    ship_id: number
    ship_name: string
    fitting_name: string
    source: 'volunteer' | 'in_fleet'
    in_fleet: boolean
    /** Bursts of the row's kind this pilot runs (links rows only). */
    count: number
    ship_volunteer_id: number | null
    solar_system_id?: number | null
    solar_system_name?: string | null
}

export interface FleetLinkCoverage {
    kind: BurstKind
    label: string
    pilots: FleetRolePilot[]
}

/** Pilots a fleet wants per role; 0 is no target (non-strategic fleets). */
export type FleetRoleWanted = ApiResponse<'EveFleetRoleWanted'>

export interface FleetRoleCoverage {
    /** Logi FC is the one role still signed up for. */
    logi_fc: FleetRoleVolunteer[]
    links: FleetLinkCoverage[]
    cynos: FleetRolePilot[]
    logi: FleetRolePilot[]
    /** A bubble or Micro Jump Field Generator fitted. */
    interdiction: FleetRolePilot[]
    /** Any ECM jammer or ECM burst fitted. */
    ecm: FleetRolePilot[]
    /** Two or more energy neutralizers fitted. */
    neuts: FleetRolePilot[]
    wanted: FleetRoleWanted
}

export async function get_fleet_roles(access_token: string, fleet_id: number): Promise<FleetRoleCoverage> {
    return await api_request<FleetRoleCoverage>(`${API_ENDPOINT}/${fleet_id}/roles`, {
        token: access_token,
    })
}

// --- Ship volunteers (doctrine composition) ----------------------------------

export interface FleetShipVolunteer {
    id: number
    character_id: number
    character_name: string
    fitting_id: number | null
    fleet_fitting_id: number | null
    /** The fit's name; for an off-doctrine hull, the hull's name. */
    fitting_name: string
    ship_id: number
    /** Set when the pilot brings a hull outside the composition. */
    ship_type_id?: number | null
    off_doctrine?: boolean
    /** The fleet's variant left this ship out since the pilot picked it. */
    pick_again?: boolean
    /** Command bursts this pilot runs online. */
    bursts: BurstKind[]
    solar_system_id?: number | null
    solar_system_name?: string | null
}

// --- Fleet composition (doctrine fits + fleet fittings) ---------------------

export type FleetCompositionSource = 'doctrine' | 'catalog' | 'manual'
export type FleetFittingRole = 'primary' | 'secondary' | 'support' | 'utility' | 'alts' | 'capitals'

export interface FleetCompositionEntry {
    /** Stable key: `f:<fitting_id>` for catalog fits, `m:<fleet_fitting_id>` for manual fits. */
    key: string
    fitting_id: number | null
    fleet_fitting_id: number | null
    name: string
    ship_id: number
    ship_name: string
    /** EVE ship class (EveGroup name), e.g. "Dreadnought"; empty when unknown. */
    ship_group: string
    role: FleetFittingRole
    source: FleetCompositionSource
    eft_format: string
    refits: { id: number; name: string }[]
    /** Module name → slot for every module named in the EFT, when the universe cache knows it. */
    module_slots: Record<string, ModuleSlot>
    /** Links / cyno / logi / interdiction / ECM / neuts this fit fills. */
    fit_roles: FleetFitRoles
    /** The Fleet Roles guide it is listed under; null for Capitals and Alts. */
    doctrine_role?: FleetRoleSlug | null
    /** Dread, carrier or FAX, and the one of its class to bring first or next. */
    capital_class?: CapitalClass | null
    capital_order?: CapitalOrder | null
    /** What SRP pays for the hull; 0 when it isn't covered or the viewer can't see SRP. */
    srp_amount?: number
    /** Whether it is one for the viewer to bring. */
    viewer_fit?: ViewerFit
}

export interface FleetFitRoles {
    links: boolean
    /** How many bursts the fit runs at once. */
    burst_slots: number
    bursts_online: Partial<Record<BurstKind, number>>
    bursts_fitted: Partial<Record<BurstKind, number>>
    cyno: boolean
    logi: boolean
    interdiction: boolean
    ecm: boolean
    neuts: boolean
}

export type ModuleSlot = 'high' | 'mid' | 'low' | 'rig'

/** Availability of one composition entry at the fleet's staging location. */
export interface FleetSupplyEntry {
    key: string
    fitting_id: number | null
    fleet_fitting_id: number | null
    /** Outstanding contracts for this fit at staging; null when contracts aren't tracked for it. */
    contracts: number | null
    /** Complete fits buyable from staging sell orders; null when the location has no market data. */
    market_fits: number | null
    /** Items with zero stock on the staging market (why market_fits is 0). */
    market_missing: string[]
}

export interface FleetSupply {
    entries: FleetSupplyEntry[]
}

export interface ShipSelection {
    character_id: number
    fitting_id?: number | null
    fleet_fitting_id?: number | null
    /** A hull outside the composition, instead of a fit. */
    ship_type_id?: number | null
    /** Bursts to run online; omitted = the fit's online bursts. */
    bursts?: BurstKind[] | null
}

/** The hull a character usually flies, as a composition entry; `fleets` = past fleets flown in it. */
export type ShipSuggestion = ApiResponse<'ShipSuggestionResponse'>

export interface MyFleetPilot {
    character_id: number
    character_name: string
    /** Joined a tracked fleet in the last 30 days. */
    recent_fleets: boolean
    /** Main in the Minmatar Fleet Academy: may bring the fleet's Academy fits. */
    can_fly_academy?: boolean
    selection: ShipSelection | null
    /** What they usually fly, until the caller first saves on this fleet. */
    suggestion?: ShipSuggestion | null
}

export async function get_fleet_my_pilots(access_token: string, fleet_id: number): Promise<MyFleetPilot[]> {
    return await api_request<MyFleetPilot[]>(`${API_ENDPOINT}/${fleet_id}/my-pilots`, {
        token: access_token,
    })
}

/** Replace the caller's ship volunteers: one ship per listed character, none = not flying. */
export async function set_my_ship_volunteers(access_token: string, fleet_id: number, selections: ShipSelection[]): Promise<FleetShipVolunteer[]> {
    return await api_request<FleetShipVolunteer[]>(`${API_ENDPOINT}/${fleet_id}/my-ship-volunteers`, {
        method: 'PUT',
        token: access_token,
        body: { selections },
    })
}

/** A custom EFT fit the caller has used on one of their fleets before. */
export interface MyFleetFitting {
    name: string
    ship_id: number
    ship_name: string
    eft_format: string
}

export async function get_my_fleet_fittings(access_token: string): Promise<MyFleetFitting[]> {
    return await api_request<MyFleetFitting[]>(`${API_ENDPOINT}/my-fittings`, {
        token: access_token,
    })
}

export async function get_fleet_supply(access_token: string, fleet_id: number): Promise<FleetSupply> {
    return await api_request<FleetSupply>(`${API_ENDPOINT}/${fleet_id}/supply`, {
        token: access_token,
    })
}

export type FleetComing = ApiResponse<'FleetComingResponse'>
export type FleetComingCharacter = ApiResponse<'FleetComingCharacter'>

/** What the caller brings, what I'm coming would sign up, and how many are coming in each ship. */
export async function get_fleet_coming(access_token: string, fleet_id: number): Promise<FleetComing> {
    return await api_request<FleetComing>(`${API_ENDPOINT}/${fleet_id}/coming`, {
        token: access_token,
    })
}

/** I'm coming: every character of the plan in its ship, or only the answer while the fleet has no ships. */
export async function say_coming(access_token: string, fleet_id: number): Promise<FleetComing> {
    return await api_request<FleetComing>(`${API_ENDPOINT}/${fleet_id}/coming`, {
        method: 'POST',
        token: access_token,
    })
}

/** I can't make it: takes every one of the caller's ships off the fleet. */
export async function cant_make_it(access_token: string, fleet_id: number): Promise<FleetComing> {
    return await api_request<FleetComing>(`${API_ENDPOINT}/${fleet_id}/coming`, {
        method: 'DELETE',
        token: access_token,
    })
}

/** Payload target for volunteers/refits: catalog fit or manual fleet fit. */
export const composition_target = (entry: FleetCompositionEntry) =>
    entry.fitting_id ? { fitting_id: entry.fitting_id } : { fleet_fitting_id: entry.fleet_fitting_id as number }

export async function get_fleet_composition(access_token: string, fleet_id: number): Promise<FleetCompositionEntry[]> {
    return await api_request<FleetCompositionEntry[]>(`${API_ENDPOINT}/${fleet_id}/composition`, {
        token: access_token,
    })
}

export async function create_fleet_fitting(
    access_token: string,
    fleet_id: number,
    payload: { fitting_id?: number | null; eft_format?: string | null; role?: FleetFittingRole }
): Promise<FleetCompositionEntry> {
    return await api_request<FleetCompositionEntry>(`${API_ENDPOINT}/${fleet_id}/fittings`, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function delete_fleet_fitting(access_token: string, fleet_id: number, fleet_fitting_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/fittings/${fleet_fitting_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function get_fleet_ship_volunteers(access_token: string, fleet_id: number): Promise<FleetShipVolunteer[]> {
    return await api_request<FleetShipVolunteer[]>(`${API_ENDPOINT}/${fleet_id}/ship-volunteers`, {
        token: access_token,
    })
}


export async function delete_fleet_ship_volunteer(access_token: string, fleet_id: number, volunteer_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/ship-volunteers/${volunteer_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

// --- Fleet refits (cargo to carry per doctrine fit) --------------------------

export interface FleetRefitModule {
    name: string
    quantity: number
    type_id: number | null
}

export interface FleetRefit {
    id: number
    fitting_id: number | null
    fleet_fitting_id: number | null
    fitting_name: string
    ship_id: number
    refit_id: number | null
    name: string
    cargo_modules: string
    modules: FleetRefitModule[]
    notes: string
    /** Full EFT of the refitted ship; empty for plain cargo lists. */
    eft_format: string
    /** In-game saved fitting created under the FC, until the fleet closes. */
    esi_fitting_id: number | null
}

/** One slot swap: fitted module out, cargo module in. */
export interface FleetRefitSwap {
    module_out: string
    module_in: string
}

export interface FleetRefitRequest {
    fitting_id?: number | null
    fleet_fitting_id?: number | null
    refit_id?: number | null
    name?: string | null
    cargo_modules?: string | null
    notes?: string | null
    /** Custom refit from slot swaps; the backend derives cargo/notes and saves the fit in-game. */
    swaps?: FleetRefitSwap[] | null
}

/** Whether the FC can save refits / custom fits in-game (needs an ESI scope). */
export interface FleetFittingAccess {
    can_publish: boolean
    scope: string
    token_type: string
    character_id: number | null
    character_name: string | null
}

export async function get_fleet_fitting_access(access_token: string, fleet_id: number): Promise<FleetFittingAccess> {
    return await api_request<FleetFittingAccess>(`${API_ENDPOINT}/${fleet_id}/fitting-access`, {
        token: access_token,
    })
}

export async function get_fleet_refits(access_token: string, fleet_id: number): Promise<FleetRefit[]> {
    return await api_request<FleetRefit[]>(`${API_ENDPOINT}/${fleet_id}/refits`, {
        token: access_token,
    })
}

export async function create_fleet_refit(access_token: string, fleet_id: number, payload: FleetRefitRequest): Promise<FleetRefit> {
    return await api_request<FleetRefit>(`${API_ENDPOINT}/${fleet_id}/refits`, {
        method: 'POST',
        token: access_token,
        body: payload,
    })
}

export async function delete_fleet_refit(access_token: string, fleet_id: number, refit_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/refits/${refit_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export interface FleetKillmail {
    killmail_id:            number;
    killmail_time:          string;
    outcome:                'kill' | 'loss';
    solar_system_id:        number;
    solar_system_name:      string;
    victim_ship_type_id:    number | null;
    victim_ship_name:       string;
    victim_character_id:    number | null;
    victim_character_name:  string;
    isk_value:              number;
    fleet_pilots:           number;
    is_capsule:             boolean;
}

export interface FleetKills {
    fleet_id:           number;
    tracked:            boolean;
    isk_destroyed:      number;
    isk_lost:           number;
    ships_destroyed:    number;
    pods_destroyed:     number;
    ships_lost:         number;
    pods_lost:          number;
    killmails:          FleetKillmail[];
}

export async function get_fleet_kills(access_token: string, fleet_id: number): Promise<FleetKills> {
    return await api_request<FleetKills>(`${API_ENDPOINT}/${fleet_id}/kills`, {
        token: access_token,
    })
}

/** A fleet's distinct characters, kills and, with ore, mining totals. */
export type FleetResult = ApiResponse<'EveFleetResultResponse'>
export type FleetResultOre = ApiResponse<'EveFleetResultOre'>

// The endpoint's limit on ids in one call.
const MAX_RESULT_FLEETS = 100

// Stored kill totals, pilot counts and mining totals of finished fleets. A fleet with none of them is left out.
export async function get_fleet_results(access_token: string, fleet_ids: number[]): Promise<FleetResult[]> {
    const batches = Array.from(
        { length: Math.ceil(fleet_ids.length / MAX_RESULT_FLEETS) },
        (_, index) => fleet_ids.slice(index * MAX_RESULT_FLEETS, (index + 1) * MAX_RESULT_FLEETS),
    )
    const rows = await Promise.all(batches.map(ids =>
        api_request<FleetResult[]>(`${API_ENDPOINT}/results?fleet_ids=${ids.join(',')}`, {
            token: access_token,
        })
    ))

    return rows.flat()
}

// Every ship the caller lost in a fleet, and what became of its SRP claim.
export async function get_fleet_my_srp(access_token: string, fleet_id: number): Promise<FleetSrpLoss[]> {
    return await api_request<FleetSrpLoss[]>(`${API_ENDPOINT}/${fleet_id}/my-srp`, {
        token: access_token,
    })
}

export interface MissingSignups {
    pilots: { character_id: number; character_name: string; ship_name: string; cyno: boolean }[];
    last_nudge: { sent_at: string; players: number; delivered: number; failed: number } | null;
    next_nudge_at: string | null;
}

// FC and managers: signed-up pilots not in the live fleet, and the last DM nudge.
export async function get_fleet_missing_signups(access_token: string, fleet_id: number): Promise<MissingSignups> {
    return await api_request<MissingSignups>(`${API_ENDPOINT}/${fleet_id}/missing-signups`, {
        token: access_token,
    })
}

// Queue one DM per player who signed up but is not in fleet. 429 while cooling down.
export async function nudge_fleet_missing_signups(access_token: string, fleet_id: number): Promise<{ pilots: number }> {
    return await api_request<{ pilots: number }>(`${API_ENDPOINT}/${fleet_id}/missing-signups/nudge`, {
        method: 'POST',
        token: access_token,
    })
}

export type FleetFights = ApiResponse<'EveFleetFightsResponse'>
export type FleetFightRound = ApiResponse<'FleetFightRound'>
export type FleetFightKillmail = ApiResponse<'FleetFightKillmail'>
export type FleetFightEvent = ApiResponse<'FleetFightEvent'>

/**
 * The fleet's killmails cut into rounds. Null when the viewer may not see
 * them (403: while live, only the FC, fleet managers and pilots in fleet).
 */
export async function get_fleet_fights(access_token: string, fleet_id: number): Promise<FleetFights | null> {
    return await api_request<FleetFights | null>(`${API_ENDPOINT}/${fleet_id}/fights`, {
        token: access_token,
        allow: [403, 404],
    })
}

// Fleet managers fix where rounds start and end; each returns the re-cut timeline.
export async function merge_fleet_fights(access_token: string, fleet_id: number, start: string, end: string): Promise<FleetFights> {
    return await api_request<FleetFights>(`${API_ENDPOINT}/${fleet_id}/fights/merge`, {
        method: 'POST',
        token: access_token,
        body: { start, end },
    })
}

export async function split_fleet_fights(access_token: string, fleet_id: number, at: string): Promise<FleetFights> {
    return await api_request<FleetFights>(`${API_ENDPOINT}/${fleet_id}/fights/split`, {
        method: 'POST',
        token: access_token,
        body: { at },
    })
}

export async function undo_fleet_fights_edit(access_token: string, fleet_id: number, edit_id: number): Promise<FleetFights> {
    return await api_request<FleetFights>(`${API_ENDPOINT}/${fleet_id}/fights/edits/${edit_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function reset_fleet_fights(access_token: string, fleet_id: number): Promise<FleetFights> {
    return await api_request<FleetFights>(`${API_ENDPOINT}/${fleet_id}/fights/edits`, {
        method: 'DELETE',
        token: access_token,
    })
}

// --- After action reports (docs/fleets/after-action-reports.md) ------------

export type FleetAar = ApiResponse<'FleetAarResponse'>
export type FleetAarMoment = ApiResponse<'FleetAarMoment'>
export type FleetAarBattleReport = ApiResponse<'FleetAarBattleReport'>
export type FleetAarRequest = ApiRequest<'FleetAarRequest'>
export type FleetAarImageUpload = ApiResponse<'FleetAarImageUpload'>

/** The posted report; null when there is none, or the viewer may not see the fleet. */
export async function get_fleet_aar(access_token: string, fleet_id: number): Promise<FleetAar | null> {
    return await api_request<FleetAar | null>(`${API_ENDPOINT}/${fleet_id}/aar`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** What the FC writes from: the saved report, or the times and numbers to start with. Managers only. */
export async function get_fleet_aar_draft(access_token: string, fleet_id: number): Promise<FleetAar> {
    return await api_request<FleetAar>(`${API_ENDPOINT}/${fleet_id}/aar/draft`, {
        token: access_token,
    })
}

export async function save_fleet_aar(access_token: string, fleet_id: number, report: FleetAarRequest): Promise<FleetAar> {
    return await api_request<FleetAar>(`${API_ENDPOINT}/${fleet_id}/aar`, {
        method: 'PUT',
        token: access_token,
        body: report,
    })
}

/** A signed link for one screenshot: a JPEG of exactly this many bytes. */
export async function start_fleet_aar_image(access_token: string, fleet_id: number, size: number): Promise<FleetAarImageUpload> {
    return await api_request<FleetAarImageUpload>(`${API_ENDPOINT}/${fleet_id}/aar/images`, {
        method: 'POST',
        token: access_token,
        body: { size },
    })
}

/** A /brs battle report of the fights that start at these times, put on the fleet's report. */
export async function make_fleet_battle_report(access_token: string, fleet_id: number, starts: string[], replace = false): Promise<FleetAarBattleReport> {
    return await api_request<FleetAarBattleReport>(`${API_ENDPOINT}/${fleet_id}/aar/battle-report`, {
        method: 'POST',
        token: access_token,
        body: { starts, replace },
    })
}

// --- Share the fight: videos, combat logs and screenshots ------------------
// docs/fleets/share-the-fight.md

/** What a fleet's pilots shared, and what the viewer still can. */
export type FleetMedia = ApiResponse<'FleetMediaResponse'>
export type FleetMediaItem = ApiResponse<'FleetMediaItem'>
export type FleetVideoCheck = ApiResponse<'FleetVideoResponse'>
export type FleetScreenshotUpload = ApiResponse<'FleetScreenshotUpload'>

/** null when there is no such fleet for the viewer. */
export async function get_fleet_media(access_token: string, fleet_id: number): Promise<FleetMedia | null> {
    return await api_request<FleetMedia | null>(`${API_ENDPOINT}/${fleet_id}/media`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** Share a YouTube video; `check` only says whether it can be shared. */
export async function share_fleet_video(access_token: string, fleet_id: number, url: string, check = false): Promise<FleetVideoCheck> {
    return await api_request<FleetVideoCheck>(`${API_ENDPOINT}/${fleet_id}/media/videos`, {
        method: 'POST',
        token: access_token,
        body: { url, check },
    })
}

/** A signed link for one screenshot: a JPEG of exactly this many bytes. */
export async function start_fleet_screenshot(access_token: string, fleet_id: number, size: number): Promise<FleetScreenshotUpload> {
    return await api_request<FleetScreenshotUpload>(`${API_ENDPOINT}/${fleet_id}/media/screenshots/upload`, {
        method: 'POST',
        token: access_token,
        body: { size },
    })
}

/** Show the viewer's uploaded screenshots on the fleet. */
export async function share_fleet_screenshots(access_token: string, fleet_id: number, ids: number[]): Promise<void> {
    await api_request(`${API_ENDPOINT}/${fleet_id}/media/screenshots`, {
        method: 'POST',
        token: access_token,
        body: { ids },
    })
}

/** DM the viewer the link to the combat log form, to open on their PC. */
export async function send_fleet_log_link(access_token: string, fleet_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/media/log-link`, { method: 'POST', token: access_token })
}

export async function remove_fleet_media(access_token: string, fleet_id: number, media_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/${fleet_id}/media/${media_id}`, { method: 'DELETE', token: access_token })
}

/** Ask the pilot who shared a video, the FC and the media team to mute or remove the viewer. */
export async function ask_fleet_media_change(access_token: string, fleet_id: number, media_id: number, note: string): Promise<void> {
    await api_request(`${API_ENDPOINT}/${fleet_id}/media/${media_id}/request`, {
        method: 'POST',
        token: access_token,
        body: { note },
    })
}

// --- Overview: where the viewer's characters are ---------------------------

/** One of the viewer's characters; no location when its token lacks esi-location.read_location.v1. */
export type FleetPilotLocation = ApiResponse<'MyPilotLocationResponse'>

export async function get_fleet_my_pilot_locations(access_token: string, fleet_id: number): Promise<FleetPilotLocation[]> {
    return await api_request<FleetPilotLocation[]>(`${API_ENDPOINT}/${fleet_id}/my-pilot-locations`, {
        token: access_token,
    })
}

// --- Participants after the fleet ------------------------------------------

/**
 * Who flew a fleet: the people in join order with their ships, each pilot
 * once by the ship they flew longest, the in-fleet count over time, the
 * roles flown, and (for the fleet's managers only, else null) the no-shows.
 */
export type FleetParticipants = ApiResponse<'FleetParticipantsResponse'>

export type FleetBattleReport = ApiResponse<'FleetBattleReportResponse'>
export type FleetBattleSegment = ApiResponse<'FleetBattleSegment'>

/** The fleet's battle report, or a window of it; null when the viewer may not see it. */
export async function get_fleet_battle_report(access_token: string, fleet_id: number, scope: BattleScope = {}): Promise<FleetBattleReport | null> {
    const params = new URLSearchParams()
    if (scope.segment) params.set('segment', scope.segment.toString())
    else if (scope.start && scope.end) {
        params.set('start', scope.start)
        params.set('end', scope.end)
    }
    if (scope.sides) params.set('sides', scope.sides)
    const query = params.size ? `?${params}` : ''
    return await api_request<FleetBattleReport | null>(`${API_ENDPOINT}/${fleet_id}/fights/report${query}`, {
        token: access_token,
        allow: [403, 404],
    })
}

// The fleet's FC saves and removes battle report windows for everyone.
export async function create_fleet_battle_segment(access_token: string, fleet_id: number, name: string, start: string, end: string): Promise<FleetBattleSegment> {
    return await api_request<FleetBattleSegment>(`${API_ENDPOINT}/${fleet_id}/fights/segments`, {
        method: 'POST',
        token: access_token,
        body: { name, start, end },
    })
}

export async function delete_fleet_battle_segment(access_token: string, fleet_id: number, segment_id: number): Promise<void> {
    await api_request<null>(`${API_ENDPOINT}/${fleet_id}/fights/segments/${segment_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export type FleetPublicKills = ApiResponse<'FleetPublicKillsResponse'>

/** A finished fleet's killmails for anyone, signed in or not; null when it isn't public. */
export async function get_fleet_public_kills(fleet_id: number): Promise<FleetPublicKills | null> {
    return await api_request<FleetPublicKills | null>(`${API_ENDPOINT}/${fleet_id}/public-kills`, {
        allow: [404],
    })
}

// Mining fleets (docs/fleets/mining-tracking.md).
export type FleetMining = ApiResponse<'FleetMiningResponse'>
export type FleetMiningPilot = ApiResponse<'FleetMiningPilot'>
export type FleetMiningOre = ApiResponse<'FleetMiningOre'>
export type FleetMiningTimeline = ApiResponse<'FleetMiningTimeline'>
export type FleetMiningEvent = ApiResponse<'FleetMiningEvent'>

/** Ore mined per pilot while they were in the in-game fleet. */
export async function get_fleet_mining(access_token: string, fleet_id: number): Promise<FleetMining> {
    return await api_request<FleetMining>(`${API_ENDPOINT}/${fleet_id}/mining`, {
        token: access_token,
    })
}

/** Who flew; with ``engagement`` (a 1-based rounds position) only that engagement. */
export async function get_fleet_participants(access_token: string, fleet_id: number, engagement?: number): Promise<FleetParticipants> {
    const query = engagement ? `?engagement=${engagement}` : ''
    return await api_request<FleetParticipants>(`${API_ENDPOINT}/${fleet_id}/participants${query}`, {
        token: access_token,
    })
}

// Private fleets and ship targets (docs/fleets/private-fleets.md).

export type FleetInvites = ApiResponse<'FleetInvitesResponse'>
export type FleetInvitePilot = ApiResponse<'InvitePilot'>
export type FleetInviteWave = ApiResponse<'InviteWave'>
export type FleetWavePreview = ApiResponse<'WavePreviewResponse'>
export type FleetWaveRequest = ApiRequest<'WaveRequest'>
export type FleetInviteCandidate = ApiResponse<'InviteCandidate'>
export type ShipTargetProgress = ApiResponse<'ShipTargetProgress'>
export type ShipTargetLine = ApiRequest<'ShipTargetLine'>

/** The FC's view of a fleet's invites (and Strategic FCs', on a private fleet). */
export async function get_fleet_invites(access_token:string, fleet_id:number) {
    return await api_request<FleetInvites>(`${API_ENDPOINT}/${fleet_id}/invites`, {
        token: access_token,
        error: 'Error fetching fleet invites',
    })
}

/** Who a send with these picks would reach. */
export async function preview_fleet_wave(access_token:string, fleet_id:number, wave:FleetWaveRequest) {
    return await api_request<FleetWavePreview>(`${API_ENDPOINT}/${fleet_id}/invites/preview`, {
        method: 'POST',
        token: access_token,
        body: wave,
    })
}

/** Invite the new players in these picks. Throws with the backend's reason. */
export async function send_fleet_wave(access_token:string, fleet_id:number, wave:FleetWaveRequest) {
    return await api_request<{ number: number, invited: number, will_dm: number }>(`${API_ENDPOINT}/${fleet_id}/invites/waves`, {
        method: 'POST',
        token: access_token,
        body: wave,
    })
}

/** DM everyone who hasn't answered once more; 429 while cooling down. */
export async function reping_fleet_invites(access_token:string, fleet_id:number) {
    return await api_request<{ pilots: number }>(`${API_ENDPOINT}/${fleet_id}/invites/reping`, {
        method: 'POST',
        token: access_token,
    })
}

/**
 * Groups, corporations and pilots to invite.
 * `timezones` is the dialog's timezone choice, for each group's in-timezone count.
 */
export async function get_fleet_invite_candidates(access_token:string, fleet_id:number, q:string, timezones:string[] = []) {
    const zones = timezones.length > 0 ? `&timezones=${encodeURIComponent(timezones.join(','))}` : ''
    return await api_request<FleetInviteCandidate[]>(`${API_ENDPOINT}/${fleet_id}/invites/candidates?q=${encodeURIComponent(q)}${zones}`, {
        token: access_token,
    }) ?? []
}

export type FleetResolveNames = ApiResponse<'ResolveNamesResponse'>
export type FleetResolvedPilot = ApiResponse<'ResolvedPilot'>

/** Match a paste of character or Discord names to pilots for the wave form. */
export async function resolve_fleet_invite_names(access_token:string, fleet_id:number, text:string) {
    return await api_request<FleetResolveNames>(`${API_ENDPOINT}/${fleet_id}/invites/resolve`, {
        method: 'POST',
        token: access_token,
        body: { text },
    }) ?? { matched: [], not_found: [] }
}

/** Sit out a fleet you were invited to. */
export async function sit_out_fleet(access_token:string, fleet_id:number) {
    return await api_request<{ invite_id: number, answer: string }>(`${API_ENDPOINT}/${fleet_id}/invites/me/out`, {
        method: 'POST',
        token: access_token,
    })
}

export async function declassify_fleet(access_token:string, fleet_id:number) {
    return await api_request<{ fleet_id: number, declassified_at: string }>(`${API_ENDPOINT}/${fleet_id}/declassify`, {
        method: 'POST',
        token: access_token,
    })
}

export async function get_fleet_targets(access_token:string, fleet_id:number) {
    return await api_request<ShipTargetProgress[]>(`${API_ENDPOINT}/${fleet_id}/targets`, {
        token: access_token,
    }) ?? []
}

/** Replace the fleet's ship targets. Throws with the backend's reason. */
export async function put_fleet_targets(access_token:string, fleet_id:number, lines:ShipTargetLine[]) {
    return await api_request<ShipTargetProgress[]>(`${API_ENDPOINT}/${fleet_id}/targets`, {
        method: 'PUT',
        token: access_token,
        body: { lines },
    })
}

export type TargetSuggestions = ApiResponse<'TargetSuggestionsResponse'>
export type PastTargetFleet = ApiResponse<'PastTargetFleet'>
export type UnmatchedHull = ApiResponse<'UnmatchedHull'>
export type TargetLineOwner = ApiResponse<'TargetLineOwner'>
export type TargetLineOwners = ApiResponse<'TargetLineOwnersResponse'>
export type MyTargetHangar = ApiResponse<'MyTargetHangarResponse'>

/** Lines to start the targets from: the doctrine's EVE groups and your past fleets. */
export async function get_target_suggestions(access_token:string, fleet_id:number) {
    return await api_request<TargetSuggestions>(`${API_ENDPOINT}/${fleet_id}/targets/suggestions`, {
        token: access_token,
    }) ?? { doctrine: [], past_fleets: [] }
}

/** Hulls signed up that no target line counts. */
export async function get_unmatched_hulls(access_token:string, fleet_id:number) {
    return await api_request<UnmatchedHull[]>(`${API_ENDPOINT}/${fleet_id}/targets/unmatched`, {
        token: access_token,
    }) ?? []
}

/** Who owns a ship for this seat and can fly it, the most likely to come first. Strategic FCs only. */
export async function get_target_line_owners(access_token:string, fleet_id:number, target_id:number) {
    return await api_request<TargetLineOwners>(`${API_ENDPOINT}/${fleet_id}/targets/${target_id}/owners`, {
        token: access_token,
        error: 'Error fetching pilots for this ship',
    })
}

/** For the ship picker: which line each doctrine hull counts toward, and what your characters own. */
export async function get_my_target_hangar(access_token:string, fleet_id:number) {
    return await api_request<MyTargetHangar>(`${API_ENDPOINT}/${fleet_id}/targets/mine`, {
        token: access_token,
    }) ?? { lines_by_ship: [], hangars: [] }
}

// An FC mails their fleet's pilots from their own character (docs/fleets/fc-mail.md).

export type FleetMailOverview = ApiResponse<'FleetMailOverviewResponse'>
export type FleetMail = ApiResponse<'FleetMailResponse'>
export type FleetMailBatch = ApiResponse<'FleetMailBatchResponse'>
export type FleetMailSender = ApiResponse<'FleetMailSender'>
export type FleetMailRequest = ApiRequest<'CreateFleetMailRequest'>

/** The compose options and every mail sent so far. 403 when the viewer may not mail this fleet. */
export async function get_fleet_mail(access_token:string, fleet_id:number) {
    return await api_request<FleetMailOverview | null>(`${API_ENDPOINT}/${fleet_id}/mails`, {
        token: access_token,
        allow: [403],
        error: 'Error fetching fleet mail',
    })
}

/** Queue a mail to the fleet's pilots. Throws with the backend's reason. */
export async function send_fleet_mail(access_token:string, fleet_id:number, mail:FleetMailRequest) {
    return await api_request<FleetMail>(`${API_ENDPOINT}/${fleet_id}/mails`, {
        method: 'POST',
        token: access_token,
        body: mail,
    })
}

/** Send a mail's failed batches again. Throws with the backend's reason. */
export async function retry_fleet_mail(access_token:string, fleet_id:number, mail_id:number) {
    return await api_request<FleetMail>(`${API_ENDPOINT}/${fleet_id}/mails/${mail_id}/retry`, {
        method: 'POST',
        token: access_token,
    })
}

export type FleetScouting = ApiResponse<'FleetScoutingResponse'>
export type ScoutRequest = FleetScouting['requests'][number]
export type ScoutReport = NonNullable<ScoutRequest['report']>
export type ScoutOption = FleetScouting['locations'][number]
export type ScoutedPilots = ApiResponse<'FleetScoutedPilotsResponse'>

const scouting = (fleet_id: number, path = '') => `${API_ENDPOINT}/${fleet_id}/scouting${path}`

/** The Scouting tab (docs/fleets/scouting.md): for the FC, Strategic FCs and Recon. */
export async function get_fleet_scouting(access_token: string, fleet_id: number): Promise<FleetScouting> {
    return await api_request<FleetScouting>(scouting(fleet_id), { token: access_token })
}

/** Everyone in the newest report on a request. */
export async function get_scouted_pilots(access_token: string, fleet_id: number, request_id: number): Promise<ScoutedPilots> {
    return await api_request<ScoutedPilots>(scouting(fleet_id, `/${request_id}/pilots`), { token: access_token })
}

/** Ask Recon to watch locations or groups. */
export async function ask_for_scouting(access_token: string, fleet_id: number, body: ApiRequest<'FleetScoutingAskRequest'>): Promise<FleetScouting> {
    return await api_request<FleetScouting>(scouting(fleet_id), { method: 'POST', token: access_token, body })
}

/** The FC takes a request back. */
export async function take_back_scouting(access_token: string, fleet_id: number, request_id: number): Promise<FleetScouting> {
    return await api_request<FleetScouting>(scouting(fleet_id, `/${request_id}`), { method: 'DELETE', token: access_token })
}

/** A scout takes a request. */
export async function take_scouting(access_token: string, fleet_id: number, request_id: number): Promise<FleetScouting> {
    return await api_request<FleetScouting>(scouting(fleet_id, `/${request_id}/claim`), { method: 'POST', token: access_token })
}

/** The scout hands it back. */
export async function hand_back_scouting(access_token: string, fleet_id: number, request_id: number): Promise<FleetScouting> {
    return await api_request<FleetScouting>(scouting(fleet_id, `/${request_id}/claim`), { method: 'DELETE', token: access_token })
}

/** Send Local, or that nobody is there, to the FC. */
export async function send_scouting(access_token: string, fleet_id: number, request_id: number, body: ApiRequest<'FleetScoutingReportRequest'>): Promise<FleetScouting> {
    return await api_request<FleetScouting>(scouting(fleet_id, `/${request_id}/reports`), { method: 'POST', token: access_token, body })
}
