import type {
    UniverseStructure, UniverseStructureReported,
    UniverseStructureCondition,
    UniverseStructureTarget,
    UniverseStructureList,
    UniverseStructureMatch,
    UniverseStructureReport,
    UniverseTimerList,
    UniverseMoonList,
    UniverseMoonChoiceList,
    UniverseMoonReport,
    JumpAskRequest,
    JumpCynoPilot,
    JumpRoute,
    JumpShips,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/universe`

export async function get_universe_structures(access_token:string) {
    return await api_request<UniverseStructureList>(`${API_ENDPOINT}/structures`, {
        token: access_token,
        error: 'Error fetching structures',
    })
}

export async function match_universe_structures(access_token:string, system_name:string, type_id:number, name:string, moon_id?: number | null) {
    return await api_request<UniverseStructureMatch>(`${API_ENDPOINT}/structures/match`, {
        method: 'POST',
        token: access_token,
        body: { system_name, type_id, name, ...(moon_id != null ? { moon_id } : {}) },
    })
}

export async function report_universe_structure(access_token:string, report:UniverseStructureReport) {
    return await api_request<UniverseStructureReported>(`${API_ENDPOINT}/structures/report`, {
        method: 'POST',
        token: access_token,
        body: report,
    })
}

export async function set_universe_structure_visibility(access_token:string, structure_id:number, visibility:string) {
    return await api_request<UniverseStructure>(`${API_ENDPOINT}/structures/${structure_id}/visibility`, {
        method: 'PATCH',
        token: access_token,
        body: { visibility },
    })
}

export async function confirm_universe_structure(access_token:string, structure_id:number) {
    return await api_request<UniverseStructure>(`${API_ENDPOINT}/structures/${structure_id}/confirm`, {
        method: 'POST',
        token: access_token,
    })
}

export async function set_universe_structure_target(access_token:string, structure_id:number, target:UniverseStructureTarget) {
    return await api_request<UniverseStructure>(`${API_ENDPOINT}/structures/${structure_id}/target`, {
        method: 'PUT',
        token: access_token,
        body: target,
    })
}

export async function set_universe_structure_condition(access_token:string, structure_id:number, condition:UniverseStructureCondition['condition']) {
    return await api_request<UniverseStructure>(`${API_ENDPOINT}/structures/${structure_id}/condition`, {
        method: 'PUT',
        token: access_token,
        body: { condition },
    })
}

export async function get_universe_timers(access_token:string) {
    return await api_request<UniverseTimerList>(`${API_ENDPOINT}/timers`, {
        token: access_token,
        error: 'Error fetching timers',
    })
}

export async function get_universe_moon_choices(access_token:string, system_name:string) {
    const params = new URLSearchParams({ system_name })
    // 403: the pilot cannot see moons, so the report continues without a picker.
    return await api_request<UniverseMoonChoiceList>(`${API_ENDPOINT}/moons/choices?${params}`, {
        token: access_token,
        allow: [403],
    })
}

export async function clear_universe_moon_drill(access_token: string, moon_id: number) {
    return await api_request<{ status: string }>(`${API_ENDPOINT}/moons/${moon_id}/clear-drill`, {
        method: 'POST',
        token: access_token,
    })
}

export async function get_universe_moons(access_token:string, query:{ page?: number, q?: string, rarity?: number, hide_unprofitable?: boolean } = {}) {
    const params = new URLSearchParams()
    if (query.page && query.page > 1) params.set('page', String(query.page))
    if (query.q) params.set('q', query.q)
    if (query.rarity) params.set('rarity', String(query.rarity))
    if (query.hide_unprofitable) params.set('hide_unprofitable', 'true')
    const search = params.size > 0 ? `?${params}` : ''
    return await api_request<UniverseMoonList>(`${API_ENDPOINT}/moons${search}`, {
        token: access_token,
        error: 'Error fetching moons',
    })
}

export async function report_universe_moons(access_token:string, paste:string) {
    return await api_request<UniverseMoonReport>(`${API_ENDPOINT}/moons/report`, {
        method: 'POST',
        token: access_token,
        body: { paste },
    })
}

export async function get_jump_ships(access_token:string) {
    return await api_request<JumpShips>(`${API_ENDPOINT}/jump-planner/ships`, {
        token: access_token,
        error: 'Error fetching your capitals',
    })
}

export async function get_jump_route(access_token:string, query:string) {
    return await api_request<JumpRoute>(`${API_ENDPOINT}/jump-planner/route?${query}`, {
        token: access_token,
        error: 'Error planning the route',
    })
}

export async function ask_for_cynos(access_token:string, body:JumpAskRequest) {
    return await api_request(`${API_ENDPOINT}/jump-planner/asks`, {
        method: 'POST',
        token: access_token,
        body,
    })
}

export async function take_back_cynos(access_token:string, ask_id:number) {
    return await api_request(`${API_ENDPOINT}/jump-planner/asks/${ask_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function watch_undock(access_token:string, body:{ ship_type_id: number, character_id: number, system_id: number }) {
    return await api_request(`${API_ENDPOINT}/jump-planner/undock-watches`, {
        method: 'POST',
        token: access_token,
        body,
    })
}

export async function get_cyno_pilots(access_token:string) {
    return await api_request<JumpCynoPilot[]>(`${API_ENDPOINT}/jump-planner/cyno-pilots`, {
        token: access_token,
        error: 'Error fetching your pilots',
    })
}

export async function set_cyno_pilot(access_token:string, character_id:number, can_be_asked:boolean) {
    return await api_request(`${API_ENDPOINT}/jump-planner/cyno-pilots/${character_id}`, {
        method: 'PUT',
        token: access_token,
        body: { can_be_asked },
    })
}
