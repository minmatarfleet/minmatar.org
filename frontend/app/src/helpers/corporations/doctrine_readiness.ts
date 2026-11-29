/**
 * An applicant's doctrine readiness for a corporation application (#3225):
 * per doctrine, how many of its ships their characters are ready to fly,
 * from the training overview (stored skills, not what they type).
 */
import type { TrainingOverview } from '@dtypes/api.minmatar.org'

export interface DoctrineReadinessRow {
    name: string
    ready: number
}

/** Longest readiness line the application description carries. */
export const DOCTRINE_READINESS_MAX_LENGTH = 200

/** Doctrines with at least one ready ship, most ready first. */
export function doctrine_readiness(overview: TrainingOverview | null | undefined): DoctrineReadinessRow[] {
    return (overview?.bring?.doctrines ?? [])
        .map((doctrine) => ({
            name: doctrine.name,
            ready: doctrine.cells.reduce((total, cell) => total + (cell.ready ?? 0), 0),
        }))
        .filter((row) => row.ready > 0)
        .sort((a, b) => b.ready - a.ready || a.name.localeCompare(b.name))
}

/** "Hurricane (3), Ferox (1)", cut to DOCTRINE_READINESS_MAX_LENGTH; '' when nothing is ready. */
export function format_doctrine_readiness(rows: DoctrineReadinessRow[]): string {
    let line = ''
    for (const row of rows) {
        const part = `${row.name} (${row.ready})`
        const next = line ? `${line}, ${part}` : part
        if (next.length > DOCTRINE_READINESS_MAX_LENGTH - 2) {
            return line ? `${line}, …` : `${part.slice(0, DOCTRINE_READINESS_MAX_LENGTH - 1)}…`
        }
        line = next
    }
    return line
}
