/**
 * An applicant's doctrine readiness for a corporation application (#3225):
 * per doctrine, how many of its ships they can bring at once (one per
 * account: the overview's `seats`), from the training overview (stored
 * skills, not what they type).
 */
import type { TrainingOverview } from '@dtypes/api.minmatar.org'

export interface DoctrineReadinessRow {
    name: string
    ready: number
}

/** Longest readiness line the application description carries. */
export const DOCTRINE_READINESS_MAX_LENGTH = 200

/** Said after the line when the overview counted only Academy fits: an
 * L3ARN main sees the Academy's doctrine fits, not the full list. */
export const ACADEMY_FITS_NOTE = ' (Academy fits)'

/** Whether the site has read any of the player's skills: a new account, or
 * characters without the skills scope, have 0 skill points everywhere, and
 * "none ready" would then be a guess. */
export function skills_read(overview: TrainingOverview | null | undefined): boolean {
    const characters = [
        ...(overview?.accounts ?? []).flatMap((account) => account.characters),
        ...(overview?.unplaced ?? []),
    ]
    return characters.some((character) => (character.skill_points ?? 0) > 0)
}

/** Doctrines with at least one ship the applicant can bring, most first. */
export function doctrine_readiness(overview: TrainingOverview | null | undefined): DoctrineReadinessRow[] {
    return (overview?.bring?.doctrines ?? [])
        .map((doctrine) => ({ name: doctrine.name, ready: doctrine.seats }))
        .filter((row) => row.ready > 0)
        .sort((a, b) => b.ready - a.ready || a.name.localeCompare(b.name))
}

/** "Hurricane (3), Ferox (1)", cut to DOCTRINE_READINESS_MAX_LENGTH; '' when nothing is ready. */
export function format_doctrine_readiness(rows: DoctrineReadinessRow[], max = DOCTRINE_READINESS_MAX_LENGTH): string {
    let line = ''
    for (const row of rows) {
        const part = `${row.name} (${row.ready})`
        const next = line ? `${line}, ${part}` : part
        if (next.length > max - 2) {
            return line ? `${line}, …` : `${part.slice(0, max - 1)}…`
        }
        line = next
    }
    return line
}

/** The value after "Doctrine ships ready: " in the application: the ready
 * ships, or "none yet" when the overview was read and nothing is ready,
 * with ACADEMY_FITS_NOTE when only Academy fits were counted. */
export function doctrine_readiness_line(overview: TrainingOverview | null | undefined): string {
    const academy = Boolean(overview?.bring?.academy)
    const note = academy ? ACADEMY_FITS_NOTE : ''
    const line = format_doctrine_readiness(doctrine_readiness(overview), DOCTRINE_READINESS_MAX_LENGTH - note.length)
    return `${line || 'none yet'}${note}`
}
