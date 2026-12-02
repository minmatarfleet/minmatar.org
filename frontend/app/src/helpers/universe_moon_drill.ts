/** Whether the reported drill still exists or a newer Metenox kill destroyed it. */
export type MoonDrillState = 'none' | 'current' | 'destroyed'

export function moon_drill_state(moon: {
    has_drill?: boolean
    has_current_drill?: boolean
    drill?: { reported_at?: string | null, last_confirmed_at?: string | null } | null
    metenox_kills?: { killed_at: string }[] | null
}): MoonDrillState {
    if (!moon.has_drill && !moon.drill) return 'none'
    if (moon.has_current_drill === true) return 'current'
    if (moon.has_current_drill === false) return 'destroyed'
    const drill = moon.drill
    if (!drill) return 'none'
    const anchor_raw = drill.last_confirmed_at ?? drill.reported_at
    if (anchor_raw == null) return 'current'
    const anchor = new Date(anchor_raw).getTime()
    for (const kill of moon.metenox_kills ?? []) {
        if (new Date(kill.killed_at).getTime() > anchor) return 'destroyed'
    }
    return 'current'
}


/** First dialog step when opening Report/Update drill from a moon row. */
export function moon_row_report_step(has_drill: boolean): 'match' | 'owner' {
    return has_drill ? 'match' : 'owner'
}

/** A locked moon with no drill skips "Is it one of these?" and starts on Owner. */
export function moon_row_skips_match(moon_locked: boolean, has_drill: boolean): boolean {
    return Boolean(moon_locked) && !has_drill
}


/** "Structure no longer present" is only for contents viewers. */
export function moon_row_can_clear_drill(has_drill: boolean, can_view_contents: boolean): boolean {
    return Boolean(has_drill) && Boolean(can_view_contents)
}
