import type { Tribe, TribeGroup } from '@dtypes/api.minmatar.org'
import type { TribeChiefOpenSeat, TribeChiefSeatAction, TribeChiefSeatCard } from '@dtypes/layout_components'

/** A group's empty timezone seats (US, EU, AU order). */
export function open_chief_seats(group: TribeGroup | null): TribeChiefOpenSeat[] {
    // Older backends send no seats: treat the group as one seat.
    return (group?.chiefs ?? [])
        .filter((seat) => seat.is_open)
        .map((seat) => ({ region: seat.region, label: seat.label }))
}

/** The group's seated chiefs with their timezone (hidden rosters send none). */
export function seated_chiefs(group: TribeGroup | null | undefined) {
    if (!group || group.chief_is_interim) return []
    return (group.chiefs ?? []).flatMap((seat) => seat.chief ? [{ chief: seat.chief, label: seat.label }] : [])
}

/** Help wanted shows for a seat with no chief, or a group with an open timezone seat. */
export function needs_chief(group: TribeGroup | null, tribe: Tribe | null = null): boolean {
    const seat = group ?? tribe
    if (!seat) return false
    if (seat.chief_is_interim) return true
    return group !== null && open_chief_seats(group).length > 0
}

/** Who stands in for an open seat, for TribeChiefHelpWanted (docs/tribes/interim-chiefs.md). */
export function help_wanted_props(tribe: Tribe, group: TribeGroup | null = null) {
    const seat = group ?? tribe
    return {
        tribe_id: tribe.id,
        group_id: group?.id ?? null,
        seat_name: seat.name,
        tribe_name: tribe.name,
        interim_name: seat.acting_chief?.character_name ?? null,
        // A group's stand-in is its tribe chief unless the tribe has none.
        interim_is_executor: !tribe.chief,
        has_volunteered: seat.has_volunteered,
        can_appoint: seat.can_appoint_chief,
        // The tribe seat sends no apply flag; the backend still checks it.
        can_volunteer: group ? group.can_apply === true : true,
        open_seats: open_chief_seats(group),
        partly_filled: group !== null && !group.chief_is_interim,
    }
}

/**
 * Open seats show to the group's members and to whoever seats chiefs (the
 * tribe chief, structure managers, the executor). Everyone else sees only
 * the chiefs.
 */
export function shows_open_chief_seats(group: TribeGroup): boolean {
    return Boolean(group.is_member || group.can_seat_chief || group.can_set_chief || group.can_appoint_chief)
}

/**
 * An open seat this viewer is shown. The Fleet Commanders Members tab (#3702)
 * leaves the seat cards off unless there is one: its chiefs show beside the title.
 */
export function has_visible_open_seat(group: TribeGroup | null): boolean {
    return Boolean(group && shows_open_chief_seats(group) && open_chief_seats(group).length > 0)
}

function open_seat_action(group: TribeGroup, has_volunteered: boolean): TribeChiefSeatAction {
    if (group.can_seat_chief || group.can_set_chief) return 'appoint'
    if (has_volunteered) return 'waiting'
    if (group.can_volunteer_chief) return 'volunteer'
    if (group.chief_volunteer_from) return 'locked'
    return 'none'
}

/** The Members tab's seat cards, US, EU, AU: chiefs, and open seats where shown. */
export function chief_seat_cards(group: TribeGroup): TribeChiefSeatCard[] {
    const show_open = shows_open_chief_seats(group)
    const can_change = Boolean(group.can_seat_chief || group.can_set_chief)
    return (group.chiefs ?? []).flatMap((seat): TribeChiefSeatCard[] => {
        if (seat.is_open && !show_open) return []
        // A hidden roster sends a filled seat without its chief.
        if (!seat.is_open && !seat.chief) return []
        return [{
            region: seat.region,
            label: seat.label,
            chief: seat.is_open ? null : seat.chief ?? null,
            action: seat.is_open
                ? open_seat_action(group, seat.has_volunteered)
                : can_change ? 'change' : 'none',
            offer_count: seat.is_open ? seat.offer_count ?? 0 : 0,
            volunteer_from: seat.is_open ? group.chief_volunteer_from ?? null : null,
        }]
    })
}

/** The members-only notice: the open seats' labels, or null when none show. */
export function chief_notice_labels(group: TribeGroup | null): string[] | null {
    if (!group?.is_member) return null
    // Seats the member already offered for are answered for them.
    const labels = (group.chiefs ?? []).filter((seat) => seat.is_open && !seat.has_volunteered).map((seat) => seat.label)
    return labels.length ? labels : null
}
