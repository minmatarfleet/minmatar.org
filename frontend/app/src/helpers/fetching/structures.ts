import type { StructureTimerUI } from '@dtypes/layout_components'
import type { StructureTimer } from '@dtypes/api.minmatar.org'
import { get_structure_timers } from '@helpers/api.minmatar.org/structures'
import { get_unique_by_key } from '@helpers/array'
import { get_structure_id } from '@helpers/eve'

/** The UI shape of one timer from the API. Both fetchers use it, so the board and a swapped-in card agree. */
export function to_structure_timer_ui(api_structure_timer:StructureTimer):StructureTimerUI {
    return {
        id: api_structure_timer.id,
        name: api_structure_timer.name,
        state: api_structure_timer.state,
        timer: api_structure_timer.timer,
        system_name: api_structure_timer.system_name,
        alliance_id: 1,
        alliance_name: api_structure_timer.alliance_name,
        corporation_name: api_structure_timer.corporation_name,
        structure_id: api_structure_timer.structure_id,
        structure_type: api_structure_timer.type,
        structure_type_id: get_structure_id(api_structure_timer.type),
        verified: api_structure_timer.updated_at !== null,
        // Absent from a backend older than the repair window.
        repair_ends: api_structure_timer.repair_ends ?? null,
    }
}

export async function fetch_structure_timers(access_token:string, active:boolean = true) {
    const api_structure_timers = await get_structure_timers(access_token, active)

    return api_structure_timers.map(to_structure_timer_ui)
}

const PAST_TIMERS_COUNT = 50

/** The latest timers whose structure has repaired, newest first; one reported twice is there once. */
export async function fetch_past_structure_timers(access_token:string) {
    const timers = (await fetch_structure_timers(access_token, false))
        .filter((timer) => new Date(timer.repair_ends ?? timer.timer) < new Date())
        .sort((a, b) => new Date(b.timer).getTime() - new Date(a.timer).getTime())

    return get_unique_by_key(timers, 'timer').slice(0, PAST_TIMERS_COUNT)
}