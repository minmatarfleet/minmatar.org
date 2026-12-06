/**
 * A tribe group's Members tab with rank controls for chiefs and the People
 * Team (#3317), rendered by `tribe_group_members_component`:
 *   GET                          the gallery with rank controls
 *   POST ?membership=<id>        give that member the form's rank_id ('' for none)
 * The API refuses ranks the viewer may not give (one with a Discord role,
 * unless they're the People Team) and says why.
 */
import {
    get_group_ranks,
    get_tribe_group,
    get_tribe_group_roster,
    set_member_rank,
} from '@helpers/api.minmatar.org/tribes'
import type { TribeGroup, TribeGroupRanks, TribeGroupRosterEntry } from '@dtypes/api.minmatar.org'

export interface MembersSection {
    group:       TribeGroup | null
    roster:      TribeGroupRosterEntry[] | null
    ranks:       TribeGroupRanks | null
    status:      { kind: 'success' | 'error', message: string } | null
    error:       any
    /** A POST without a valid membership or rank: the partial returns 400. */
    bad_request: boolean
    /** The viewer may not change this group's ranks. */
    forbidden:   boolean
}

const EMPTY: MembersSection = {
    group: null, roster: null, ranks: null, status: null, error: null, bad_request: false, forbidden: false,
}

const positive_int = (value: string | null | undefined) => {
    const parsed = Number(value)
    return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

export async function members_section(
    auth_token: string,
    tribe_id: number,
    group_id: number,
    request: Request,
    params: URLSearchParams,
    t: (key: any) => string,
): Promise<MembersSection> {
    let status: MembersSection['status'] = null
    try {
        if (request.method === 'POST') {
            const membership_id = positive_int(params.get('membership'))
            if (membership_id === null) return { ...EMPTY, bad_request: true }
            const raw = String((await request.formData()).get('rank_id') ?? '')
            const rank_id = raw === '' ? null : positive_int(raw)
            if (raw !== '' && rank_id === null) return { ...EMPTY, bad_request: true }
            const result = await set_member_rank(auth_token, group_id, membership_id, rank_id)
            status = result.error
                ? { kind: 'error', message: result.error }
                : { kind: 'success', message: t('tribes.member_rank.saved') }
        }
        const [group, roster, ranks] = await Promise.all([
            get_tribe_group(tribe_id, group_id, auth_token),
            get_tribe_group_roster(auth_token, tribe_id, group_id),
            get_group_ranks(auth_token, group_id),
        ])
        if (!ranks) return { ...EMPTY, forbidden: true }
        return { ...EMPTY, group, roster, ranks, status }
    } catch (error) {
        return { ...EMPTY, status, error }
    }
}
