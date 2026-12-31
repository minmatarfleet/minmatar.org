import type {
    MembershipQueueRow,
    MembershipReview,
    TribeGroup,
    TribeInvitation,
} from '@dtypes/api.minmatar.org'
import {
    get_group_invitations,
    get_membership_queue,
    get_membership_review,
    get_tribe_group,
} from '@helpers/api.minmatar.org/tribes'
import {
    invite_rows,
    resolve_membership_view,
    type MembershipPageState,
    type MembershipPageView,
    type QueueRow,
} from '@helpers/membership_page'

/** Everything the chief's membership area renders (MembershipWorkspace). */
export interface MembershipWorkspaceData extends MembershipPageView {
    tribe_group:        TribeGroup;
    requests:           MembershipQueueRow[];
    /** Members, former members and invites (the Invited filter). */
    members:            QueueRow[];
    /** The open tab's pilot, rendered with the page; the other tab's loads in the background. */
    first_review:       MembershipReview | null;
    /** The open invite, when that is what the Members tab opens on. */
    first_invitation:   TribeInvitation | null;
}

/** The Requests queue, or Members followed by former members (the Inactive chip). */
export async function load_membership_queue(auth_token: string, tribe_id: number, group_id: number, view: 'requests' | 'members') {
    if (view === 'requests')
        return (await get_membership_queue(auth_token, tribe_id, group_id, 'requests'))?.rows ?? []
    const [current, former] = await Promise.all([
        get_membership_queue(auth_token, tribe_id, group_id, 'members'),
        get_membership_queue(auth_token, tribe_id, group_id, 'inactive'),
    ])
    return [...(current?.rows ?? []), ...(former?.rows ?? [])]
}

export async function load_membership_workspace(
    auth_token: string,
    tribe_id: number,
    group_id: number,
    state: MembershipPageState,
    tribe_group?: TribeGroup,
    /** Queues the caller already loaded, so they aren't fetched twice. */
    queues: Partial<Record<'requests' | 'members', MembershipQueueRow[]>> = {},
): Promise<MembershipWorkspaceData> {
    const [group, requests, memberships, invitations] = await Promise.all([
        tribe_group ?? get_tribe_group(tribe_id, group_id, auth_token),
        queues.requests ?? load_membership_queue(auth_token, tribe_id, group_id, 'requests'),
        queues.members ?? load_membership_queue(auth_token, tribe_id, group_id, 'members'),
        get_group_invitations(auth_token, tribe_id, group_id).catch(() => []),
    ])
    const members: QueueRow[] = [...memberships, ...invite_rows(invitations)]
    const view = resolve_membership_view(state, requests, members)
    const first_id = view.tab === 'requests' ? view.selected_request
        : view.tab === 'members' ? view.selected_member
        : null
    const first_invitation = members.find((row) => row.invitation && row.membership_id === first_id)?.invitation ?? null
    const first_review = first_id === null || first_invitation ? null
        : await get_membership_review(auth_token, tribe_id, group_id, first_id).catch(() => null)
    return {
        ...view,
        tribe_group: group,
        requests,
        members,
        first_review,
        first_invitation,
    }
}
