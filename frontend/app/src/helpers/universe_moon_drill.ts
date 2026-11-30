/** Whether the reported drill still exists or a newer Metenox kill destroyed it. */
export type MoonDrillState = 'none' | 'current' | 'destroyed'

export function moon_drill_state(moon: {
    drill?: { reported_at?: string | null } | null
    metenox_kills?: { killed_at: string }[] | null
}): MoonDrillState {
    const drill = moon.drill
    if (!drill) return 'none'
    const reported_at_raw = drill.reported_at
    if (reported_at_raw == null) return 'current'
    const reported_at = new Date(reported_at_raw).getTime()
    for (const kill of moon.metenox_kills ?? []) {
        if (new Date(kill.killed_at).getTime() > reported_at) return 'destroyed'
    }
    return 'current'
}
