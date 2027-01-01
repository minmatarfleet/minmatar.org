/**
 * A tribe group's Members tab with rank controls for chiefs and the People
 * Team (#3317), rendered by `tribe_group_members_component`:
 *   GET                          the gallery with rank controls
 *   POST ?membership=<id>        give that member the form's rank_id ('' for none)
 * The API refuses ranks the viewer may not give (one with a Discord role,
 * unless they're the People Team) and says why.
 */
import { failed_toast, type ToastMessage } from '@helpers/toast'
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
    /** What a rank change says. */
    toast:       ToastMessage | null
    error:       any
    /** A POST without a valid membership or rank: the partial returns 400. */
    bad_request: boolean
    /** The viewer may not change this group's ranks. */
    forbidden:   boolean
}

const EMPTY: MembersSection = {
    group: null, roster: null, ranks: null, toast: null, error: null, bad_request: false, forbidden: false,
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
    let changed: { membership_id: number, rank: string | null } | null = null
    let toast: MembersSection['toast'] = null
    try {
        if (request.method === 'POST') {
            const membership_id = positive_int(params.get('membership'))
            if (membership_id === null) return { ...EMPTY, bad_request: true }
            const raw = String((await request.formData()).get('rank_id') ?? '')
            const rank_id = raw === '' ? null : positive_int(raw)
            if (raw !== '' && rank_id === null) return { ...EMPTY, bad_request: true }
            const result = await set_member_rank(auth_token, group_id, membership_id, rank_id)
            if (result.error) toast = failed_toast(t, t('tribes.toast.rank_failed'), new Error(result.error, { cause: 400 }))
            else changed = { membership_id, rank: result.data?.rank_name ?? null }
        }
        const [group, roster, ranks] = await Promise.all([
            get_tribe_group(tribe_id, group_id, auth_token),
            get_tribe_group_roster(auth_token, tribe_id, group_id),
            get_group_ranks(auth_token, group_id),
        ])
        if (!ranks) return { ...EMPTY, forbidden: true }
        if (changed) {
            const name = roster.find((entry) => entry.membership_id === changed!.membership_id)?.primary_character_name
            toast = { text: (!name ? t('tribes.toast.rank') : t(changed.rank ? 'tribes.toast.ranked' : 'tribes.toast.unranked'))
                .replace('{name}', () => name ?? '').replace('{rank}', () => changed!.rank ?? '') }
        }
        return { ...EMPTY, group, roster, ranks, toast }
    } catch (error) {
        return { ...EMPTY, toast, error }
    }
}
