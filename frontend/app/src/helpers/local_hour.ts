/** The word for a viewer's local hour, for the tooltip on their local time. Index = the local hour (0–23). */
export type LocalHourWord = 'sleeptime' | 'daytime' | 'nighttime'

export const LOCAL_HOUR_WORDS:ReadonlyArray<LocalHourWord> = Array.from({ length: 24 }, (_, hour) =>
    hour < 8 || hour === 23 ? 'sleeptime' : hour < 19 ? 'daytime' : 'nighttime')

/** The words translated, for an Alpine `x-data` lookup by hour. */
export const local_hour_words = (t:(key:LocalHourWord) => string):string[] => LOCAL_HOUR_WORDS.map(t)
