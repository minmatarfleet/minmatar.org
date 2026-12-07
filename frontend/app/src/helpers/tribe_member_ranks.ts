/**
 * The rank control on a tribe group's Members tab (#3317). Chiefs give ranks
 * without a Discord role; a rank with one grants site permissions and a
 * role, so giving it is the People Team's (`can_link_roles`), as on the
 * Chiefs tab's Ranks section. Chiefs may take a member off it, to no rank or
 * a rank without a role (product decision on #3462).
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
    /** The member holds a rank with a Discord role the viewer could not give back. */
    holds_role_rank: boolean
}

export function member_rank_control(
    ranks: Pick<TribeGroupRankEdit, 'id' | 'name' | 'discord_role'>[],
    current_rank_id: number | null,
    can_link_roles: boolean,
    no_rank_label: string,
): MemberRankControl {
    const current = ranks.find((rank) => rank.id === current_rank_id) ?? null
    return {
        holds_role_rank: !can_link_roles && current?.discord_role != null,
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
