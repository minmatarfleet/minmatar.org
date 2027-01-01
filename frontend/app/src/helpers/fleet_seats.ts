/**
 * A fleet's seats: the ships it needs, who is invited to fill them and the
 * pilots picked for the next send (docs/fleets/private-fleets.md, "Seats").
 */
import type { FleetInvitePilot, ShipTargetLine, ShipTargetProgress } from '@helpers/api.minmatar.org/fleets'

export type InviteStatus = 'in' | 'out' | 'pending' | 'failed'

export const INVITE_STATUSES:InviteStatus[] = ['in', 'out', 'pending', 'failed']

export const invite_status = (invite:Pick<FleetInvitePilot, 'answer' | 'dm_delivered'>):InviteStatus =>
    invite.answer === 'in' ? 'in' :
    invite.answer === 'out' ? 'out' :
    invite.dm_delivered === false ? 'failed' : 'pending'

/** Pilots asked to bring a ship for this seat who haven't answered. */
export const waiting_for = (invites:FleetInvitePilot[], seat_id:number):number =>
    invites.filter(invite => invite.seat_id === seat_id && invite_status(invite) === 'pending').length

/** The seat the tab opens with: the one asked for, else the one that misses the most. */
export function first_seat(targets:ShipTargetProgress[], asked = 0):number {
    if (targets.some(target => target.id === asked))
        return asked
    return targets.reduce<ShipTargetProgress | null>((most, target) => most && most.short >= target.short ? most : target, null)?.id ?? 0
}

/** The hull whose art stands for a seat: its first ship, or the first ship of its first group. */
export function seat_hull(line:{ ship_type_ids:number[], group_ids?:number[] }, hull_groups:Map<number, number>):number | null {
    if (line.ship_type_ids.length > 0)
        return line.ship_type_ids[0]
    const group = line.group_ids?.[0]
    return [...hull_groups].find(([, group_id]) => group_id === group)?.[0] ?? null
}

/** How many pilots the list of a seat shows before "Show more". */
export const SEAT_ROWS = 20

/**
 * Alpine members of the Invites tab: the picks, over the rows the server
 * rendered. A row (`[data-seat-pilot]`) carries its pilot in data attributes;
 * `paint` shows, orders and ticks the rows of one seat.
 *
 * The scope needs `root` (its element), `words` ({ picked_for }), `seats` ({ id: { name, needed, have, target, hulls } }),
 * `invited` (pilots' ids), `open` (a
 * seat's id) and `store_key` (where the picks survive a reload of the tab).
 */
export const seat_picks_members = `
    picks: [],
    best: {},
    totals: {},
    quick: {},
    more: {},
    heads: {},
    expanded: {},
    q: '',
    formup_only: false,
    /* Saving the seats gives them new ids, so a kept pick finds the seat its ship is for. It goes when no seat wants the ship or the pilot was invited. */
    kept(picks) {
        return picks.filter((pick) => !this.invited.includes(pick.user)).flatMap((pick) => {
            const seat = Object.keys(this.seats).find((id) => this.seats[id].hulls.includes(pick.ship))
            return seat ? [{ ...pick, seat: Number(seat) }] : []
        })
    },
    load_picks() {
        try { this.picks = this.kept(JSON.parse(sessionStorage.getItem(this.store_key) || '[]')) } catch { this.picks = [] }
        this.$watch('picks', () => this.keep_picks())
    },
    keep_picks() {
        try { sessionStorage.setItem(this.store_key, JSON.stringify(this.picks)) } catch {}
    },
    picked_for(seat) { return this.picks.filter((pick) => pick.seat === seat) },
    picked_seats() { return Object.keys(this.seats).map(Number).filter((seat) => this.picks.some((pick) => pick.seat === seat)) },
    pick_of(row) {
        const { user, seat, ship, shipName, name, face, chance } = row.dataset
        return { user: Number(user), seat: Number(seat), ship: Number(ship), ship_name: shipName, name, face, chance: chance ? Number(chance) : null }
    },
    is_free(row) {
        return !('blocked' in row.dataset) && !this.picks.some((pick) => pick.user === Number(row.dataset.user) && pick.seat !== Number(row.dataset.seat))
    },
    rows(seat) {
        return Array.from(this.root.querySelectorAll('[data-seat-pilot][data-seat="' + seat + '"]')).sort((a, b) => a.dataset.order - b.dataset.order)
    },
    matching(seat) {
        const needle = this.q.trim().toLowerCase()
        return this.rows(seat).filter((row) => row.dataset.name.toLowerCase().includes(needle) && (!this.formup_only || 'formup' in row.dataset))
    },
    toggle(row) {
        if (!this.is_free(row)) return
        const pick = this.pick_of(row)
        this.best[pick.seat] = 0
        this.picks = this.picks.some(({ user }) => user === pick.user) ? this.picks.filter(({ user }) => user !== pick.user) : [...this.picks, pick]
    },
    set_picks(seat, rows) {
        this.picks = [...this.picks.filter((pick) => pick.seat !== seat), ...rows.map((row) => this.pick_of(row))]
    },
    pick_best(seat, count) {
        const again = this.best[seat] === count
        this.set_picks(seat, again ? [] : this.matching(seat).filter((row) => this.is_free(row)).slice(0, count))
        this.best[seat] = again ? 0 : count
    },
    shown_free(seat) { return this.rows(seat).filter((row) => !row.hidden && this.is_free(row)) },
    all_picked(seat) {
        const rows = this.shown_free(seat)
        return rows.length > 0 && rows.every((row) => this.picks.some((pick) => pick.user === Number(row.dataset.user)))
    },
    pick_shown(seat) {
        const shown = this.shown_free(seat)
        const users = shown.map((row) => Number(row.dataset.user))
        const others = this.picks.filter((pick) => !users.includes(pick.user))
        this.best[seat] = 0
        this.picks = this.all_picked(seat) ? others : [...others, ...shown.map((row) => this.pick_of(row))]
    },
    clear_picks() { this.picks = []; this.best = {} },
    /* How many of the best pilots it takes until their chances add up to the open seats. */
    fill_count(chances, needed) {
        let sum = 0
        const index = needed > 0 ? chances.findIndex((chance) => (sum += chance ?? 0) >= needed - 0.0001) : -1
        return index + 1
    },
    quick_picks(chances, needed) {
        const fills = this.fill_count(chances, needed)
        if (fills > 0 && fills <= 10) return [{ count: fills, fills: true }]
        return [
            ...[10, 20].filter((count) => count < chances.length && count !== fills).map((count) => ({ count, fills: false })),
            ...(fills > 0 ? [{ count: fills, fills: true }] : []),
        ]
    },
    /* Pilots expected to come from these picks, or null when past invites don't tell yet. */
    coming(seat) {
        const picks = this.picked_for(seat)
        return picks.some(({ chance }) => chance === null) ? null : Math.round(picks.reduce((sum, { chance }) => sum + chance, 0))
    },
    paint(seat) {
        const matching = this.matching(seat)
        const free = matching.filter((row) => this.is_free(row))
        const ordered = [...free, ...matching.filter((row) => !free.includes(row))]
        const shown = this.expanded[seat] ? ordered : ordered.slice(0, ${SEAT_ROWS})
        this.rows(seat).forEach((row) => row.hidden = !shown.includes(row))
        ordered.forEach((row, index) => {
            if (row.parentNode.children[index] !== row) row.parentNode.insertBefore(row, row.parentNode.children[index])
        })
        matching.forEach((row) => {
            const picked = this.picks.find((pick) => pick.user === Number(row.dataset.user))
            const elsewhere = picked && picked.seat !== seat
            row.classList.toggle('is-picked', Boolean(picked) && !elsewhere)
            row.classList.toggle('is-off', !free.includes(row))
            row.querySelector('input').checked = Boolean(picked) && !elsewhere
            row.querySelectorAll('[data-reason]').forEach((reason) => {
                reason.textContent = elsewhere ? this.words.picked_for.replace('{name}', this.seats[picked.seat].name) : row.dataset.blocked ?? ''
            })
        })
        this.totals[seat] = this.rows(seat).filter((row) => !('blocked' in row.dataset)).length
        this.heads[seat] = this.all_picked(seat)
        this.more[seat] = ordered.length - shown.length
        this.quick[seat] = this.quick_picks(free.map((row) => row.dataset.chance ? Number(row.dataset.chance) : null), this.seats[seat].needed)
    },
`

/** Alpine text inside a loop over `seat`: how many of its picks will probably come, and how many it needs. */
export const seat_coming_text = (t:(key:'fleets.seats.needed' | 'fleets.seats.coming') => string):string =>
    `(coming(seat) === null ? ${JSON.stringify(t('fleets.seats.needed'))} : ${JSON.stringify(t('fleets.seats.coming'))}).replace('{count}', coming(seat)).replace('{needed}', seats[seat].needed)`

/** "12:11987", a pilot and the ship they were picked for, as a send takes it. */
export function parse_seat_pick(value:string):{ user_id:number, ship_type_id:number } | null {
    const [user_id, ship_type_id] = value.split(':').map(Number)
    return user_id > 0 && ship_type_id > 0 ? { user_id, ship_type_id } : null
}

/** The doctrine's cards with a count set, from the form a fleet without seats starts with. */
export function start_lines(form:FormData):ShipTargetLine[] {
    const text = (name:string) => ((form.get(name) as string) ?? '').trim()
    return Array.from({ length: parseInt(text('rows')) || 0 }, (_, index) => ({
        name: text(`name_${index}`),
        target: parseInt(text(`target_${index}`)) || 0,
        ship_type_ids: text(`ships_${index}`).split(',').map(Number).filter(Boolean),
        group_ids: [],
    })).filter(({ name, target }) => name && target > 0)
}

/**
 * The fleet's seats with `line` in place of seat `id`, added when no seat has
 * that id, or without the seat when `line` is null. A ship or group picked
 * for one seat leaves the others; a seat left with nothing to count goes.
 */
export function with_seat(seats:(ShipTargetLine & { id?:number })[], id:number, line:ShipTargetLine | null):ShipTargetLine[] {
    const replaces = seats.some(seat => seat.id === id)
    const lines = seats.flatMap((seat):ShipTargetLine[] => {
        if (seat.id === id) return line ? [line] : []
        const other = {
            name: seat.name,
            target: seat.target,
            ship_type_ids: (seat.ship_type_ids ?? []).filter(type_id => !line?.ship_type_ids?.includes(type_id)),
            group_ids: (seat.group_ids ?? []).filter(group_id => !line?.group_ids?.includes(group_id)),
        }
        return other.ship_type_ids.length + other.group_ids.length > 0 ? [other] : []
    })
    return line && !replaces ? [...lines, line] : lines
}
