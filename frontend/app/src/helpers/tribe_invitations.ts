import type { TribeInvitation, TribeInvitationCandidate } from '@dtypes/api.minmatar.org'
import { eve_day_short } from '@helpers/date'
import { get_corporation_logo, get_player_icon } from '@helpers/eve_image'
import { t_key, type TranslationKey } from '@helpers/i18n'

type Translate = (key: TranslationKey) => string

export const REINVITE_WAIT_DAYS = 30

const DAY_MS = 24 * 60 * 60 * 1000

/** What the partials tell the invite pop-up (ButtonInvitePilots) through `HX-Trigger`. */
export const INVITES_SENT = 'tribe-invites:sent'
export const INVITES_BLOCKED = 'tribe-invites:blocked'
export const INVITES_FAILED = 'tribe-invites:failed'
export const APPLICANT_APPROVED = 'tribe-invites:approved'

/** The DM never landed: no linked Discord, or the pilot's DMs are closed. */
export function invitation_dm_undelivered(invitation: TribeInvitation): boolean {
    return invitation.status === 'pending'
        && (invitation.dm_status === 'skipped' || invitation.dm_status === 'failed')
}

export function invitation_no_discord(invitation: TribeInvitation): boolean {
    return (invitation.dm_error ?? '').toLowerCase().includes('no discord')
}

/** What became of the DM: delivered, on its way, not delivered, or not sent because the pilot muted invites. */
export function invitation_dm_text(invitation: TribeInvitation, t: Translate): string {
    if (invitation_dm_undelivered(invitation)) return t('tribes.invite.dm.undelivered')
    if (invitation.dm_status === null) return t('tribes.invite.dm.muted')
    return t(invitation.dm_status === 'pending' ? 'tribes.invite.dm.pending' : 'tribes.invite.dm.delivered')
}

/** "13 days left"; the last day counts as one. */
export function invitation_days_left(invitation: TribeInvitation, t: Translate, now = new Date()): string {
    const days = Math.max(1, Math.ceil((new Date(invitation.expires_at).getTime() - now.getTime()) / DAY_MS))
    return days === 1 ? t('tribes.invite.day_left') : t('tribes.invite.days_left').replace('{count}', String(days))
}

/** "Declined Wed 23 Dec", for an invite that is no longer waiting. */
export function invitation_answer(invitation: TribeInvitation, t: Translate, lang: string): string {
    const day = invitation.status === 'expired' ? invitation.expires_at : invitation.responded_at ?? invitation.expires_at
    return (t(t_key('tribes.invite.answer.', invitation.status)) ?? '').replace('{date}', eve_day_short(lang, day))
}

/** The day a pilot who declined can be invited again, or null once they can. */
export function invitation_again_from(invitation: TribeInvitation, lang: string, now = new Date()): string | null {
    if (invitation.status !== 'declined' || !invitation.responded_at) return null
    const until = new Date(new Date(invitation.responded_at).getTime() + REINVITE_WAIT_DAYS * DAY_MS)
    return until > now ? eve_day_short(lang, until) : null
}

/** Waiting invites: undelivered first, then the one that expires soonest. */
export function waiting_invitations(invitations: TribeInvitation[]): TribeInvitation[] {
    return invitations
        .filter((invitation) => invitation.status === 'pending')
        .sort((a, b) => Number(invitation_dm_undelivered(b)) - Number(invitation_dm_undelivered(a))
            || a.expires_at.localeCompare(b.expires_at))
}

/** Declined, withdrawn and expired invites, the latest answer first. A pilot who joined is a member, not an invite. */
export function answered_invitations(invitations: TribeInvitation[]): TribeInvitation[] {
    const answered_at = (invitation: TribeInvitation) => invitation.responded_at ?? invitation.expires_at
    return invitations
        .filter((invitation) => invitation.status !== 'pending' && invitation.status !== 'accepted')
        .sort((a, b) => answered_at(b).localeCompare(answered_at(a)))
}

type Blocker = Pick<TribeInvitationCandidate, 'blocker' | 'blocker_date'>

/** Why a pilot can't be invited; "" when they can. */
export function candidate_reason(candidate: Blocker, group_name: string, t: Translate, lang: string): string {
    if (!candidate.blocker) return ''
    const date = candidate.blocker_date ? eve_day_short(lang, candidate.blocker_date) : ''
    return (t(t_key('tribes.invite.blocker.', candidate.blocker)) ?? '')
        .replace('{group}', () => group_name)
        .replace('{date}', date)
}

/** Pilots who can be invited, then who applied, then the rest, each in the search's order. */
export function sort_candidates(candidates: TribeInvitationCandidate[]): TribeInvitationCandidate[] {
    const rank = ({ blocker }: TribeInvitationCandidate) => !blocker ? 0 : blocker === 'applied' ? 1 : 2
    return [...candidates].sort((a, b) => rank(a) - rank(b))
}

/** A picked pilot, as the pop-up keeps it. */
export interface InvitePick {
    user_id:        number;
    name:           string;
    portrait:       string;
    logo:           string;
    corporation:    string;
}

export function candidate_pick(candidate: TribeInvitationCandidate): InvitePick {
    return {
        user_id: candidate.user_id,
        name: candidate.character_name,
        portrait: get_player_icon(candidate.character_id, 64),
        logo: candidate.corporation_id ? get_corporation_logo(candidate.corporation_id, 32) : '',
        corporation: candidate.corporation_name ?? '',
    }
}

/** The pilot's waiting invite to this group, if any. */
export function open_invitation_for_group(invitations: TribeInvitation[], group_id: number): TribeInvitation | null {
    return invitations.find((invitation) => invitation.tribe_group_id === group_id && invitation.status === 'pending') ?? null
}
