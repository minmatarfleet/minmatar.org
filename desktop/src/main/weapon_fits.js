// Which weapon fit the FC Weapon Timer shows, and the fits its picker offers.
//
// The fleet's own fits with a weapon (mainline first) come from GET /api/fleets/{id}/window/weapons, read
// once when the timer is turned on for a fleet the pilot FCs, and again only when the fleet's fits change
// (its `ships` keys, roles and `fit_rev`, which an edit to the fit changes) or after a failed read. The fleet window poll does not carry them, so the server only
// loads its static data for an FC who uses the timer. The fittings catalog adds every other fit: GET /api/fleets/window/weapon-fittings names them (read while the timer is
// up, at most every ten minutes, with an ETag), and GET /api/fleets/window/weapon-fittings/{id} gives one
// fit's weapon and ammo, read once when that fit is first shown. Older backends have neither: the picker
// then offers the fleet's fits only.
//
// The fit on show, in order:
//   1. the one the FC picked in the picker, until they choose "Follow fleet doctrine" again. The pick
//      lives in memory only: it is not saved, and signing out or quitting forgets it.
//   2. while the fleet has weapon fits, its doctrine: the mainline fit for the hull the FC is in (the
//      character whose client is in front) when it is one of the fleet's mainline hulls, else the fleet's
//      first weapon fit (the lead mainline). The FC usually flies links or support while calling ammo for
//      the mainline, so neither a support fit nor the catalog ever replaces the doctrine here.
//   3. only in a fleet with no weapon fit: the first catalog fitting for the FC's hull.
// Nothing here reads the game: the ship comes from the fleet the FC already shares through ESI.
const { EventEmitter } = require('events')
const { ApiError, is_unauthorized } = require('./api')

const CATALOG_MS = 10 * 60_000
const RETRY_MS = 60_000           // a fit's weapon the API could not give is asked again after this
const NOTICE_MS = 4000
const PICKER_SIZE = { width: 320, height: 360 }
const PICKER_GAP = 6

const usable = w => !!w && typeof w.key === 'string' && Array.isArray(w.charges) && w.charges.length > 0
const catalog_id = key => { const m = /^f:(\d+)$/.exec(String(key)); return m ? Number(m[1]) : null }

class WeaponFits extends EventEmitter {
    constructor({ api, now = Date.now, timers = { setTimeout, clearTimeout } }) {
        super()
        this.api = api
        this.now = now
        this.timers = timers
        this.reset()
    }

    // Signed out: forget everything about this pilot, the pick included.
    reset() {
        this.epoch = (this.epoch || 0) + 1   // a read still in flight for the last pilot changes nothing
        this.timers.clearTimeout(this.notice_timer)
        this.active = false           // the timer's window is open
        this.fleet = null             // the live fleet's view (fleet_window.js view_of) while the pilot is its FC
        this.hull = null              // the ship the FC was last seen in
        this.picked = null            // fit key the FC picked, or null to follow the fleet's doctrine
        this.catalog = null           // weapon-fittings rows; null until read
        this.catalog_at = -Infinity
        this.catalog_loading = false
        this.details = new Map()      // catalog fit key -> its weapon
        this.pending = new Set()
        this.failed = new Map()       // fit key -> when the read failed (a fit with no weapon: Infinity)
        this.notice = null
        this.published = null
        this.own = null               // the fleet's own weapons: { fleet_id, signature, weapons, loading, answered, failed_at }
    }

    // The FC moved the rack off EVE's high slots (main.js keeps that on the account, window.fc_weapon nudge):
    // the picker then offers to snap it back. Kept across sign-outs: it is the window's, not the pilot's.
    set_nudged(nudged) {
        this.nudged = !!nudged
        this.publish()
    }

    // ------------------------------------------------------------ inputs from main.js

    set_active(active) {
        this.active = !!active
        this.refresh()
    }

    // fleet: the live fleet's view when the pilot is its FC, else null.
    set_fleet(fleet) {
        this.fleet = fleet || null
        const you = this.fleet && this.fleet.you
        // Out of the member list for a moment is not a change of ship.
        if (you && you.ship_type_id) this.hull = you.ship_type_id
        this.refresh()
    }

    // The FC picked a fit in the picker (one of the fleet's or a catalog fitting), or null to follow again.
    pick(key) {
        if (key !== null && !this.offered(key)) return
        this.picked = key
        this.refresh()
    }

    // ------------------------------------------------------------ what is on show

    fleet_weapons() {
        const own = this.own_for_fleet()
        return own && Array.isArray(own.weapons) ? own.weapons.filter(usable) : []
    }

    // What the fleet's fits are: a new key, a dropped one or an edited fit reads the weapons again.
    // Older backends send no fit_rev.
    fleet_signature() {
        const ships = this.fleet && Array.isArray(this.fleet.ships) ? this.fleet.ships : []
        return ships.filter(s => s && s.key).map(s => `${s.key}/${s.role || ''}/${s.fit_rev || ''}`).sort().join(',')
    }

    fleet_id() {
        return this.fleet && this.fleet.fleet ? this.fleet.fleet.id : null
    }

    // The weapons read for the fleet on show, if they are for this fleet.
    own_for_fleet() {
        return this.own && this.own.fleet_id === this.fleet_id() ? this.own : null
    }

    // Read the fleet's weapons once while the timer is up for a fleet the pilot FCs; never otherwise.
    load_own() {
        const fleet_id = this.fleet_id()
        if (!this.active || fleet_id == null) return
        const signature = this.fleet_signature()
        const own = this.own_for_fleet()
        if (own && own.signature === signature && (own.loading || own.failed_at == null || this.now() - own.failed_at < RETRY_MS)) return
        // What is on show stays while this read runs: the old fits, and after a failed read whatever took
        // their place. Only a fleet's first read (`answered` false) shows as loading.
        const { weapons = [], answered = false, failed_at = null } = own || {}
        this.own = { fleet_id, signature, weapons, loading: true, answered, failed_at }
        const epoch = this.epoch
        const mine = this.own
        this.api.fleet_weapons(fleet_id).then(result => {
            if (epoch !== this.epoch || this.own !== mine) return
            const body = result && result.body
            this.own = { ...mine, weapons: body && Array.isArray(body.weapons) ? body.weapons : [], loading: false, answered: true, failed_at: null }
            this.refresh()
        }, err => {
            if (epoch !== this.epoch || this.own !== mine) return
            if (is_unauthorized(err)) return void this.emit('unauthorized')
            // 403/404: no longer this pilot's fleet to FC, or an older backend. Anything else may come back.
            const gone = err instanceof ApiError && (err.status === 403 || err.status === 404)
            this.own = { ...mine, loading: false, answered: true, failed_at: gone ? null : this.now() }
            this.refresh()
        })
    }

    // A key the picker is showing: clicks may only name these.
    offered(key) {
        return this.fleet_weapons().some(w => w.key === key) || (this.catalog || []).some(row => row.key === key)
    }

    // The weapon of a catalog fit, read on first use. null while it loads or when it has none.
    detail(key) {
        if (this.details.has(key)) return this.details.get(key)
        const id = catalog_id(key)
        const failed_at = this.failed.get(key)
        if (id == null || this.pending.has(key) || (failed_at != null && this.now() - failed_at < RETRY_MS)) return null
        this.pending.add(key)
        const epoch = this.epoch
        this.api.weapon_fitting(id).then(result => {
            if (epoch !== this.epoch) return
            this.pending.delete(key)
            if (usable(result.body)) this.details.set(key, result.body)
            else this.failed.set(key, Infinity)
            this.refresh()
        }, err => {
            if (epoch !== this.epoch) return
            this.pending.delete(key)
            if (is_unauthorized(err)) return void this.emit('unauthorized')
            // 404: the fitting is gone or has no weapon. Anything else may come back.
            const gone = err instanceof ApiError && err.status === 404
            this.failed.set(key, gone ? Infinity : this.now())
            if (this.picked === key) {
                this.picked = null
                this.flash(gone ? 'That fit has no weapon' : 'Could not load that fit')
            }
            this.refresh()
        })
        return null
    }

    // { weapon, source, loading }: source is 'pick', 'ship' or 'mainline'.
    shown() {
        const weapons = this.fleet_weapons()
        if (this.picked) {
            const own = weapons.find(w => w.key === this.picked)
            if (own) return { weapon: own, source: 'pick', loading: false }
            const weapon = this.detail(this.picked)
            if (weapon) return { weapon, source: 'pick', loading: false }
            if (this.pending.has(this.picked)) return { weapon: null, source: 'pick', loading: true }
            this.picked = null   // it left the fleet, or has no weapon to show: follow again
        }
        // Follow fleet doctrine: the FC calls ammo for the fleet's guns, whatever they fly themselves (often
        // a links or support hull, which may share a hull with some catalog fitting).
        if (weapons.length) {
            const aboard = this.hull ? weapons.find(w => w.role === 'primary' && w.ship_type_id === this.hull) : null
            if (aboard) return { weapon: aboard, source: 'ship', loading: false }
            return { weapon: weapons[0], source: 'mainline', loading: false }
        }
        // The fleet's fits are still on their way: show nothing yet rather than a catalog fit.
        const own = this.own_for_fleet()
        if (!own || !own.answered) return { weapon: null, source: null, loading: this.active }
        // A fleet with no weapon fit: the first catalog fitting for the FC's own hull.
        const row = this.hull ? (this.catalog || []).find(r => r.ship_type_id === this.hull) : null
        const weapon = row ? this.detail(row.key) : null
        if (weapon) return { weapon, source: 'ship', loading: false }
        return { weapon: null, source: null, loading: !!row && this.pending.has(row.key) }
    }

    // For the picker while it has no fleet fit to list: 'loading', 'failed' (asked again within a minute)
    // or 'ready' (the fleet has no weapon).
    fleet_state() {
        const own = this.own_for_fleet()
        if (own && own.failed_at != null) return 'failed'
        return own && own.answered ? 'ready' : 'loading'
    }

    view() {
        if (!this.fleet) return { active: false, weapon: null, selected: null, follow: !this.picked, source: null, loading: false, fleet_fits: [], fleet_state: 'ready', catalog: [], notice: null, nudged: !!this.nudged }
        const { weapon, source, loading } = this.shown()
        return {
            active: true,
            weapon,
            selected: weapon ? weapon.key : null,
            follow: !this.picked,
            source,
            loading,
            fleet_fits: this.fleet_weapons().map(w => ({ key: w.key, ship_name: w.ship_name, ship_type_id: w.ship_type_id, name: w.name })),
            fleet_state: this.fleet_state(),
            catalog: this.catalog || [],
            notice: this.notice,
            nudged: !!this.nudged,
        }
    }

    // ------------------------------------------------------------ the catalog

    // Read the catalog while the timer is up for a fleet the pilot FCs; never otherwise.
    load_catalog() {
        if (!this.active || !this.fleet || this.catalog_loading || this.now() - this.catalog_at < CATALOG_MS) return
        this.catalog_loading = true
        const epoch = this.epoch
        const done = rows => {
            if (epoch !== this.epoch) return
            this.catalog_loading = false
            this.catalog_at = this.now()
            if (rows) this.catalog = rows
            this.refresh()
        }
        this.api.weapon_fittings().then(result => {
            const rows = result.body && Array.isArray(result.body.fittings) ? result.body.fittings : []
            done(rows.filter(row => row && catalog_id(row.key) != null && Number.isInteger(row.ship_type_id)))
        }, err => {
            if (epoch !== this.epoch) return
            if (is_unauthorized(err)) return void this.emit('unauthorized')
            // An older backend has no catalog (404): the fleet's own fits still work. Ask again later.
            done(this.catalog || [])
        })
    }

    refresh() {
        this.load_own()
        this.load_catalog()
        this.publish()
    }

    // Emit only when something the windows draw changed.
    publish() {
        const view = this.view()
        const signature = JSON.stringify(view)
        if (signature === this.published) return
        this.published = signature
        this.emit('change', view)
    }

    flash(message) {
        this.notice = message
        this.timers.clearTimeout(this.notice_timer)
        this.notice_timer = this.timers.setTimeout(() => {
            this.notice = null
            this.publish()
        }, NOTICE_MS)
    }
}

// Where the picker opens: above the strip, lined up with its left edge; below it when there is no room
// above (the strip sits near the top of the screen); always inside the screen's work area.
// strip, area: { x, y, width, height } in DIPs.
function picker_bounds(strip, area, size = PICKER_SIZE) {
    const height = Math.min(size.height, area.height)
    const width = Math.min(size.width, area.width)
    const clamp = (value, low, high) => Math.max(low, Math.min(value, high))
    const above = strip.y - PICKER_GAP - height
    const y = above >= area.y ? above : strip.y + strip.height + PICKER_GAP
    return {
        x: Math.round(clamp(strip.x, area.x, area.x + area.width - width)),
        y: Math.round(clamp(y, area.y, area.y + area.height - height)),
        width, height,
    }
}

module.exports = { WeaponFits, picker_bounds, PICKER_SIZE, CATALOG_MS }
