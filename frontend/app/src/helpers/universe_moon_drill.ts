import type { UniverseMoon } from '@dtypes/api.minmatar.org'

/** Whether the reported drill still exists or a newer Metenox kill destroyed it. */
export type MoonDrillState = 'none' | 'current' | 'destroyed'

export function moon_drill_state(
    moon: Pick<UniverseMoon, 'drill' | 'metenox_kills'>,
): MoonDrillState {
    const drill = moon.drill
    if (!drill) return 'none'
    const reported_at = new Date(drill.reported_at).getTime()
    for (const kill of moon.metenox_kills ?? []) {
        if (new Date(kill.killed_at).getTime() > reported_at) return 'destroyed'
    }
    return 'current'
}