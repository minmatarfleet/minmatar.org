/**
 * The colour and word for a viewer's local hour: one readable red for
 * sleeptime (`.text-red`), then the security-status ramp, daytime yellows and
 * evening greens and blues. The ramp's darker reds and its purple are too faint
 * for text. Index = the local hour (0–23).
 */
export type LocalHourWord = 'sleeptime' | 'daytime' | 'nighttime'

export const LOCAL_HOUR_BANDS:ReadonlyArray<readonly [string, LocalHourWord]> = Array.from({ length: 24 }, (_, hour) => {
    if (hour < 8) return ['text-red', 'sleeptime'] as const
    if (hour < 9) return ['text-status-point-4', 'daytime'] as const
    if (hour < 19) return ['text-status-point-5', 'daytime'] as const
    if (hour < 20) return ['text-status-point-6', 'nighttime'] as const
    if (hour < 21) return ['text-status-point-7', 'nighttime'] as const
    if (hour < 22) return ['text-status-point-8', 'nighttime'] as const
    if (hour < 23) return ['text-status-point-9', 'nighttime'] as const
    return ['text-red', 'sleeptime'] as const
})

/** The bands with their words translated, for an Alpine `x-data` lookup by hour. */
export const local_hour_bands = (t:(key:LocalHourWord) => string):[string, string][] =>
    LOCAL_HOUR_BANDS.map(([css_class, word]) => [css_class, t(word)])
