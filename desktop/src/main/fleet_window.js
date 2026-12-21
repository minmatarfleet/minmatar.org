// The data behind the Fleets window's three tabs: Fleet (the fleet you are in, or the next one that
// matters to you), Upcoming (the schedule, and one fleet opened from it) and Recent (your last fleets and
// any SRP you still owe). The renderer owns which tab is showing; nothing here ever hides the fleet you
// are in, so there is no "dismissed" state to get stuck in.
//
// One call per poll for the fleet you are in: GET /api/fleets/window/current, already cut down for you
// (the roster and kill feed only for the FC). A fleet opened from the schedule, your live sign-up you
// haven't joined, or the fleet you FC next each add one /{id}/window call. All send ETags, so an
// unchanged fleet costs a 304 and no re-render. Recent and your sign-ups come from /window/mine every
// two minutes. Polling (poller.js) stops while the window is closed or EVE isn't running, and backs off
// when the API is down.
const { EventEmitter } = require('events')
const web_routes = require('./web_routes')
const { ApiError, is_unauthorized } = require('./api')
const { Poller, MAX_BACKOFF_MS } = require('./poller')
const { REMINDERS_KEY, read_reminders } = require('./settings_schema')

const POLL_MS = 30_000
const MINE_POLL_MS = 120_000
const COMPOSITION_TTL_MS = 5 * 60_000
const NOTICE_MS = 2500
// Your own fleet shows its pre-flight on the Fleet tab this long before its start time.
const PREP_WINDOW_MS = 3 * 3600_000
// "Remind me" fires this long before form-up, and not at all once the fleet is this far past its start.
const REMIND_BEFORE_MS = 15 * 60_000
const REMIND_LATE_MS = 10 * 60_000
const ROUTE_RETRY_MS = 60_000      // a jump count ESI could not give is asked again after this

class FleetWindow extends EventEmitter {
    constructor({
        api, routes, web_url, clipboard, open_external,
        notify = () => {}, store = null,
        poll_ms = POLL_MS, mine_poll_ms = MINE_POLL_MS, now = Date.now, timers = { setTimeout, clearTimeout },
    }) {
        super()
        this.api = api
        this.routes = routes
        this.web_url = web_url
        this.clipboard = clipboard
        this.open_external = open_external
        this.notify = notify
        this.store = store   // { get(key), set(key, value) }: the account's desktop settings (reminders)
        this.poll_ms = poll_ms
        this.mine_poll_ms = mine_poll_ms
        this.now = now
        this.timers = timers
        this.poller = new Poller({ interval_ms: poll_ms, run: () => this.fetch_all(), on_unauthorized: () => this.emit('unauthorized'), now, timers })
        this.reset()
    }

    // Signed out: forget everything about this pilot.
    reset() {
        this.poller.reset()
        this.epoch = (this.epoch || 0) + 1   // a fetch still in flight for the last pilot changes nothing
        this.timers.clearTimeout(this.notice_timer)
        this.current = null           // window payload for the fleet you are in (or just ran), or null
        this.windows = new Map()      // fleet id -> window payload for the other fleets on screen
        this.opened = null            // fleet id opened from the schedule
        this.list = []                // the schedule (api.js load_upcoming_fleets rows)
        this.user_id = null
        this.primary_character_id = null
        this.mine = null              // /window/mine: { fleets, srp_owed, signups }
        this.mine_at = -Infinity
        this.done_losses = new Set()  // loss cards closed (their SRP stays in Recent)
        this.done_after = new Set()   // wrap-ups marked done
        this.reminded = new Set()
        this.front = { name: null, system: null, id: null }
        this.routes_known = new Map() // "origin>destination" -> jumps
        this.routes_asked = new Set()
        this.notice = null
        this.busy = null
        this.error = null
        this.synced_at = null
        this.loaded = false
        this.compositions = new Map()
        this.published = null
    }

    // ------------------------------------------------------------ inputs from main.js

    set_user(user_id, primary_character_id) {
        this.user_id = user_id || null
        this.primary_character_id = primary_character_id || null
    }

    set_primary_character(character_id) {
        this.primary_character_id = character_id || null
    }

    // The schedule changed: the Fleet tab may now want another fleet (a sign-up went live, your own fleet
    // is close). Fetch it now rather than at the next poll.
    set_list(fleets) {
        this.list = Array.isArray(fleets) ? fleets : []
        const missing = this.watched().some(id => !this.windows.has(id))
        this.publish()
        if (missing && this.active && this.loaded) this.schedule(0)
    }

    set_front(front) {
        const next = { name: front.name || null, system: front.system || null, id: front.id || null }
        if (JSON.stringify(next) === JSON.stringify(this.front)) return
        this.front = next
        this.publish()
    }

    // ------------------------------------------------------------ polling (poller.js)

    // Poll only while the pilot can see the window. Coming back polls at once if the data is stale.
    get active() {
        return this.poller.active
    }

    set_active(active) {
        this.poller.set_active(active)
    }

    stop() {
        this.poller.cancel()
    }

    schedule(ms) {
        this.poller.schedule(ms)
    }

    poll() {
        return this.poller.poll()
    }

    // One poll. Resolves false when the API could not be reached (the poller backs off); a 401 throws.
    async fetch_all() {
        const epoch = this.epoch
        try {
            const current = await this.api.current_fleet_window()
            if (epoch !== this.epoch) return false
            this.current = current.body.window
            if (this.now() - this.mine_at >= this.mine_poll_ms) await this.fetch_mine()
            await this.fetch_watched()
            if (epoch !== this.epoch) return false
            this.error = null
            this.loaded = true
            this.synced_at = new Date(this.now()).toISOString()
        } catch (err) {
            if (epoch !== this.epoch) return false
            if (is_unauthorized(err)) throw err   // no publish: main signs out
            this.error = 'Could not reach Minmatar Fleet. Retrying…'
            this.publish()
            return false
        }
        this.publish()
        return true
    }

    // Recent and sign-ups are a nice-to-have on every tab: a failure here never fails the poll.
    // mine_at moves only on success, so a failed fetch is tried again on the next poll.
    async fetch_mine() {
        const epoch = this.epoch
        try {
            const mine = (await this.api.my_fleets()).body
            if (epoch !== this.epoch) return
            this.mine = mine
            this.mine_at = this.now()
        } catch (err) {
            if (is_unauthorized(err)) throw err
        }
    }

    async fetch_watched() {
        const ids = this.watched()
        for (const id of [...this.windows.keys()]) if (!ids.includes(id)) this.windows.delete(id)
        const epoch = this.epoch
        for (const id of ids) {
            try {
                const body = (await this.api.fleet_window(id)).body
                if (epoch !== this.epoch) return
                this.windows.set(id, body)
            } catch (err) {
                if (epoch !== this.epoch) return
                if (!(err instanceof ApiError) || ![403, 404].includes(err.status)) throw err
                this.windows.delete(id)   // fleet deleted, or not one the pilot may see
                if (this.opened === id) this.opened = null
            }
        }
    }

    // Fleets other than the one you are in that need their window fetched.
    watched() {
        const ids = []
        const focus = this.focus()
        if (['formup', 'prep'].includes(focus.kind)) ids.push(focus.id)
        const opened_is_current = this.current && this.current.fleet.id === this.opened
        if (this.opened && !opened_is_current && !ids.includes(this.opened)) ids.push(this.opened)
        return ids
    }

    // ------------------------------------------------------------ what the Fleet tab shows

    signups() {
        const by_fleet = {}
        for (const s of (this.mine && this.mine.signups) || []) if (!by_fleet[s.fleet_id]) by_fleet[s.fleet_id] = s
        return by_fleet
    }

    // The fleet you are in, or the FC's fleet that just ended until its wrap-up is done.
    current_shown() {
        const win = this.current
        if (!win) return null
        if (win.fleet.live) return win
        if (win.mode === 'fc' && win.after_action && !this.done_after.has(win.fleet.id)) return win
        return null
    }

    // In order: the fleet you are in; your sign-up that has formed without you; the fleet you FC next
    // (pre-flight, within 3 h); else just the next fleet (yours first).
    focus() {
        const current = this.current_shown()
        if (current) return { kind: current.fleet.live ? 'current' : 'wrapup', id: current.fleet.id }
        const signed = this.signups()
        const open = this.list.filter(f => f.status !== 'cancelled')
        const formed = open.find(f => f.live && signed[f.id])
        if (formed) return { kind: 'formup', id: formed.id }
        const now = this.now()
        const mine = open.find(f => !f.live && this.user_id && f.fc_user_id === this.user_id
            && new Date(f.start_time) - now <= PREP_WINDOW_MS)
        if (mine) return { kind: 'prep', id: mine.id }
        const next = this.next_fleet()
        return next ? { kind: 'next', id: next.id } : { kind: 'none', id: null }
    }

    next_fleet() {
        const signed = this.signups()
        const upcoming = this.list.filter(f => !f.live && f.status !== 'cancelled')
        return upcoming.find(f => signed[f.id]) || upcoming[0] || null
    }

    // The pilot's character in this fleet: the one whose client is in front, else the first.
    you(win) {
        const characters = (win && win.me.characters) || []
        return characters.find(c => c.character_name === this.front.name) || characters[0] || null
    }

    // The character a click acts as: yours in the fleet, else the client in front when it is one of
    // yours, else your main.
    acting_character(win) {
        const mine = new Set(win.me.character_ids || [])
        const you = this.you(win)
        if (you) return you.character_id
        if (this.front.id && mine.has(this.front.id)) return this.front.id
        if (this.primary_character_id && mine.has(this.primary_character_id)) return this.primary_character_id
        return (win.me.character_ids || [])[0] || null
    }

    // Jumps from you to the fleet (live) or its form-up. Your own client's Local log beats the backend's
    // 30 s old fleet poll when it is the same character. Looked up once per origin and destination.
    jumps(win) {
        const you = this.you(win)
        const destination = win.fleet.live ? win.fleet.fc_system_id : win.fleet.location_system_id
        let origin = this.front.system
        if (you && !(this.front.name === you.character_name && this.front.system)) origin = you.solar_system_id
        if (!origin || !destination) return null
        const key = `${origin}>${destination}`
        if (this.routes_known.has(key)) return this.routes_known.get(key)
        if (!this.routes_asked.has(key)) {
            this.routes_asked.add(key)
            const epoch = this.epoch
            this.routes.jumps(origin, destination).then(jumps => {
                if (epoch !== this.epoch) return
                // ESI blipped or didn't know a system: ask again in a minute rather than never.
                if (jumps == null) return void this.timers.setTimeout(() => this.routes_asked.delete(key), ROUTE_RETRY_MS)
                this.routes_known.set(key, jumps)
                this.publish()
            })
        }
        return null
    }

    reminders() {
        return read_reminders(this.store && this.store.get(REMINDERS_KEY))
    }

    view_of(win) {
        if (!win) return null
        const last = win.me.last_loss
        const signed_character = this.acting_character(win)
        return {
            mode: win.mode,
            fleet: win.fleet,
            counts: win.counts,
            ships: win.ships,
            roles: win.roles,
            needs: win.needs,
            pilots: win.pilots,
            attention: win.attention,
            after_action: win.after_action,
            feed: win.feed || [],
            fights: win.fights || null,
            loss: last && !this.done_losses.has(last.killmail_id) ? last : null,
            you: this.you(win),
            signed_up_key: signed_character ? (win.me.ship_volunteers[signed_character] || null) : null,
            jumps: win.mode === 'fc' ? null : this.jumps(win),
            reminder: this.reminders().some(r => r.id === win.fleet.id),
        }
    }

    snapshot() {
        const focus = this.focus()
        const current = this.current_shown()
        const live = current && current.fleet.live ? this.view_of(current) : null
        const focus_win = ['current', 'wrapup'].includes(focus.kind) ? current
            : ['formup', 'prep'].includes(focus.kind) ? this.windows.get(focus.id) : null
        const opened_is_current = !!(this.current && this.current.fleet.id === this.opened)
        return {
            loaded: this.loaded,
            error: this.error,
            notice: this.notice,
            busy: this.busy,
            synced_at: this.synced_at,
            focus: { kind: focus.kind, id: focus.id, fleet: this.view_of(focus_win) },
            next: this.next_fleet(),
            live: live && {
                id: live.fleet.id, title: live.fleet.title, started_at: live.fleet.started_at,
                mode: live.mode, you: live.you, jumps: live.jumps,
            },
            opened: this.opened ? {
                id: this.opened,
                is_current: opened_is_current && this.current.fleet.live,
                row: this.list.find(f => f.id === this.opened) || null,
                fleet: this.view_of(opened_is_current ? this.current : this.windows.get(this.opened)),
            } : null,
            recent: this.mine ? { fleets: this.mine.fleets, srp_owed: this.mine.srp_owed } : null,
            signups: this.signups(),
            reminders: this.reminders().map(r => r.id),
        }
    }

    // Emit only when something the window draws changed (focus changes that move nothing don't count).
    // The sync time is drawn, so a poll emits; the renderer only rewrites the parts whose HTML changed.
    publish() {
        const snapshot = this.snapshot()
        const signature = JSON.stringify(snapshot)
        if (signature === this.published) return
        this.published = signature
        this.emit('change', snapshot)
    }

    // ------------------------------------------------------------ lookups for clicks

    // Every fleet window this module holds, by id. Clicks may only name these.
    known_window(fleet_id) {
        if (this.current && this.current.fleet.id === fleet_id) return this.current
        return this.windows.get(fleet_id) || null
    }

    known_fleet_id(fleet_id) {
        return !!(this.known_window(fleet_id) || this.list.some(f => f.id === fleet_id)
            || ((this.mine && this.mine.fleets) || []).some(f => f.fleet_id === fleet_id))
    }

    known_loss(killmail_id) {
        const windows = [this.current, ...this.windows.values()].filter(Boolean)
        if (windows.some(w => w.me.last_loss && w.me.last_loss.killmail_id === killmail_id)) return true
        return ((this.mine && this.mine.fleets) || []).some(f => f.my_losses.some(l => l.killmail_id === killmail_id))
    }

    // ------------------------------------------------------------ actions (each one a pilot's click)

    open(fleet_id) {
        if (!Number.isInteger(fleet_id) || !this.list.some(f => f.id === fleet_id)) return
        this.opened = fleet_id
        this.publish()
        return this.poll()
    }

    close() {
        if (!this.opened) return
        this.opened = null
        this.publish()
    }

    dismiss_loss(killmail_id) {
        if (!Number.isInteger(killmail_id)) return
        this.done_losses.add(killmail_id)
        this.mine_at = -Infinity   // the loss now lives in Recent: make sure it's there
        this.publish()
        if (this.active) this.schedule(0)
    }

    done() {
        const win = this.current_shown()
        if (!win || win.fleet.live) return
        this.done_after.add(win.fleet.id)
        this.mine_at = -Infinity
        this.publish()
        if (this.active) this.schedule(0)
    }

    open_site(fleet_id) {
        if (!Number.isInteger(fleet_id) || !this.known_fleet_id(fleet_id)) return
        const ended = ((this.mine && this.mine.fleets) || []).find(f => f.fleet_id === fleet_id && !f.live)
        this.open_external(web_routes.fleet(this.web_url, fleet_id, { ended: !!ended }))
    }

    // The killmail link goes on the clipboard and the SRP page opens: paste it into the request.
    async file_srp(killmail_id) {
        if (!Number.isInteger(killmail_id) || !this.known_loss(killmail_id)) return
        const copied = this.copy_text(`https://zkillboard.com/kill/${killmail_id}/`)
        this.open_external(web_routes.srp_killmails(this.web_url))
        this.mine_at = -Infinity
        this.flash(await copied ? 'Killmail link copied' : 'Could not copy the killmail link')
    }

    // True once the text is on the clipboard, false when Windows refused it (another app holds it).
    async copy_text(text) {
        try {
            await this.clipboard.writeText(text)
            return true
        } catch {
            return false
        }
    }

    async copy_fit(fleet_id, key) {
        const win = this.known_window(fleet_id)
        if (!win || !win.ships.some(s => s.key === key)) return
        try {
            const entry = (await this.composition(fleet_id)).find(e => e.key === key)
            if (!entry || !entry.eft_format) return this.flash('Fit not found')
            this.flash(await this.copy_text(entry.eft_format) ? 'Fit copied' : 'Could not copy the fit')
        } catch (err) {
            this.flash('Could not load the fit')
        }
    }

    async composition(fleet_id) {
        const cached = this.compositions.get(fleet_id)
        if (cached && this.now() - cached.at < COMPOSITION_TTL_MS) return cached.entries
        const entries = await this.api.fleet_composition(fleet_id)
        this.compositions.set(fleet_id, { entries, at: this.now() })
        return entries
    }

    async sign_up(fleet_id, key) {
        const win = this.known_window(fleet_id)
        if (!win || this.busy || !win.ships.some(s => s.key === key)) return
        const character_id = this.acting_character(win)
        if (!character_id) return this.flash('No character to sign up')
        await this.run('sign-up', () => this.api.set_my_ship(fleet_id, character_id, key), {
            done: 'Signed up',
            failed: err => err.status === 400 ? 'That ship is not in this fleet any more' : 'Could not sign up. Try again.',
        })
        this.mine_at = -Infinity
        return this.poll()
    }

    async refresh_motd() {
        const win = this.current_shown()
        if (!win || win.mode !== 'fc' || !win.fleet.live) return
        await this.run('motd', () => this.api.refresh_motd(win.fleet.id), { done: 'MOTD refreshed', failed: () => 'Could not refresh the MOTD' })
    }

    // Set destination: only systems the window is showing (the fleet, its form-up), for one of your
    // characters, one ESI write per click.
    async set_destination(system_id) {
        if (!Number.isInteger(system_id)) return
        const windows = [this.current, ...this.windows.values()].filter(Boolean)
        const win = windows.find(w => [w.fleet.fc_system_id, w.fleet.location_system_id].includes(system_id))
        if (!win) return
        const character_id = this.acting_character(win)
        if (!character_id) return this.flash('No character to route')
        const name = win.fleet.fc_system_id === system_id ? win.fleet.fc_system_name : win.fleet.location_system_name
        await this.run('destination', () => this.api.set_waypoint(character_id, system_id), {
            done: `Destination set: ${name || 'the fleet'}`,
            failed: err => err.detail || 'EVE did not take the destination',
        })
    }

    // Start tracking with the client in front as the in-game FC; the API pings Discord.
    async start(fleet_id) {
        const win = this.known_window(fleet_id)
        if (!win || win.mode !== 'fc' || win.fleet.live) return
        const fc_character_id = this.front.id && (win.me.character_ids || []).includes(this.front.id) ? this.front.id : null
        const started = await this.run('start', () => this.api.start_fleet(fleet_id, fc_character_id), {
            done: 'Fleet started',
            failed: err => err.detail || 'Could not start the fleet',
        })
        if (started) return this.poll()
    }

    toggle_reminder(fleet_id) {
        if (!this.store) return
        // Reminders are one list on the account: written before the account's copy has loaded, it would
        // replace the reminders set on the pilot's other PCs.
        if (this.store.ready && !this.store.ready()) return this.flash('Settings are still loading. Try again in a moment')
        const row = this.list.find(f => f.id === fleet_id)
        if (!row) return
        const list = this.reminders()
        const on = list.some(r => r.id === fleet_id)
        const next = on ? list.filter(r => r.id !== fleet_id)
            : [...list, { id: fleet_id, at: row.start_time, title: row.doctrine || `${row.type_label} fleet`, where: row.location || '' }]
        this.store.set(REMINDERS_KEY, next.filter(r => new Date(r.at) - this.now() > -REMIND_LATE_MS))
        this.flash(on ? 'Reminder off' : 'Reminder set for 15 min before')
    }

    // Called by main.js once a minute, whether or not the window is up.
    // A fleet still on the schedule reminds at its current start time (the FC may have moved it), and a
    // cancelled one never reminds; one that has left the schedule keeps the time it was set with.
    check_reminders() {
        const now = this.now()
        const list = this.reminders()
        let changed = false
        const kept = []
        for (const r of list) {
            const row = this.list.find(f => f.id === r.id)
            if (row && row.status === 'cancelled') { changed = true; continue }
            const at = row && row.start_time ? row.start_time : r.at
            if (at !== r.at) changed = true
            const until = new Date(at) - now
            if (until <= -REMIND_LATE_MS) { changed = true; continue }
            kept.push(at === r.at ? r : { ...r, at })
            const key = `${r.id}@${at}`
            if (until <= REMIND_BEFORE_MS && !this.reminded.has(key)) {
                this.reminded.add(key)
                const minutes = Math.max(0, Math.round(until / 60_000))
                this.notify(`${r.title} ${minutes ? `forms in ${minutes} min` : 'is forming'}`, r.where ? `Form up: ${r.where}` : 'Open the Fleets window for details')
            }
        }
        if (changed && this.store) this.store.set(REMINDERS_KEY, kept)
    }

    // One busy action at a time; the result shows in the status bar. Resolves true on success.
    async run(kind, action, { done, failed }) {
        if (this.busy) return false
        this.busy = kind
        this.publish()
        try {
            await action()
            this.flash(done)
            return true
        } catch (err) {
            if (is_unauthorized(err)) this.emit('unauthorized')
            else this.flash(failed(err))
            return false
        } finally {
            this.busy = null
            this.publish()
        }
    }

    flash(message) {
        this.notice = message
        this.publish()
        this.timers.clearTimeout(this.notice_timer)
        this.notice_timer = this.timers.setTimeout(() => {
            this.notice = null
            this.publish()
        }, NOTICE_MS)
    }
}

module.exports = { FleetWindow, POLL_MS, MINE_POLL_MS, MAX_BACKOFF_MS, REMINDERS_KEY }
