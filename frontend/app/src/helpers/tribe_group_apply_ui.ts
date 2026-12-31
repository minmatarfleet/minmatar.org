import type { TribeGroup, TribeMembership } from '@dtypes/api.minmatar.org'

export type TribeGroupApplyUiState = {
    membership: TribeMembership | null
    is_approved: boolean
    is_pending: boolean
    has_open_membership: boolean
    can_apply: boolean
    blocked_by_trial: boolean
    /** When a declined pilot may apply again; null when they may now. */
    reapply_after: string | null
    can_show_apply: boolean
    show_ineligible: boolean
    /** Nobody applies here; show why to pilots who aren't in the group. */
    show_invite_only: boolean
    affiliation_names: string
}

export function tribe_group_affiliation_names(group: TribeGroup): string {
    return (group.allowed_affiliations ?? []).map((affiliation) => affiliation.name).join(', ')
}

export function tribe_group_apply_ui_state(args: {
    group: TribeGroup
    membership: TribeMembership | null
    is_auth: boolean
    is_leader: boolean
    user_on_trial: boolean
}): TribeGroupApplyUiState {
    const { group, membership, is_auth, is_leader, user_on_trial } = args
    const is_approved = membership?.status === 'active'
    const is_pending = membership?.status === 'pending'
    const has_open_membership = is_pending || is_approved
    const invite_only = Boolean(group.invite_only)
    const can_apply = Boolean(group.can_apply)
    const blocked_by_trial = Boolean(group.require_off_trial) && user_on_trial
    const can_show_apply =
        !invite_only
        && (!is_auth || (can_apply && !blocked_by_trial))
        && !is_leader
        && !is_pending
        && !is_approved
    // A chief declined the last application and set a wait: Apply shows,
    // disabled, with the date (docs/tribes/membership-review.md).
    const reapply_after = membership?.status === 'inactive' && membership.reapply_after
        && new Date(membership.reapply_after).getTime() > Date.now()
        ? membership.reapply_after
        : null
    const show_ineligible =
        is_auth
        && !invite_only
        && !can_apply
        && !is_leader
        && !is_pending
        && !is_approved
    const show_invite_only =
        invite_only
        && !is_leader
        && !is_pending
        && !is_approved

    return {
        membership,
        is_approved,
        is_pending,
        has_open_membership,
        can_apply,
        blocked_by_trial,
        reapply_after,
        can_show_apply,
        show_ineligible,
        show_invite_only,
        affiliation_names: tribe_group_affiliation_names(group),
    }
}

/**
 * Whether the group page shows the pilot's membership action (log in, apply,
 * withdraw or membership) as its primary. Chiefs never apply to their own group,
 * and nobody applies to an invite-only one.
 */
export function tribe_group_shows_membership_action(args: {
    is_auth: boolean
    is_leader: boolean
    can_apply: boolean
    has_open_membership: boolean
    invite_only?: boolean
}): boolean {
    const { is_auth, is_leader, can_apply, has_open_membership, invite_only = false } = args
    return !is_leader && ((!is_auth && !invite_only) || can_apply || has_open_membership)
}

/**
 * Whether Invite members is at the top of the group page: for the group's
 * chiefs, and for others who manage it once they have nothing to apply for.
 * Someone who could still apply sees Submit application, and invites from
 * Manage membership.
 */
export function tribe_group_shows_invite(args: {
    is_active: boolean
    /** The API's flag: it refuses invitations from anyone else. */
    can_manage: boolean
    is_leader: boolean
    can_apply: boolean
}): boolean {
    const { is_active, can_manage, is_leader, can_apply } = args
    return is_active && can_manage && (is_leader || !can_apply)
}

export type TribeGroupChiefLink = 'manage_membership' | 'rename' | 'archive' | 'restore'

/**
 * The chief tools at the foot of a group page (#3619), in order. Managers see
 * Manage membership; structure managers rename, and archive an active group or
 * restore an archived one (only inside an active tribe: the API refuses otherwise).
 */
export function tribe_group_chief_links(args: {
    can_manage: boolean
    can_manage_structure: boolean
    group_active: boolean
    tribe_active: boolean
}): TribeGroupChiefLink[] {
    const { can_manage, can_manage_structure, group_active, tribe_active } = args
    const links: TribeGroupChiefLink[] = []
    if (can_manage) links.push('manage_membership')
    if (can_manage_structure) {
        links.push('rename')
        if (group_active) links.push('archive')
        else if (tribe_active) links.push('restore')
    }
    return links
}
