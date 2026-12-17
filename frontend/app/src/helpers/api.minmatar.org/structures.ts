import type { StructurePing, StructureTimer, StructureTimerAlreadyReported, CreatedStructureTimer, StructureTimerPatch, StructureTimerRequest, VerifyStructureTimerRequest } from '@dtypes/api.minmatar.org'
import { api_request, api_response, api_status_is, read_json } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/structures/`

export async function get_structure_timers(access_token:string, active:boolean = true) {
    return await api_request<StructureTimer[]>(`${API_ENDPOINT}timers?active=${JSON.stringify(active)}`, {
        token: access_token,
        error: 'Error fetching structure timers',
    })
}

/**
 * Thrown by `create_structure_timer` when the timer is already on the board (409): `timer` is that timer,
 * or null when the pilot may not see it (a campaign-only pilot whose campaign doesn't hold it).
 */
export class TimerAlreadyReportedError extends Error {
    timer: StructureTimer | null
    /** Whether the pilot's intel task took the timer; null without a task. */
    task_linked: boolean | null

    constructor(timer:StructureTimer | null, task_linked:boolean | null = null) {
        super('Already reported')
        this.timer = timer
        this.task_linked = task_linked
    }
}

export async function create_structure_timer(access_token:string, timer:StructureTimerRequest) {
    const response = await api_response(`${API_ENDPOINT}timers`, {
        method: 'POST',
        token: access_token,
        body: timer,
        error: 'Error creating structure timer',
        allow: [409],
    })
    if (response.status === 409) {
        const reported = await read_json<StructureTimerAlreadyReported>(response)
        throw new TimerAlreadyReportedError(reported.timer, reported.task_linked ?? null)
    }
    return await read_json<CreatedStructureTimer>(response)
}

export async function verify_structure_timer(access_token:string, timer_id:number, request:VerifyStructureTimerRequest) {
    return await api_request<StructureTimer>(`${API_ENDPOINT}timers/${timer_id}/verify`, {
        method: 'POST',
        token: access_token,
        body: request,
        error: 'Error creating structure timer',
    })
}


// Corrections and the ping log answer 403 without the structures.timers.correct feature.
// `reason` goes to the audit log only. It is in the backend schema since the
// manage redesign; the generated StructureTimerPatch gains it at the next regen.
export type StructureTimerCorrection = StructureTimerPatch & { reason?: string | null }

export async function update_structure_timer(access_token:string, timer_id:number, changes:StructureTimerCorrection) {
    return await api_request<StructureTimer>(`${API_ENDPOINT}timers/${timer_id}`, {
        method: 'PATCH',
        token: access_token,
        body: changes,
    })
}

export async function delete_structure_timer(access_token:string, timer_id:number, reason:string = '') {
    const query = reason ? `?reason=${encodeURIComponent(reason)}` : ''
    return await api_status_is(`${API_ENDPOINT}timers/${timer_id}${query}`, {
        method: 'DELETE',
        token: access_token,
    }, 204)
}

export async function get_structure_pings(access_token:string, failed_only:boolean = false) {
    return await api_request<StructurePing[]>(`${API_ENDPOINT}pings?failed_only=${failed_only}`, {
        token: access_token,
        error: 'Error fetching structure pings',
    })
}
