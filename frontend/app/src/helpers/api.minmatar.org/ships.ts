import type { Fitting, FittingCheck, FittingSkillPlan, FittingSupplyPlace, HullPilot } from '@dtypes/api.minmatar.org'
import { api_request, type ApiToken } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/fittings`

export async function get_fittings() {
    return await api_request<Fitting[]>(API_ENDPOINT, {
        error: 'Error fetching sigs',
    })
}

export async function get_fitting_by_id(id:number) {
    return await api_request<Fitting>(`${API_ENDPOINT}/${id}`, {
        error: 'Error fetching sigs',
    })
}

/** Minimum and Optimal skill plans for a fit, and what one of the viewer's characters (the main when left out) has left of them; 404 (thrown) when it can't be rated yet. */
export async function get_fitting_skill_plan(id:number, token?:ApiToken, character_id?:number, signal?:AbortSignal) {
    return await api_request<FittingSkillPlan>(`${API_ENDPOINT}/${id}/skill-plan${character_id ? `?character_id=${character_id}` : ''}`, {
        token,
        signal,
        error: 'Error fetching skill plan',
    })
}

/** Whether the fit fits with one of the viewer's characters (the main when left out), or with every skill at V signed out. */
export async function get_fitting_check(id:number, token?:ApiToken, character_id?:number, signal?:AbortSignal) {
    return await api_request<FittingCheck>(`${API_ENDPOINT}/${id}/check${character_id ? `?character_id=${character_id}` : ''}`, {
        token,
        signal,
        error: 'Error checking the fit',
    })
}

/** What is for sale at home, and in the deployments the viewer may know about. */
export async function get_fitting_supply(id:number, token?:ApiToken, signal?:AbortSignal) {
    return await api_request<FittingSupplyPlace[]>(`${API_ENDPOINT}/${id}/supply`, {
        token,
        signal,
        error: 'Error fetching contracts',
    })
}

/** The alliance's top five in the hull; 403 (thrown) outside the alliance. */
export async function get_fitting_pilots(id:number, token:string, signal?:AbortSignal) {
    return await api_request<HullPilot[]>(`${API_ENDPOINT}/${id}/pilots`, {
        token,
        signal,
        error: 'Error fetching pilots',
    })
}
