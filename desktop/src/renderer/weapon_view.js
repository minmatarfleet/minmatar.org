// The FC Weapon Timer window (weapon.html) and its fit picker (weapon_picker.html): the state behind the
// rack, and the HTML of both.
//
// For the FC of a live fleet: one fit's weapon as a row of gun slots over EVE's high slots (one per gun the
// fit has online), grouped as the FC likes as in EVE, each group with the ammo the FC called for it (range
// and damage types) and a cycle or reload countdown the FC starts by clicking. Which fit is on show, and the fits the picker
// offers, come from the main process (src/main/weapon_fits.js view()). Everything else here is the FC's
// own note. The app can't see or touch the guns: nothing here reads or acts in the game.
//
// Pure functions; weapon.js keeps the state and runs the countdown. No inline styles (the window's CSP is
// style-src 'self'). Shared by the window (global `weapon_view`) and the node tests (module.exports).
(function (root) {
    const node = typeof module !== 'undefined' && module.exports
    const { esc, type_icon } = node ? require('./ui_helpers') : root.ui_helpers

    // ------------------------------------------------------------ text

    // "Republic Fleet Phased Plasma L" -> "Phased Plasma": the readout is one short line, and the FC knows
    // the faction and size of the ammo the doctrine carries.
    const FACTIONS = [
        'Republic Fleet', 'Imperial Navy', 'Caldari Navy', 'Federation Navy', 'Arch Angel', 'Domination',
        'Shadow', 'True Sansha', 'Dark Blood', 'Dread Guristas',
    ]
    function short_charge(name) {
        const full = String(name == null ? '' : name).trim()
        const faction = FACTIONS.find(f => full.startsWith(`${f} `))
        const short = (faction ? full.slice(faction.length + 1) : full).replace(/ (?:S|M|L|XL)$/, '')
        return short || full
    }

    // "25 + 43.8 km": optimal plus falloff. A missile has no falloff, so just how far it flies.
    function reach(charge) {
        const optimal = Number(charge.optimal_km) || 0
        const falloff = Number(charge.falloff_km) || 0
        return falloff > 0 ? `${optimal} + ${falloff} km` : `${optimal} km`
    }

    // ["thermal", "kinetic"] -> "Therm/Kin": the backend sends the one or two the ammo does most of.
    const DAMAGE_LABELS = { em: 'EM', thermal: 'Therm', kinetic: 'Kin', explosive: 'Exp' }
    const damage_label = types => (Array.isArray(types) ? types : []).filter(t => DAMAGE_LABELS[t]).map(t => DAMAGE_LABELS[t]).join('/')

    // A cycle or reload the FC started: whole seconds left (rounded up, so it never reads 0 while running)
    // and how far in it is, for the sweep ring. done once the time is up, or when there was none.
    function timer(started_ms, until_ms, now_ms = Date.now()) {
        const total_ms = Math.max(0, Number(until_ms) - Number(started_ms)) || 0
        const left = Math.max(0, Number(until_ms) - now_ms) || 0
        const done = !total_ms || left <= 0
        return {
            done, total_ms,
            elapsed_ms: done ? total_ms : Math.max(0, total_ms - left),
            seconds: done ? 0 : Math.ceil(left / 1000),
            text: done ? '' : `${Math.ceil(left / 1000)}s`,
        }
    }

    // ------------------------------------------------------------ state

    // How many guns the rack shows: the fit's online count of its weapon (the backend's `count`), 1 to 8,
    // and 1 from an older backend that doesn't send it.
    const gun_count = w => Math.min(8, Math.max(1, Math.trunc(Number(w && w.count) || 1)))

    // What the FC has done with one fit, as EVE groups weapons: `groups` in High Slot order, each a stack of
    // `size` guns with the ammo the FC called for it and the countdown they started on it. Every gun is in
    // exactly one group. timer = null or { kind: 'cycle' | 'reload', started_ms, until_ms }.
    const fresh_fit = w => {
        const count = gun_count(w)
        return {
            weapon_type_id: w.type_id,
            count,
            groups: Array.from({ length: count }, () => ({ size: 1, loaded_charge_id: w.charges[0].type_id, timer: null })),
        }
    }
    const fit_holds = (fit, w) => !!fit && fit.weapon_type_id === w.type_id && fit.count === gun_count(w)
        && Array.isArray(fit.groups) && fit.groups.length >= 1
        && fit.groups.reduce((n, g) => n + (g && g.size), 0) === fit.count
        && fit.groups.every(g => Number.isInteger(g.size) && g.size >= 1 && w.charges.some(c => c.type_id === g.loaded_charge_id))

    // The state lives in the renderer (weapon.js) and nowhere else: { fits: { [fit key]: fit } }, one entry
    // per fit the FC has touched, so another fit or another client in front never loses a running
    // countdown. A fit starts over when its weapon, its gun count or a loaded ammo is gone (it was edited).
    const EMPTY = { fits: {} }
    const fit_of = (state, w) => {
        const fit = (state || EMPTY).fits[w.key]
        return fit_holds(fit, w) ? fit : fresh_fit(w)
    }
    const with_fit = (state, w, fit) => ({ fits: { ...(state || EMPTY).fits, [w.key]: fit } })
    const with_groups = (state, w, fit, groups) => with_fit(state, w, { ...fit, groups })
    const has_group = (fit, i) => Number.isInteger(i) && i >= 0 && i < fit.groups.length

    // A fresh countdown from now: starting one while another runs replaces it. No time (a laser's reload) is
    // no countdown.
    function ammo_timer(kind, secs, now) {
        const ms = Math.round((Number(secs) || 0) * 1000)
        return ms > 0 ? { kind, started_ms: now, until_ms: now + ms } : null
    }

    // (group, now) from the optional arguments: a third (or, for ammo_load, fourth) argument past the
    // eight high slots is a clock reading from a caller that names no group, which means the first.
    function group_and_now(group, now) {
        if (now !== undefined) return [group, now]
        if (typeof group === 'number' && group > 8) return [0, group]
        return [group === undefined ? 0 : group, Date.now()]
    }

    // The FC clicked a gun or group: one cycle counts down on that group. w: the weapon on show (null:
    // nothing changes).
    function ammo_cycle(state, w, group_index, now) {
        const [i, at] = group_and_now(group_index, now)
        if (!w) return state
        const fit = fit_of(state, w)
        if (!has_group(fit, i)) return state
        return with_groups(state, w, fit, fit.groups.map((g, n) => (n === i ? { ...g, timer: ammo_timer('cycle', w.cycle_s, at) } : g)))
    }

    // The FC clicked an ammo for a group (or 'all'): it is the one loaded there now, and the reload counts
    // down. Clicking the one already loaded reloads it.
    function ammo_load(state, w, charge_id, group_index, now) {
        const [i, at] = group_and_now(group_index, now)
        if (!w || !w.charges.some(c => c.type_id === charge_id)) return state
        const fit = fit_of(state, w)
        if (i !== 'all' && !has_group(fit, i)) return state
        const load = g => ({ ...g, loaded_charge_id: charge_id, timer: ammo_timer('reload', w.reload_s, at) })
        return with_groups(state, w, fit, fit.groups.map((g, n) => (i === 'all' || n === i ? load(g) : g)))
    }

    // The FC chose Reload for a group (or 'all'): each group reloads the ammo it has loaded, so groups on
    // different ammo keep their own, and the reload counts down. A weapon with no reload time (a laser) is
    // left as it is.
    function ammo_reload(state, w, group_index, now) {
        const [i, at] = group_and_now(group_index, now)
        if (!w || !(Number(w.reload_s) > 0)) return state
        const fit = fit_of(state, w)
        if (i !== 'all' && !has_group(fit, i)) return state
        const load = g => ({ ...g, timer: ammo_timer('reload', w.reload_s, at) })
        return with_groups(state, w, fit, fit.groups.map((g, n) => (i === 'all' || n === i ? load(g) : g)))
    }

    // Drag one gun or group onto another: they become one stack, which keeps the ammo and countdown of the
    // one it was dropped on.
    function group_merge(state, w, from_index, to_index) {
        if (!w) return state
        const fit = fit_of(state, w)
        if (from_index === to_index || !has_group(fit, from_index) || !has_group(fit, to_index)) return state
        const moved = fit.groups[from_index].size
        const groups = fit.groups.map((g, n) => (n === to_index ? { ...g, size: g.size + moved } : g)).filter((g, n) => n !== from_index)
        return with_groups(state, w, fit, groups)
    }

    // Ungroup one stack back into single guns where it stood, each with its ammo and countdown.
    function group_split(state, w, group_index) {
        if (!w) return state
        const fit = fit_of(state, w)
        if (!has_group(fit, group_index) || fit.groups[group_index].size <= 1) return state
        const g = fit.groups[group_index]
        const singles = Array.from({ length: g.size }, () => ({ size: 1, loaded_charge_id: g.loaded_charge_id, timer: g.timer ? { ...g.timer } : null }))
        return with_groups(state, w, fit, [...fit.groups.slice(0, group_index), ...singles, ...fit.groups.slice(group_index + 1)])
    }

    // EVE's Group All / Ungroup All button: every gun in one stack (with the first group's ammo and
    // countdown), or, when they already are, every gun on its own again.
    function group_all(state, w) {
        if (!w || gun_count(w) <= 1) return state
        const fit = fit_of(state, w)
        const first = fit.groups[0]
        if (fit.groups.length === 1) return group_split(state, w, 0)
        return with_groups(state, w, fit, [{ size: fit.count, loaded_charge_id: first.loaded_charge_id, timer: first.timer }])
    }

    // Countdowns that have run out are dropped, on every group of every fit.
    function ammo_settle(state, now = Date.now()) {
        if (!state) return state
        const over = g => g && g.timer && g.timer.until_ms <= now
        const keys = Object.keys(state.fits).filter(key => Array.isArray(state.fits[key].groups) && state.fits[key].groups.some(over))
        if (!keys.length) return state
        const fits = { ...state.fits }
        for (const key of keys) fits[key] = { ...fits[key], groups: fits[key].groups.map(g => (over(g) ? { ...g, timer: null } : g)) }
        return { fits }
    }

    // ------------------------------------------------------------ the rack

    const TIMER_LABELS = { cycle: 'Cycling', reload: 'Reloading' }
    const icon = (type_id, size, extra = '') => type_id
        ? `<img class="wp-icon" src="${type_icon(Number(type_id))}" alt="" width="${size}" height="${size}" decoding="async"${extra}>`
        : `<span class="wp-icon"${extra}></span>`

    // The weapon on show (view.weapon), as long as it has ammo to draw.
    const weapon_of = view => {
        const w = view && view.active ? view.weapon : null
        return w && typeof w.key === 'string' && Array.isArray(w.charges) && w.charges.length ? w : null
    }

    // What the rack draws: the weapon, what the FC did with it, and per group the ammo loaded and its
    // countdown.
    function shown(view, state, now) {
        const w = weapon_of(view)
        if (!w) return null
        const fit = fit_of(state, w)
        const groups = fit.groups.map(g => {
            const t = g.timer ? timer(g.timer.started_ms, g.timer.until_ms, now) : null
            return { ...g, charge: w.charges.find(c => c.type_id === g.loaded_charge_id), t, running: !!t && !t.done }
        })
        return { w, fit, groups }
    }

    const RING = '<svg class="wp-slot__ring" viewBox="0 0 40 40" aria-hidden="true"><circle class="wp-slot__track" cx="20" cy="20" r="18" pathLength="100"/><circle class="wp-slot__sweep" cx="20" cy="20" r="18" pathLength="100"/></svg>'

    // One gun or group, as a module slot in the game's HUD over High Slot i + 1: the weapon icon, EVE's
    // group count badge on a stack, the loaded ammo in the corner (a click there opens the ammo tray, as
    // does a right-click on the slot), a ring that sweeps round while a cycle or reload counts down, and the
    // seconds left. weapon.js runs the ring and the seconds from data-timer-started / data-timer-until.
    function slot(s, g, i) {
        const kind = g.running ? g.timer.kind : null
        const label = `${g.size > 1 ? `${g.size} grouped ` : ''}${s.w.name}, ${g.charge.name} loaded${kind ? `, ${TIMER_LABELS[kind].toLowerCase()}` : ''}. Start a cycle countdown`
        return `<button class="wp-slot${kind ? ` is-${kind}` : ''}" ${kind ? `data-timer data-timer-started="${Number(g.timer.started_ms)}" data-timer-until="${Number(g.timer.until_ms)}" ` : ''}data-interactive data-group="${i}" data-col="${i}" data-ammo-cycle data-tip-group="${i}" aria-label="${esc(label)}">
                ${icon(s.w.type_id, 32)}
                ${RING}
                ${g.size > 1 ? `<span class="wp-slot__count" aria-label="${g.size} grouped">${g.size}</span>` : ''}
                <span class="wp-slot__charge" data-ammo-open="${i}" title="Change ammo">${icon(g.charge.type_id, 14)}</span>
                <span class="wp-slot__time" data-timer-text role="timer">${kind ? g.t.text : ''}</span>
            </button>`
    }

    const EMPTY_SLOT = '<span class="wp-slot wp-slot--empty" data-col="0" aria-hidden="true"><svg class="wp-slot__ring" viewBox="0 0 40 40"><circle class="wp-slot__track" cx="20" cy="20" r="18" pathLength="100"/></svg></span>'

    // The hull badge: the ship whose weapon is on show (a plus while there is none). A click opens the fit
    // picker, and a second one closes it.
    function hull_badge(view, s) {
        const label = s ? `${s.w.ship_name}. Choose a weapon fit` : 'Choose a weapon fit'
        return `<button class="wp-hull${view.follow ? '' : ' is-picked'}" data-interactive data-weapon-picker data-tip="fit" aria-haspopup="true" aria-label="${esc(label)}">${s ? icon(s.w.ship_type_id, 22) : '<span class="wp-hull__plus" aria-hidden="true">+</span>'}<span class="wp-hull__next" aria-hidden="true">▸</span></button>`
    }

    // EVE's Group All Weapons button, left of High Slot 1: pressed while every gun is in one stack.
    function group_all_button(s) {
        if (!s || s.fit.count <= 1) return ''
        const all = s.fit.groups.length === 1
        const title = all ? 'Ungroup all weapons' : 'Group all weapons'
        return `<button class="wp-link" data-interactive data-group-all aria-pressed="${all}" title="${title}" aria-label="${title}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6.5 9.5l3-3M5 7.5L3.5 9a2.1 2.1 0 0 0 3 3L8 10.5M8 5.5L9.5 4a2.1 2.1 0 0 1 3 3L11 8.5"/></svg></button>`
    }

    // The rail left of High Slot 1 (the hull badge and Group All) and one slot per group over High Slots
    // 1-8. '' when the pilot is not the FC of a live fleet. The ammo tray is ammo_tray(), drawn apart so
    // opening it never redraws a running sweep.
    function strip(view, state, now = Date.now()) {
        if (!view || !view.active) return ''
        const s = shown(view, state, now)
        const slots = s ? s.groups.map((g, i) => slot(s, g, i)).join('') : EMPTY_SLOT
        return `<div class="wp-rail">${hull_badge(view, s)}${group_all_button(s)}</div><div class="wp-row" role="group" aria-label="Weapons: click to start a cycle, right-click for ammo, drag one onto another to group them">${slots}</div>`
    }

    // The ammo menu for one group, as EVE's right-click menu: a list growing up from its slot (down with the
    // HUD at the top). Reload first (the group's loaded ammo again; a laser swaps crystals at once and has
    // none), then one labelled row per ammo with its reach and damage, the group's loaded one pressed; at the
    // bottom, with more than one group, All groups (every group at once), and for a stack, Ungroup. '' when
    // no menu is open. options.all: All groups is on.
    function ammo_tray(view, state, open_group, { all = false } = {}) {
        if (!view || !view.active || open_group == null) return ''
        const s = shown(view, state, Date.now())
        if (!s || !Number.isInteger(open_group) || !s.groups[open_group]) return ''
        const g = s.groups[open_group]
        const reload_s = Number(s.w.reload_s)
        const reload = reload_s > 0
            ? `<button class="wp-menu__item wp-menu__item--reload" data-interactive data-ammo-reload="${open_group}" aria-label="${esc(`Reload ${g.charge.name}`)}"><span class="wp-menu__name">Reload</span><span class="wp-menu__aside">${esc(`${reload_s}s`)}</span></button>`
            : ''
        const rows = s.w.charges.map(c => {
            const loaded = c.type_id === g.charge.type_id
            const aside = [reach(c), damage_label(c.damage_types)].filter(Boolean).join(' · ')
            return `<button class="wp-menu__item" data-interactive data-ammo="${Number(c.type_id)}" data-ammo-group="${open_group}" data-tip-charge="${Number(c.type_id)}" aria-pressed="${loaded}" aria-label="${esc(`${loaded ? 'Reload' : 'Load'} ${c.name}`)}">${icon(c.type_id, 18)}<span class="wp-menu__name">${esc(short_charge(c.name))}</span><span class="wp-menu__aside">${esc(aside)}</span></button>`
        }).join('')
        const every = s.groups.length > 1
            ? `<button class="wp-menu__item wp-menu__item--action" data-interactive data-ammo-all aria-pressed="${!!all}" title="Apply to every weapon group"><span class="wp-menu__name">All groups</span><span class="wp-menu__aside">${all ? 'on' : ''}</span></button>`
            : ''
        const split = g.size > 1
            ? `<button class="wp-menu__item wp-menu__item--action" data-interactive data-group-split="${open_group}" title="Ungroup these ${g.size} weapons"><span class="wp-menu__name">Ungroup</span><span class="wp-menu__aside">×${g.size}</span></button>`
            : ''
        return `<div class="wp-tray" data-interactive data-pop-col="${open_group}" role="group" aria-label="${esc(`Ammo for ${g.size > 1 ? `${g.size} grouped weapons` : `High Slot ${open_group + 1}`}: reload, or click an ammo to load it, and start the reload countdown`)}">${reload}${rows}${every}${split}</div>`
    }

    // The floating line in the headroom (it never takes a click). Quiet while nothing is going on. With the
    // cursor (or focus) on the hull badge: the ship and its weapons. On an ammo tile: that ammo in full. On
    // a gun or group: its loaded ammo, the countdown's name if one runs, and the stack's size. Otherwise,
    // while the tray is open or a countdown runs: that group (the newest countdown). With no fit to show it
    // says how to get one, and a message from the main process (a fit that would not load) takes the line.
    // hover: 'fit', 'g<group>', 'c<ammo type id>' (or the bare type id), or null. open_group: the tray's.
    function readout(view, state, hover = null, now = Date.now(), open_group = null) {
        if (!view || !view.active) return ''
        const line = (text, tail = '') => `<span class="wp-readout__text">${esc(text)}</span><span class="wp-readout__state">${esc(tail)}</span>`
        if (view.notice) return line(view.notice)
        const s = shown(view, state, now)
        if (!s) return line(view.loading ? 'Loading the fit…' : 'Pick a weapon fit')
        const key = hover == null ? '' : String(hover)
        if (key === 'fit') return line(`${s.w.ship_name} · ${s.fit.count > 1 ? `${s.fit.count}× ` : ''}${s.w.name}`)
        const charge_id = /^c?(\d+)$/.exec(key)
        const hovered = charge_id ? s.w.charges.find(c => String(c.type_id) === charge_id[1]) : null
        if (hovered) return line([short_charge(hovered.name), reach(hovered), damage_label(hovered.damage_types)].filter(Boolean).join(' · '))
        const group_key = /^g(\d+)$/.exec(key)
        let i = group_key && s.groups[Number(group_key[1])] ? Number(group_key[1]) : null
        if (i == null && Number.isInteger(open_group) && s.groups[open_group]) i = open_group
        if (i == null) {
            const running = s.groups.map((g, n) => [g, n]).filter(([g]) => g.running).sort((a, b) => b[0].timer.started_ms - a[0].timer.started_ms)
            if (running.length) i = running[0][1]
        }
        if (i == null) return ''
        const g = s.groups[i]
        const counting = g.running
        const text = [short_charge(g.charge.name), reach(g.charge), counting ? '' : damage_label(g.charge.damage_types), g.size > 1 ? `×${g.size}` : '']
        return line(text.filter(Boolean).join(' · '), counting ? TIMER_LABELS[g.timer.kind] : '')
    }

    // ------------------------------------------------------------ the picker

    const OTHER = 'Other'
    const NO_FLEET_FITS = {
        loading: "Loading this fleet's fits…",
        failed: "Could not load this fleet's fits. Trying again soon.",
        ready: 'No fit in this fleet has a weapon.',
    }
    const pick_row = (key, type_id, title, aside, on) => `<button class="wp-pick" data-pick="${esc(key)}" aria-pressed="${on}">${icon(type_id, 24)}<span class="wp-pick__name">${esc(title)}</span><span class="wp-pick__aside">${esc(aside)}</span></button>`

    // The fit picker: "Follow fleet doctrine", the fleet's own fits, then every catalog fitting with a
    // weapon grouped by hull class. Each group folds open with a click (no keyboard needed); the group of the
    // fit on show starts open. Every row is one click.
    function picker(view) {
        if (!view || !view.active) return '<p class="wp-picker__empty">Only while you are the FC of a live fleet.</p>'
        // The FC dragged the rack off the high slots while it was unpinned: one click puts it back.
        const snap = view.nudged ? '<button class="wp-pick wp-pick--snap" data-weapon-snap><span class="wp-pick__name">Snap back to high slots</span></button>' : ''
        const on = key => !view.follow && view.selected === key
        const follow = `<button class="wp-pick wp-pick--follow" data-pick-follow aria-pressed="${!!view.follow}"><span class="wp-pick__name">Follow fleet doctrine</span><span class="wp-pick__aside">${view.follow ? 'on' : ''}</span></button>`
        const fleet = (view.fleet_fits || []).map(f => pick_row(f.key, f.ship_type_id, f.ship_name, f.name, on(f.key))).join('')
        const groups = new Map()
        for (const row of view.catalog || []) {
            const name = row.ship_group || OTHER
            if (!groups.has(name)) groups.set(name, [])
            groups.get(name).push(row)
        }
        const names = [...groups.keys()].sort((a, b) => (a === OTHER) - (b === OTHER) || a.localeCompare(b))
        const catalog = names.map(name => {
            const rows = groups.get(name)
            const open = names.length === 1 || rows.some(row => on(row.key))
            return `<details class="wp-group"${open ? ' open' : ''}><summary><span>${esc(name)}</span><span class="wp-pick__aside">${rows.length}</span></summary>${rows.map(row => pick_row(row.key, row.ship_type_id, row.name, row.weapon_name, on(row.key))).join('')}</details>`
        }).join('')
        return `${snap}${follow}
            <h2 class="wp-picker__heading">This fleet</h2>
            ${fleet || `<p class="wp-picker__empty">${esc(NO_FLEET_FITS[view.fleet_state] || NO_FLEET_FITS.ready)}</p>`}
            <h2 class="wp-picker__heading">All weapon fittings</h2>
            ${catalog || '<p class="wp-picker__empty">No fittings to show.</p>'}`
    }

    const api = {
        short_charge, reach, damage_label, timer, gun_count,
        ammo_cycle, ammo_load, ammo_reload, ammo_settle, group_merge, group_split, group_all,
        strip, ammo_tray, readout, picker,
    }
    if (node) module.exports = api
    else root.weapon_view = api
})(this)
