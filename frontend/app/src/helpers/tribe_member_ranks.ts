/**
 * The rank control on a tribe group's Members tab (#3317). Chiefs move
 * members between ranks without a Discord role; a rank with one grants site
 * permissions and a role, so giving it or taking it away is the People
 * Team's (`can_link_roles`), as on the Chiefs tab's Ranks section.
 */
import type { TribeGroupRankEdit } from '@dtypes/api.minmatar.org'

export interface MemberRankOption {
    /** The rank id, or '' for no rank. */
    value:    string
    label:    string
    selected: boolean
    disabled: boolean
}

export interface MemberRankControl {
    options: MemberRankOption[]
    /** The member holds a rank with a Discord role the viewer may not take away. */
    locked:  boolean
}

export function member_rank_control(
    ranks: Pick<TribeGroupRankEdit, 'id' | 'name' | 'discord_role'>[],
    current_rank_id: number | null,
    can_link_roles: boolean,
    no_rank_label: string,
): MemberRankControl {
    const current = ranks.find((rank) => rank.id === current_rank_id) ?? null
    const locked = !can_link_roles && current?.discord_role != null
    return {
        locked,
        options: [
            { value: '', label: no_rank_label, selected: current === null, disabled: false },
            ...ranks.map((rank) => ({
                value:    String(rank.id),
                label:    rank.discord_role ? `${rank.name} (${rank.discord_role})` : rank.name,
                selected: rank.id === current?.id,
                disabled: !can_link_roles && rank.discord_role != null && rank.id !== current?.id,
            })),
        ],
    }
}
