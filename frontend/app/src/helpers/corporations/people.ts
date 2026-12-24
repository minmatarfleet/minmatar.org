import type { CorporationLeadershipMember } from '@dtypes/api.minmatar.org'

export const LEADERSHIP_ROLES = ['ceo', 'director', 'recruiter', 'steward'] as const
export type LeadershipRole = typeof LEADERSHIP_ROLES[number]

/** The corporation's people by role. Each pilot shows once, under the first role they hold. */
export function people_by_role(leadership: CorporationLeadershipMember[]): Record<LeadershipRole, CorporationLeadershipMember[]> {
    const seen = new Set<number>()
    const people: Record<LeadershipRole, CorporationLeadershipMember[]> = { ceo: [], director: [], recruiter: [], steward: [] }
    for (const role of LEADERSHIP_ROLES) {
        for (const person of leadership) {
            if (person.role !== role || seen.has(person.character_id))
                continue
            seen.add(person.character_id)
            people[role].push(person)
        }
    }
    return people
}
