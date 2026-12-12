import type { IntelTask, IntelTaskAction, IntelTaskActivity, IntelTaskCreate, IntelTaskCreated, IntelTaskList } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/intel/tasks`

// Writes carry no error label: the board shows the API's own message ("Someone already took this.").

export async function get_intel_tasks(access_token:string) {
    return await api_request<IntelTaskList>(API_ENDPOINT, {
        token: access_token,
        error: 'Error fetching intel tasks',
    })
}

// Null for pilots who may not see it: only Strategic FCs and the Intel chief.
export async function get_intel_task_activity(access_token:string) {
    return await api_request<IntelTaskActivity | null>(`${API_ENDPOINT}/activity`, {
        token: access_token,
        error: 'Error fetching scout activity',
        allow: [403],
    })
}

export async function create_intel_tasks(access_token:string, task:IntelTaskCreate) {
    return await api_request<IntelTaskCreated>(API_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: task,
    })
}

export async function act_on_intel_task(access_token:string, task_id:number, action:IntelTaskAction) {
    return await api_request<IntelTask>(`${API_ENDPOINT}/${task_id}/actions/${action}`, {
        method: 'POST',
        token: access_token,
    })
}

export async function add_intel_task_note(access_token:string, task_id:number, note:string) {
    return await api_request<IntelTask>(`${API_ENDPOINT}/${task_id}/notes`, {
        method: 'POST',
        token: access_token,
        body: { note },
    })
}
