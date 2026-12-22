// The FC Weapon Timer: weapon_view.js (state and HTML), weapon.js (the rack's script) and weapon_picker.js.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('fs')
const path = require('path')
const {
    short_charge, reach, damage_label, timer, gun_count,
    ammo_cycle, ammo_load, ammo_reload, ammo_settle, group_merge, group_split, group_all,
    strip, ammo_tray, readout, picker,
} = require('../src/renderer/weapon_view')

const RENDERER = path.join(__dirname, '..', 'src', 'renderer')
const TFI = {
    key: 'f:1', ship_name: 'Tempest Fleet Issue', ship_type_id: 17732, role: 'primary',
    type_id: 2961, name: '1400mm Howitzer Artillery II', cycle_s: 18.07, reload_s: 10,
    charges: [
        { type_id: 21918, name: 'Republic Fleet Phased Plasma L', optimal_km: 30, falloff_km: 43.8, damage_types: ['thermal', 'kinetic'] },
        { type_id: 12765, name: 'Tremor L', optimal_km: 108, falloff_km: 43.8, damage_types: ['explosive', 'kinetic'] },
    ],
}
// For the escaping tests only: no real ammo has markup in its name.
const ESCAPING = { ...TFI, charges: [TFI.charges[0], { ...TFI.charges[1], name: 'Tremor <L>' }] }
const SLEIPNIR = {
    key: 'f:2', ship_name: 'Sleipnir', ship_type_id: 22444, role: 'support',
    type_id: 2913, name: '425mm AutoCannon II', cycle_s: 3.93, reload_s: 10,
    charges: [{ type_id: 12777, name: 'Hail M', optimal_km: 1.5, falloff_km: 15.2, damage_types: ['explosive', 'kinetic'] }],
}
const CATALOG = [
    { key: 'f:30', fitting_id: 30, name: '[FL33T] Maelstrom', ship_type_id: 24694, ship_name: 'Maelstrom', ship_group: 'Battleship', weapon_type_id: 2961, weapon_name: '1400mm Howitzer Artillery II' },
    { key: 'f:1', fitting_id: 1, name: '[FL33T] Tempest <Fleet> Issue', ship_type_id: 17732, ship_name: 'Tempest Fleet Issue', ship_group: 'Battleship', weapon_type_id: 2961, weapon_name: '1400mm Howitzer Artillery II' },
    // No hull class sent: it folds under Other.
    { key: 'f:40', fitting_id: 40, name: '[FL33T] Caracal', ship_type_id: 621, ship_name: 'Caracal', ship_group: '', weapon_type_id: 1877, weapon_name: 'Rapid Light Missile Launcher II' },
    { key: 'f:2', fitting_id: 2, name: '[FL33T] Sleipnir', ship_type_id: 22444, ship_name: 'Sleipnir', ship_group: 'Command Ship', weapon_type_id: 2913, weapon_name: '425mm AutoCannon II' },
]
const brief = w => ({ key: w.key, ship_name: w.ship_name, ship_type_id: w.ship_type_id, name: w.name })
const T0 = 1_000_000
// The main process's weapon view (weapon_fits.js view()).
const view_of = ({ weapon = TFI, follow = true, fleet = [TFI, SLEIPNIR], catalog = CATALOG, ...rest } = {}) => ({
    active: true, weapon, selected: weapon ? weapon.key : null, follow, source: weapon ? 'mainline' : null, loading: false,
    fleet_fits: fleet.map(brief), catalog, notice: null, nudged: false, ...rest,
})
const OFF = { active: false, weapon: null, selected: null, follow: true, source: null, loading: false, fleet_fits: [], fleet_state: 'ready', catalog: [], notice: null, nudged: false }

// ---- text

test('the readout names ammo without its faction or size', () => {
    assert.equal(short_charge('Republic Fleet Phased Plasma L'), 'Phased Plasma')
    assert.equal(short_charge('Imperial Navy Multifrequency XL'), 'Multifrequency')
    assert.equal(short_charge('Caldari Navy Antimatter Charge M'), 'Antimatter Charge')
    assert.equal(short_charge('Federation Navy Antimatter Charge S'), 'Antimatter Charge')
    for (const faction of ['Arch Angel', 'Domination', 'Shadow', 'True Sansha', 'Dark Blood', 'Dread Guristas']) {
        assert.equal(short_charge(`${faction} Iron Charge L`), 'Iron Charge')
    }
    assert.equal(short_charge('Quake L'), 'Quake')
    assert.equal(short_charge('Scorch S'), 'Scorch')
    // Only a whole word at the end is a size, and only a whole faction at the start is dropped.
    assert.equal(short_charge('Nova Rage Rocket'), 'Nova Rage Rocket')
    assert.equal(short_charge('Shadowy Thing XL'), 'Shadowy Thing')
    assert.equal(short_charge('Scourge Fury Light Missile'), 'Scourge Fury Light Missile')
    // Never an empty name.
    assert.equal(short_charge('Republic Fleet'), 'Republic Fleet')
    assert.equal(short_charge('L'), 'L')
    assert.equal(short_charge(null), '')
})

test('reach: optimal plus falloff for guns, flight range alone for missiles; damage types short', () => {
    assert.equal(reach({ optimal_km: 30, falloff_km: 43.8 }), '30 + 43.8 km')
    assert.equal(reach({ optimal_km: 8.4, falloff_km: 0 }), '8.4 km')
    assert.equal(reach({}), '0 km')
    assert.equal(damage_label(['thermal', 'kinetic']), 'Therm/Kin')
    assert.equal(damage_label(['em']), 'EM')
    assert.equal(damage_label(['explosive', '<b>']), 'Exp')   // only the four the game has
    assert.equal(damage_label(undefined), '')
})

test('a cycle or reload timer counts whole seconds down and knows how far in it is', () => {
    assert.deepEqual(timer(1000, 11000, 1000), { done: false, total_ms: 10000, elapsed_ms: 0, seconds: 10, text: '10s' })
    assert.deepEqual(timer(1000, 11000, 4500), { done: false, total_ms: 10000, elapsed_ms: 3500, seconds: 7, text: '7s' })
    assert.equal(timer(1000, 11000, 10999).text, '1s')         // never "0s" while it runs
    assert.deepEqual(timer(1000, 11000, 11000), { done: true, total_ms: 10000, elapsed_ms: 10000, seconds: 0, text: '' })
    assert.equal(timer(1000, 11000, 99999).done, true)
    assert.equal(timer(null, null, 5).done, true)              // none started
    assert.equal(timer(1000, 1000, 1000).done, true)           // a laser: no reload time
})

// ---- the countdown, per group

// One group of the fit's state, as weapon_view keeps it.
const group = (loaded_charge_id, timer = null, size = 1) => ({ size, loaded_charge_id, timer })
const fit = (w, groups) => ({ weapon_type_id: w.type_id, count: gun_count(w), groups })
const cycle = (from, secs) => ({ kind: 'cycle', started_ms: from, until_ms: from + secs * 1000 })
const reload = (from, secs) => ({ kind: 'reload', started_ms: from, until_ms: from + secs * 1000 })
// Eight lasers (no reload: crystals swap at once) and five launchers.
const NAPOC = {
    key: 'f:8', ship_name: 'Apocalypse Navy Issue', ship_type_id: 17726, role: 'primary',
    type_id: 3057, name: 'Mega Pulse Laser II', count: 8, cycle_s: 5.07, reload_s: 0,
    charges: [
        { type_id: 12820, name: 'Scorch L', optimal_km: 66.2, falloff_km: 12.5, damage_types: ['em', 'thermal'] },
        { type_id: 12816, name: 'Conflagration L', optimal_km: 23.6, falloff_km: 12.5, damage_types: ['em', 'thermal'] },
    ],
}
const BIFROST = {
    key: 'f:5', ship_name: 'Bifrost', ship_type_id: 37480, role: 'primary',
    type_id: 10631, name: 'Rocket Launcher II', count: 5, cycle_s: 3.06, reload_s: 10,
    charges: [
        { type_id: 24473, name: 'Nova Rage Rocket', optimal_km: 8.4, falloff_km: 0, damage_types: ['explosive'] },
        { type_id: 266, name: 'Scourge Rocket', optimal_km: 10.1, falloff_km: 0, damage_types: ['kinetic'] },
    ],
}
const slots_of = html => [...html.matchAll(/data-group="(\d+)" data-col="(\d+)"/g)].map(m => [Number(m[1]), Number(m[2])])

test("gun count: the fit's online guns, 1 to 8, and 1 from an older backend", () => {
    assert.equal(gun_count(NAPOC), 8)
    assert.equal(gun_count(BIFROST), 5)
    assert.equal(gun_count(TFI), 1)                          // no count sent
    for (const [count, want] of [[0, 1], [-3, 1], [12, 8], [3.7, 3], ['4', 4], [null, 1], ['x', 1]]) assert.equal(gun_count({ count }), want, String(count))
    assert.equal(gun_count(null), 1)
})

test('clicking the weapon starts a cycle; an ammo from the tray loads it and starts a reload', () => {
    const view = view_of()
    const cycling = ammo_cycle(null, TFI, T0)
    assert.deepEqual(cycling, { fits: { 'f:1': fit(TFI, [group(21918, cycle(T0, 18.07))]) } })
    let html = strip(view, cycling, T0 + 5000)
    assert.match(html, new RegExp(`class="wp-slot is-cycle" data-timer data-timer-started="${T0}" data-timer-until="${T0 + 18070}"`))
    assert.match(html, /data-timer-text role="timer">14s</)
    assert.match(readout(view, cycling, null, T0 + 5000), /wp-readout__state">Cycling</)

    // An ammo, mid-cycle: it is loaded, and the reload replaces the cycle from now.
    const reloading = ammo_load(cycling, TFI, 12765, T0 + 5000)
    assert.deepEqual(reloading.fits['f:1'], fit(TFI, [group(12765, reload(T0 + 5000, 10))]))
    html = strip(view, reloading, T0 + 5000)
    assert.match(html, /class="wp-slot is-reload"/)
    assert.match(html, /data-timer-text role="timer">10s</)
    const tray = ammo_tray(view, reloading, 0)
    assert.match(tray, /data-ammo="12765" data-ammo-group="0" data-tip-charge="12765" aria-pressed="true"/)
    assert.match(tray, /data-ammo="21918" data-ammo-group="0" data-tip-charge="21918" aria-pressed="false"/)
    assert.match(readout(view, reloading, null, T0 + 5000), /wp-readout__state">Reloading</)

    // Clicking again while it runs starts over cleanly; the ammo already loaded reloads too.
    assert.deepEqual(ammo_load(reloading, TFI, 12765, T0 + 9000).fits['f:1'].groups[0].timer, reload(T0 + 9000, 10))
    assert.deepEqual(ammo_cycle(reloading, TFI, T0 + 9000).fits['f:1'].groups[0].timer, cycle(T0 + 9000, 18.07))
    // An ammo this weapon doesn't have (another fit's), no weapon on show, or a group it doesn't have: no change.
    assert.equal(ammo_load(reloading, TFI, 12777, T0 + 9000), reloading)
    assert.equal(ammo_load(reloading, null, 12765, T0 + 9000), reloading)
    assert.equal(ammo_load(reloading, TFI, 12765, 1, T0 + 9000), reloading)
    assert.equal(ammo_cycle(reloading, null, T0 + 9000), reloading)
    assert.equal(ammo_cycle(reloading, TFI, 3, T0 + 9000), reloading)
    assert.equal(ammo_cycle(reloading, TFI, -1, T0 + 9000), reloading)
    assert.equal(ammo_cycle(null, null, T0), null)

    // Time up: ready again, the ammo stays loaded, and the view drops the countdown (and goes quiet).
    assert.equal(ammo_settle(reloading, T0 + 14999), reloading)
    const ready = ammo_settle(reloading, T0 + 15000)
    assert.deepEqual(ready.fits['f:1'], fit(TFI, [group(12765)]))
    assert.doesNotMatch(strip(view, ready, T0 + 15000), /data-timer-started|is-reload/)
    assert.equal(readout(view, ready, null, T0 + 15000), '')
    assert.equal(ammo_settle(null), null)
    // A redraw after the time is up, before it is settled, shows no countdown either.
    assert.doesNotMatch(strip(view, reloading, T0 + 20000) + readout(view, reloading, null, T0 + 20000), /data-timer-started|is-reload|Reloading/)
})

test('a weapon with no reload time (lasers) swaps ammo with no countdown', () => {
    const laser = { ...TFI, reload_s: 0 }
    const swapped = ammo_load(ammo_cycle(null, laser, T0), laser, 12765, T0 + 1000)
    assert.deepEqual(swapped.fits['f:1'], fit(laser, [group(12765)]))
})

test('each fit keeps its own groups, ammo and countdowns: another fit on show never wipes them', () => {
    // A reload on the Tempest Fleet Issue, then the Sleipnir comes on show (picked, or the FC's other client
    // in front) and a cycle starts there.
    let state = ammo_load(null, TFI, 12765, T0)
    const on_sleipnir = view_of({ weapon: SLEIPNIR })
    assert.doesNotMatch(strip(on_sleipnir, state, T0 + 1000), /data-timer-started/)
    state = ammo_cycle(state, SLEIPNIR, T0 + 1000)
    assert.deepEqual(Object.keys(state.fits), ['f:1', 'f:2'])
    assert.match(strip(on_sleipnir, state, T0 + 2000), new RegExp(`is-cycle" data-timer data-timer-started="${T0 + 1000}" data-timer-until="${T0 + 4930}"`))
    // Back to the first: its reload is where it really is, with the ammo that was called.
    const back = strip(view_of(), state, T0 + 4000)
    assert.match(back, new RegExp(`is-reload" data-timer data-timer-started="${T0}" data-timer-until="${T0 + 10000}"`))
    assert.match(ammo_tray(view_of(), state, 0), /data-ammo="12765" [^>]*aria-pressed="true"/)
    // Countdowns end on every fit, shown or not.
    const done = ammo_settle(state, T0 + 10000)
    assert.equal(done.fits['f:1'].groups[0].timer, null)
    assert.equal(done.fits['f:2'].groups[0].timer, null)
})

test('a fit starts over when its weapon, its gun count or a loaded ammo is gone', () => {
    const state = ammo_load(null, TFI, 12765, T0)
    // The fit was edited mid-fleet: another gun, or the ammo that was loaded is no longer carried.
    const regunned = view_of({ weapon: { ...TFI, type_id: 2865 } })
    assert.doesNotMatch(strip(regunned, state, T0), /data-timer-started/)
    assert.match(ammo_tray(regunned, state, 0), /data-ammo="21918" [^>]*aria-pressed="true"/)
    const fewer = view_of({ weapon: { ...TFI, charges: [TFI.charges[0]] } })
    assert.match(ammo_tray(fewer, state, 0), /data-ammo="21918" [^>]*aria-pressed="true"/)
    assert.doesNotMatch(strip(fewer, state, T0), /data-timer-started/)
    // A click then starts from the fresh fit.
    assert.deepEqual(ammo_cycle(state, regunned.weapon, T0).fits['f:1'], { weapon_type_id: 2865, count: 1, groups: [group(21918, cycle(T0, 18.07))] })
    // Grouped, then a gun goes offline (seven, not eight): eight single guns again, none grouped.
    const grouped = group_all(null, NAPOC)
    const seven = { ...NAPOC, count: 7 }
    assert.deepEqual(slots_of(strip(view_of({ weapon: seven }), grouped, T0)).length, 7)
    assert.deepEqual(group_merge(grouped, seven, 0, 1).fits['f:8'].groups.map(g => g.size), [2, 1, 1, 1, 1, 1])
    // State another version (or a bug) left in a bad shape is never drawn: the fit starts over.
    for (const groups of [[], [group(12820, null, 7)], [group(12820, null, 0), group(12820, null, 8)], [group(12777, null, 8)], [{ ...group(12820), size: 1.5 }], null]) {
        const odd = { fits: { 'f:8': { weapon_type_id: 3057, count: 8, groups } } }
        assert.equal(slots_of(strip(view_of({ weapon: NAPOC }), odd, T0)).length, 8, JSON.stringify(groups))
    }
})

// ---- weapon groups

test('eight lasers: eight slots over High Slots 1-8, five launchers five, an older backend one', () => {
    for (const [w, n] of [[NAPOC, 8], [BIFROST, 5], [TFI, 1], [{ ...TFI, count: 30 }, 8]]) {
        const html = strip(view_of({ weapon: w }), null, T0)
        assert.deepEqual(slots_of(html), Array.from({ length: n }, (_, i) => [i, i]))
        assert.equal((html.match(/data-ammo-open="/g) || []).length, n)
        assert.doesNotMatch(html, /wp-slot__count|style=|undefined|NaN/)
        // Group All only when there is more than one gun to group.
        assert.equal(/data-group-all/.test(html), n > 1)
    }
    assert.match(strip(view_of({ weapon: NAPOC }), null, T0), /<button class="wp-link" data-interactive data-group-all aria-pressed="false" title="Group all weapons"/)
})

test('drag one gun onto another to group them; the stack keeps the ammo and countdown it was dropped on', () => {
    // Slot 3 cycling with Conflagration, slot 1 idle with Scorch.
    let state = ammo_load(null, NAPOC, 12816, 2, T0)
    state = ammo_cycle(state, NAPOC, 2, T0)
    state = group_merge(state, NAPOC, 0, 2)
    let groups = state.fits['f:8'].groups
    assert.deepEqual(groups.map(g => g.size), [1, 2, 1, 1, 1, 1, 1])
    assert.deepEqual(groups[1], group(12816, cycle(T0, 5.07), 2))
    // The stack shows EVE's group count; the slots close up from High Slot 1.
    const html = strip(view_of({ weapon: NAPOC }), state, T0 + 1000)
    assert.deepEqual(slots_of(html), Array.from({ length: 7 }, (_, i) => [i, i]))
    assert.equal((html.match(/class="wp-slot__count" aria-label="2 grouped">2</g) || []).length, 1)
    assert.match(html, /aria-label="2 grouped Mega Pulse Laser II, Conflagration L loaded, cycling\. Start a cycle countdown"/)
    // Onto a stack: it grows. Onto itself, or a group that isn't there: nothing.
    state = group_merge(state, NAPOC, 6, 1)
    assert.deepEqual(state.fits['f:8'].groups.map(g => g.size), [1, 3, 1, 1, 1, 1])
    for (const [from, to] of [[1, 1], [0, 6], [9, 0], [-1, 0], ['1', 0]]) assert.equal(group_merge(state, NAPOC, from, to), state, `${from} -> ${to}`)
    assert.equal(group_merge(state, null, 0, 1), state)
    // Each group cycles and reloads on its own.
    state = ammo_cycle(state, NAPOC, 3, T0 + 500)
    state = ammo_load(state, BIFROST, 24473, 0, T0 + 500)                      // another fit: its own entry
    groups = state.fits['f:8'].groups
    assert.deepEqual(groups.map(g => g.timer && g.timer.started_ms), [null, T0, null, T0 + 500, null, null])
    assert.deepEqual(state.fits['f:5'].groups.map(g => !!g.timer), [true, false, false, false, false])
    // Settling ends each group's countdown at its own time.
    const settled = ammo_settle(state, T0 + 5070)
    assert.deepEqual(settled.fits['f:8'].groups.map(g => !!g.timer), [false, false, false, true, false, false])
})

test('ungroup a stack where it stands, and Group All / Ungroup All as in EVE', () => {
    let state = ammo_load(null, BIFROST, 266, 1, T0)                           // slot 2: Scourge, reloading
    state = group_merge(state, BIFROST, 2, 1)
    assert.deepEqual(state.fits['f:5'].groups.map(g => [g.size, g.loaded_charge_id]), [[1, 24473], [2, 266], [1, 24473], [1, 24473]])
    // Ungroup: two single launchers where the stack was, each with its ammo and the running reload.
    const split = group_split(state, BIFROST, 1)
    assert.deepEqual(split.fits['f:5'].groups, [group(24473), group(266, reload(T0, 10)), group(266, reload(T0, 10)), group(24473), group(24473)])
    assert.notEqual(split.fits['f:5'].groups[1].timer, split.fits['f:5'].groups[2].timer)   // copies, not shared
    for (const i of [0, 4, 9, -1]) assert.equal(group_split(state, BIFROST, i), state, String(i))
    // Group All: every launcher in one stack, with the first group's ammo and countdown.
    const all = group_all(state, BIFROST)
    assert.deepEqual(all.fits['f:5'].groups, [group(24473, null, 5)])
    let html = strip(view_of({ weapon: BIFROST }), all, T0)
    assert.deepEqual(slots_of(html), [[0, 0]])
    assert.match(html, /class="wp-slot__count" aria-label="5 grouped">5</)
    assert.match(html, /data-group-all aria-pressed="true" title="Ungroup all weapons"/)
    // Ungroup All: five on their own again, keeping that ammo.
    const apart = group_all(all, BIFROST)
    assert.deepEqual(apart.fits['f:5'].groups, Array.from({ length: 5 }, () => group(24473)))
    html = strip(view_of({ weapon: BIFROST }), apart, T0)
    assert.match(html, /data-group-all aria-pressed="false" title="Group all weapons"/)
    // One gun: nothing to group.
    assert.equal(group_all(state, TFI), state)
    assert.equal(group_all(state, null), state)
    // The whole stack takes an ammo and reloads at once.
    const loaded = ammo_load(all, BIFROST, 266, 0, T0 + 2000)
    assert.deepEqual(loaded.fits['f:5'].groups, [group(266, reload(T0 + 2000, 10), 5)])
})

test("the ammo menu: Reload, one labelled row per ammo, then All groups and Ungroup, as EVE's right-click menu", () => {
    const view = view_of({ weapon: BIFROST })
    let state = group_merge(null, BIFROST, 3, 2)                                  // [1, 1, 2, 1]
    // Single launcher: Reload first (with the reload time), its ammo rows, the loaded one pressed, and
    // All groups (there is more than one group).
    let tray = ammo_tray(view, state, 1)
    assert.match(tray, /^<div class="wp-tray" data-interactive data-pop-col="1" role="group" aria-label="Ammo for High Slot 2: reload, or click an ammo to load it, and start the reload countdown">/)
    assert.match(tray, /^<div[^>]*><button class="wp-menu__item wp-menu__item--reload" data-interactive data-ammo-reload="1" aria-label="Reload Nova Rage Rocket"><span class="wp-menu__name">Reload<\/span><span class="wp-menu__aside">10s<\/span><\/button>/)
    assert.equal((tray.match(/data-ammo="/g) || []).length, 2)
    assert.match(tray, /<button class="wp-menu__item" data-interactive data-ammo="24473" data-ammo-group="1" data-tip-charge="24473" aria-pressed="true" aria-label="Reload Nova Rage Rocket"><img class="wp-icon" src="[^"]*types\/24473\/icon[^"]*" alt="" width="18" height="18"[^>]*><span class="wp-menu__name">Nova Rage Rocket<\/span><span class="wp-menu__aside">8\.4 km · Exp<\/span><\/button>/)
    assert.match(tray, /aria-pressed="false" aria-label="Load Scourge Rocket">.*?<span class="wp-menu__name">Scourge Rocket<\/span><span class="wp-menu__aside">10\.1 km · Kin<\/span>/)
    assert.match(tray, /<button class="wp-menu__item wp-menu__item--action" data-interactive data-ammo-all aria-pressed="false" title="Apply to every weapon group"><span class="wp-menu__name">All groups<\/span><span class="wp-menu__aside"><\/span><\/button>/)
    assert.doesNotMatch(tray, /data-group-split/)
    assert.match(ammo_tray(view, state, 1, { all: true }), /data-ammo-all aria-pressed="true" [^>]*><span class="wp-menu__name">All groups<\/span><span class="wp-menu__aside">on<\/span>/)
    // In order: Reload, the ammo, then the group actions.
    const at = text => tray.indexOf(text)
    assert.ok(at('data-ammo-reload') < at('data-ammo="24473"') && at('data-ammo="266"') < at('data-ammo-all'))
    // The stack: Ungroup too, last.
    tray = ammo_tray(view, state, 2)
    assert.match(tray, /aria-label="Ammo for 2 grouped weapons: /)
    assert.match(tray, /<button class="wp-menu__item wp-menu__item--action" data-interactive data-group-split="2" title="Ungroup these 2 weapons"><span class="wp-menu__name">Ungroup<\/span><span class="wp-menu__aside">×2<\/span><\/button><\/div>$/)
    // Faction ammo is named short in the row; its full name is in the label and in the readout on hover.
    const tfi = ammo_tray(view_of(), null, 0)
    assert.match(tfi, /aria-label="Reload Republic Fleet Phased Plasma L">.*?<span class="wp-menu__name">Phased Plasma<\/span><span class="wp-menu__aside">30 \+ 43\.8 km · Therm\/Kin<\/span>/)
    // 'all' loads every group at once.
    state = ammo_load(state, BIFROST, 266, 'all', T0)
    assert.deepEqual(state.fits['f:5'].groups.map(g => [g.size, g.loaded_charge_id, g.timer.until_ms]), [[1, 266, T0 + 10000], [1, 266, T0 + 10000], [2, 266, T0 + 10000], [1, 266, T0 + 10000]])
    // One group, no All groups; no menu for a group that isn't there, no fit, or nothing open.
    assert.doesNotMatch(ammo_tray(view, group_all(null, BIFROST), 0), /data-ammo-all/)
    for (const open of [null, undefined, 4, -1, '1', 1.5]) assert.equal(ammo_tray(view, state, open), '', String(open))
    assert.equal(ammo_tray(view_of({ weapon: null }), null, 0), '')
    assert.equal(ammo_tray(OFF, null, 0), '')
    // Every control takes the mouse, names are escaped, nothing is styled inline.
    for (const tag of tfi.match(/<button[^>]*>/g)) assert.match(tag, /data-interactive/)
    assert.match(tfi, /aria-label="Load Tremor L">.*?<span class="wp-menu__name">Tremor<\/span>/)
    assert.doesNotMatch(tfi + tray, /style=|undefined|NaN/)
    // Escaping: a name with markup in it is drawn as text.
    const escaped = ammo_tray(view_of({ weapon: ESCAPING }), null, 0)
    assert.match(escaped, /aria-label="Load Tremor &lt;L&gt;"/)
    assert.match(escaped, /<span class="wp-menu__name">Tremor &lt;L&gt;<\/span>/)
    assert.doesNotMatch(escaped, /Tremor <L>/)
})

test('lasers swap crystals at once: no Reload row, and Reload does nothing for them', () => {
    const tray = ammo_tray(view_of({ weapon: NAPOC }), null, 0)
    assert.doesNotMatch(tray, /data-ammo-reload|>Reload</)
    assert.equal((tray.match(/data-ammo="/g) || []).length, 2)
    for (const reload_s of [0, null, undefined, 'x', -3]) {
        const w = { ...TFI, reload_s }
        assert.doesNotMatch(ammo_tray(view_of({ weapon: w }), null, 0), /data-ammo-reload/, String(reload_s))
        assert.equal(ammo_reload(null, w, 0, T0), null, String(reload_s))
    }
})

test("Reload: the group's own loaded ammo again, and with all, every group its own", () => {
    // Five launchers in three groups on two ammo: [Nova x1, Scourge x2, Nova x2].
    let state = group_merge(null, BIFROST, 2, 1)
    state = group_merge(state, BIFROST, 3, 2)
    state = ammo_load(state, BIFROST, 266, 1, T0 - 60_000)
    state = ammo_settle(state, T0)
    const before = state.fits['f:5'].groups.map(g => [g.size, g.loaded_charge_id, g.timer])
    assert.deepEqual(before, [[1, 24473, null], [2, 266, null], [2, 24473, null]])
    // One group: its own ammo, a reload countdown on it alone.
    const one = ammo_reload(state, BIFROST, 1, T0)
    assert.deepEqual(one.fits['f:5'].groups.map(g => [g.size, g.loaded_charge_id, g.timer]),
        [[1, 24473, null], [2, 266, reload(T0, 10)], [2, 24473, null]])
    // Every group: each reloads what it has, none takes another's ammo.
    const all = ammo_reload(state, BIFROST, 'all', T0)
    assert.deepEqual(all.fits['f:5'].groups.map(g => [g.size, g.loaded_charge_id, g.timer]),
        [[1, 24473, reload(T0, 10)], [2, 266, reload(T0, 10)], [2, 24473, reload(T0, 10)]])
    // Reload while a cycle runs replaces it, as any new countdown does.
    const cycling = ammo_cycle(state, BIFROST, 0, T0)
    assert.deepEqual(ammo_reload(cycling, BIFROST, 0, T0 + 500).fits['f:5'].groups[0].timer, reload(T0 + 500, 10))
    // A fresh fit reloads its first ammo; a group that isn't there, or no weapon, changes nothing.
    assert.deepEqual(ammo_reload(null, TFI, 0, T0).fits['f:1'].groups, [group(21918, reload(T0, 10))])
    for (const i of [3, -1, 1.5, '0', null]) assert.equal(ammo_reload(state, BIFROST, i, T0), state, String(i))
    assert.equal(ammo_reload(state, null, 0, T0), state)
})

// ---- the rack

test('the rack: one slot per group with its ammo in the corner, the hull badge, everything escaped and safe to click through', () => {
    const html = strip(view_of(), null, T0)
    // The slot: the weapon icon, the first ammo loaded in its corner (a click there opens the tray), the
    // sweep ring, and no countdown yet.
    assert.match(html, /<button class="wp-slot" data-interactive data-group="0" data-col="0" data-ammo-cycle data-tip-group="0" aria-label="1400mm Howitzer Artillery II, Republic Fleet Phased Plasma L loaded\. Start a cycle countdown">/)
    assert.match(html, /types\/2961\/icon\?size=64" alt="" width="32" height="32"/)
    assert.match(html, /<span class="wp-slot__charge" data-ammo-open="0" title="Change ammo"><img class="wp-icon" src="[^"]*types\/21918\/icon\?size=64" alt="" width="14" height="14"/)
    assert.match(html, /class="wp-slot__sweep"/)
    assert.match(html, /<span class="wp-slot__time" data-timer-text role="timer"><\/span>/)
    assert.doesNotMatch(html, /data-timer-started/)
    // The hull badge: the ship's own icon with a small arrow, left of the slots. It opens the picker.
    assert.equal((html.match(/class="wp-hull"/g) || []).length, 1)
    assert.match(html, /<button class="wp-hull" data-interactive data-weapon-picker data-tip="fit" aria-haspopup="true" aria-label="Tempest Fleet Issue\. Choose a weapon fit">/)
    assert.match(html, /types\/17732\/icon\?size=64" alt="" width="22" height="22"/)
    assert.match(html, /<span class="wp-hull__next" aria-hidden="true">▸<\/span>/)
    assert.ok(html.indexOf('class="wp-hull"') < html.indexOf('class="wp-slot'))
    // The ammo is in the tray, not on the rack; names only where a screen reader finds them, escaped.
    assert.doesNotMatch(html, /class="wp-tile"|data-ammo="/)
    const tremor = strip(view_of({ weapon: ESCAPING }), ammo_load(null, ESCAPING, 12765, T0 - 20000), T0)
    assert.match(tremor, /Tremor &lt;L&gt; loaded/)
    assert.doesNotMatch(tremor, /Tremor <L>/)
    // Everything clickable is marked for the overlay's hit-testing, and nothing is styled inline (CSP).
    for (const tag of strip(view_of({ weapon: NAPOC }), group_merge(null, NAPOC, 0, 1), T0).match(/<button[^>]*>/g)) assert.match(tag, /data-interactive/)
    assert.doesNotMatch(html, /style=|undefined|NaN/)
    // A fit the FC picked by hand marks the badge; the fit's own icons show.
    const picked = strip(view_of({ weapon: SLEIPNIR, follow: false }), null, T0)
    assert.match(picked, /<button class="wp-hull is-picked" [^>]*aria-label="Sleipnir\. Choose a weapon fit">/)
    assert.match(picked, /types\/22444\/icon/)
    assert.match(picked, /types\/2913\/icon/)
})

test('no fit to show yet (a fleet without a doctrine): an empty slot, the badge to pick one, and how', () => {
    for (const weapon of [null, {}, { ...TFI, charges: [] }, { ...TFI, key: undefined }]) {
        const view = view_of({ weapon, fleet: [] })
        const html = strip(view, null, T0)
        assert.match(html, /<span class="wp-slot wp-slot--empty" data-col="0" aria-hidden="true">/)
        assert.match(html, /<button class="wp-hull" data-interactive data-weapon-picker data-tip="fit" aria-haspopup="true" aria-label="Choose a weapon fit"><span class="wp-hull__plus" aria-hidden="true">\+<\/span>/)
        assert.doesNotMatch(html, /wp-tile"|data-ammo|data-group|<img|undefined|NaN/)
        assert.equal(readout(view, null, null, T0), '<span class="wp-readout__text">Pick a weapon fit</span><span class="wp-readout__state"></span>')
        assert.equal(readout(view, null, 'fit', T0), '<span class="wp-readout__text">Pick a weapon fit</span><span class="wp-readout__state"></span>')
    }
    // The picked fit is on its way from the API.
    assert.match(readout(view_of({ weapon: null, loading: true }), null, null, T0), /wp-readout__text">Loading the fit…</)
    // A message from the main process takes the line, escaped.
    assert.match(readout(view_of({ notice: 'Could not load <that> fit' }), null, null, T0), /wp-readout__text">Could not load &lt;that&gt; fit</)
})

test('not the FC of a live fleet: nothing to draw', () => {
    for (const view of [OFF, null, undefined, { ...view_of(), active: false }]) {
        assert.equal(strip(view, null, T0), '')
        assert.equal(ammo_tray(view, null, 0), '')
        assert.equal(readout(view, null, 'fit', T0), '')
    }
})

test('the readout: quiet when idle; the ship, an ammo or a group under the cursor; the newest countdown', () => {
    const view = view_of()
    const text = (v, state, hover, open = null) => /wp-readout__text">([^<]*)</.exec(readout(v, state, hover, T0, open))[1]
    // Nothing under the cursor and nothing counting: no line at all, so the space over EVE stays clear.
    assert.equal(readout(view, null, null, T0), '')
    // On an ammo tile: that ammo (escaped), short enough for one line: no faction, no size.
    assert.equal(text(view, null, 'c12765'), 'Tremor · 108 + 43.8 km · Exp/Kin')
    assert.equal(text(view, null, 12765), 'Tremor · 108 + 43.8 km · Exp/Kin')
    assert.equal(text(view_of({ weapon: ESCAPING }), null, 'c12765'), 'Tremor &lt;L&gt; · 108 + 43.8 km · Exp/Kin')   // escaping
    // On a gun: its loaded ammo. On the hull badge: the ship, how many guns and which.
    assert.equal(text(view, null, 'g0'), 'Phased Plasma · 30 + 43.8 km · Therm/Kin')
    assert.equal(text(view, null, 'fit'), 'Tempest Fleet Issue · 1400mm Howitzer Artillery II')
    assert.equal(text(view_of({ weapon: NAPOC }), null, 'fit'), 'Apocalypse Navy Issue · 8× Mega Pulse Laser II')
    const sleipnir = view_of({ weapon: SLEIPNIR })
    assert.equal(text(sleipnir, null, 'g0'), 'Hail · 1.5 + 15.2 km · Exp/Kin')
    // The cursor was on a tile or slot of the fit before: quiet again.
    assert.equal(readout(sleipnir, null, 'c12765', T0), '')
    assert.equal(readout(sleipnir, null, 'g4', T0), '')
    // A stack says how many; a running countdown takes the place of the damage types.
    const napoc = view_of({ weapon: NAPOC })
    let state = group_merge(null, NAPOC, 0, 1)
    assert.equal(text(napoc, state, 'g0'), 'Scorch · 66.2 + 12.5 km · EM/Therm · ×2')
    state = ammo_cycle(state, NAPOC, 0, T0 - 1000)
    assert.equal(readout(napoc, state, 'g0', T0), '<span class="wp-readout__text">Scorch · 66.2 + 12.5 km · ×2</span><span class="wp-readout__state">Cycling</span>')
    // Not hovered: the newest countdown; the open tray's group comes first.
    // Lasers swap crystals with no reload: a load starts no countdown, so the cycle is still the newest.
    state = ammo_load(state, NAPOC, 12816, 3, T0 - 500)
    assert.equal(state.fits['f:8'].groups[3].loaded_charge_id, 12816)
    assert.equal(readout(napoc, state, null, T0), '<span class="wp-readout__text">Scorch · 66.2 + 12.5 km · ×2</span><span class="wp-readout__state">Cycling</span>')
    state = ammo_load(state, BIFROST, 266, 2, T0 - 500)
    const bifrost = view_of({ weapon: BIFROST })
    assert.equal(readout(bifrost, state, null, T0), '<span class="wp-readout__text">Scourge Rocket · 10.1 km</span><span class="wp-readout__state">Reloading</span>')
    assert.equal(text(bifrost, state, null, 0), 'Nova Rage Rocket · 8.4 km · Exp')
    // On a tile or the badge it is that, even while a countdown runs.
    assert.equal(readout(bifrost, state, 'c266', T0), '<span class="wp-readout__text">Scourge Rocket · 10.1 km · Kin</span><span class="wp-readout__state"></span>')
    assert.equal(readout(bifrost, state, 'fit', T0), '<span class="wp-readout__text">Bifrost · 5× Rocket Launcher II</span><span class="wp-readout__state"></span>')
    // Long faction ammo names lose the faction and the size, which is what keeps the line short.
    for (const name of ['Republic Fleet Depleted Uranium L', 'Imperial Navy Multifrequency XL', 'Federation Navy Antimatter Charge L']) {
        const long = view_of({ weapon: { ...TFI, charges: [{ type_id: 1, name, optimal_km: 25.5, falloff_km: 43.8, damage_types: ['explosive', 'thermal'] }] } })
        assert.match(readout(long, null, 'g0', T0), /wp-readout__text">(Depleted Uranium|Multifrequency|Antimatter Charge) · 25\.5 \+ 43\.8 km · Exp\/Therm</)
    }
    // A missile has no falloff; ammo with no damage types listed has no trailing dot.
    const rocket = { type_id: 24473, name: 'Nova Rage Rocket', optimal_km: 8.4, falloff_km: 0, damage_types: [] }
    assert.match(readout(view_of({ weapon: { ...TFI, charges: [rocket] } }), null, 'g0', T0), /wp-readout__text">Nova Rage Rocket · 8\.4 km</)
    assert.doesNotMatch(readout(view, null, 'g0', T0) + readout(view, null, 'fit', T0), /style=|undefined|NaN/)
})

// ---- the picker

test('the picker: follow, this fleet, then every catalog fitting folded by hull class', () => {
    const html = picker(view_of())
    // Following the fleet and the ship is the first row, and it is on.
    assert.match(html, /^<button class="wp-pick wp-pick--follow" data-pick-follow aria-pressed="true"><span class="wp-pick__name">Follow fleet doctrine<\/span>/)
    // The three sections come in order.
    const at = text => html.indexOf(text)
    assert.ok(at('data-pick-follow') < at('This fleet') && at('This fleet') < at('data-pick="f:1"') && at('data-pick="f:1"') < at('All weapon fittings'))
    // This fleet: the ship and its gun, one click each. Nothing is pressed while following.
    assert.match(html, /<button class="wp-pick" data-pick="f:1" aria-pressed="false"><img class="wp-icon" src="[^"]*types\/17732\/icon[^>]*><span class="wp-pick__name">Tempest Fleet Issue<\/span><span class="wp-pick__aside">1400mm Howitzer Artillery II<\/span><\/button>/)
    assert.match(html, /data-pick="f:2" aria-pressed="false">.*?Sleipnir<\/span>/)
    // The catalog: one group per hull class, by name with the unnamed class last, each folded shut with its count.
    const groups = [...html.matchAll(/<details class="wp-group"( open)?><summary><span>([^<]*)<\/span><span class="wp-pick__aside">(\d+)<\/span>/g)].map(m => [m[2], m[3], !!m[1]])
    assert.deepEqual(groups, [['Battleship', '2', false], ['Command Ship', '1', false], ['Other', '1', false]])
    // A catalog row names the fitting and its gun, escaped; the rows keep the catalog's order.
    assert.match(html, /data-pick="f:30" aria-pressed="false">.*?<span class="wp-pick__name">\[FL33T\] Maelstrom<\/span><span class="wp-pick__aside">1400mm Howitzer Artillery II<\/span>/)
    assert.match(html, /\[FL33T\] Tempest &lt;Fleet&gt; Issue/)
    assert.doesNotMatch(html, /Tempest <Fleet>/)
    assert.ok(at('[FL33T] Maelstrom') < at('[FL33T] Tempest &lt;Fleet&gt;'))
    assert.doesNotMatch(html, /style=|undefined|NaN/)
})

test('the picker offers to snap the rack back onto the high slots once the FC has moved it', () => {
    assert.doesNotMatch(picker(view_of()), /data-weapon-snap/)
    const html = picker(view_of({ nudged: true }))
    assert.match(html, /^<button class="wp-pick wp-pick--snap" data-weapon-snap><span class="wp-pick__name">Snap back to high slots<\/span><\/button><button class="wp-pick wp-pick--follow"/)
    // Not for a pilot who is not the FC (there is no rack on screen).
    assert.doesNotMatch(picker({ ...OFF, nudged: true }), /data-weapon-snap/)
})

test('the picker marks the fit picked by hand and opens its group', () => {
    const maelstrom = { ...TFI, key: 'f:30', ship_name: 'Maelstrom', ship_type_id: 24694, role: '' }
    const html = picker(view_of({ weapon: maelstrom, follow: false }))
    assert.match(html, /data-pick-follow aria-pressed="false"/)
    assert.match(html, /data-pick="f:30" aria-pressed="true"/)
    assert.equal((html.match(/aria-pressed="true"/g) || []).length, 1)
    assert.match(html, /<details class="wp-group" open><summary><span>Battleship</)
    assert.match(html, /<details class="wp-group"><summary><span>Command Ship</)
    // A fit that is both in the fleet and in the catalog is marked in both places.
    const tfi = picker(view_of({ follow: false }))
    assert.equal((tfi.match(/data-pick="f:1" aria-pressed="true"/g) || []).length, 2)
    // While following, the fit on show is not marked: the first row is.
    assert.doesNotMatch(picker(view_of()), /data-pick="[^"]*" aria-pressed="true"/)
})

test('the picker with nothing in the fleet, no catalog (an older backend), or no fleet', () => {
    const bare = picker(view_of({ weapon: null, fleet: [] }))
    assert.match(bare, /No fit in this fleet has a weapon\./)
    assert.match(bare, /data-pick="f:30"/)
    const old = picker(view_of({ catalog: [] }))
    assert.match(old, /data-pick="f:1"/)
    assert.match(old, /No fittings to show\./)
    assert.doesNotMatch(old, /<details/)
    // One hull class only: no need to fold it.
    assert.match(picker(view_of({ catalog: [CATALOG[0]] })), /<details class="wp-group" open>/)
    for (const view of [OFF, null]) {
        assert.doesNotMatch(picker(view), /data-pick/)
        assert.match(picker(view), /Only while you are the FC of a live fleet\./)
    }
})

// ---- weapon.js, the rack's script, run against a small stand-in for the page

// Loads a page's own scripts (the order its HTML lists them) into one scope, as the page does. The stand-in
// page keeps what the scripts read back: the [data-timer] elements come from the HTML they wrote, and they
// are the same objects until that HTML is rewritten, as in a browser.
function page(file, start_ms = T0) {
    const vm = require('vm')
    const clock = { now: start_ms, step: 0 }
    const make = () => {
        const classes = new Set()
        const el = {
            hidden: false, dataset: {}, props: {}, handlers: {}, textContent: '', html: '', timers: [], attrs: {},
            style: { setProperty: (name, value) => { el.props[name] = value } },
            classList: {
                toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)), contains: name => classes.has(name),
                add: name => classes.add(name), remove: name => classes.delete(name),
            },
            setAttribute: (name, value) => { el.attrs[name] = value },
            removeAttribute: name => { delete el.attrs[name] },
            focus() {},
            addEventListener: (type, fn) => { el.handlers[type] = fn },
            querySelectorAll: () => [],
            querySelector: () => null,
        }
        Object.defineProperty(el, 'innerHTML', {
            get: () => el.html,
            set: html => {
                el.html = html
                el.timers = [...html.matchAll(/data-timer data-timer-started="(\d+)" data-timer-until="(\d+)"/g)].map(m => {
                    const text = make()
                    const timed = make()
                    timed.dataset = { timerStarted: m[1], timerUntil: m[2] }
                    timed.querySelector = () => text
                    return timed
                })
            },
        })
        return el
    }
    const ids = {}
    const by_id = id => (ids[id] = ids[id] || make())
    const body = make()
    body.classList.toggle('is-hidden', true)
    const handlers = {}
    const drag_handle = make()
    const document = {
        hidden: false, body, documentElement: make(),
        getElementById: by_id,
        addEventListener: (type, fn) => { (handlers[type] = handlers[type] || []).push(fn) },
        querySelectorAll: selector => (selector === '[data-timer]' ? by_id('strip').timers : []),
        querySelector: selector => (selector === '[data-drag-handle]' ? drag_handle : null),
        elementFromPoint: () => document.point || null,   // a test sets what is under the cursor
    }
    const api = {}
    const sent = []
    const tickers = []
    const context = vm.createContext({
        document, console,
        Date: class extends Date { static now() { const t = clock.now; clock.now += clock.step; return t } },
        setInterval: fn => tickers.push(fn), clearInterval() {}, setTimeout() {}, clearTimeout() {},
        addEventListener: (type, fn) => { (handlers[`window:${type}`] = handlers[`window:${type}`] || []).push(fn) },
        minmatar: {
            send: (...args) => sent.push(JSON.parse(JSON.stringify(args))),
            on_state: fn => { api.state = fn }, on_weapon: fn => { api.weapon = fn }, on_visibility: fn => { api.visibility = fn },
            on_fleet() {},
        },
    })
    context.window = context
    const html = fs.readFileSync(path.join(RENDERER, file), 'utf8')
    for (const [, name] of html.matchAll(/<script src="([^"]+)">/g)) {
        vm.runInContext(fs.readFileSync(path.join(RENDERER, name), 'utf8'), context, { filename: name })
    }
    // One event to the page's listeners; it says whether a listener called preventDefault().
    const fire = (type, target, extra = {}) => {
        const event = { target, prevented: false, preventDefault() { event.prevented = true }, button: 0, clientX: 0, clientY: 0, ...extra }
        ;(handlers[type] || []).forEach(fn => fn(event))
        return event
    }
    // An element the page drew, found by its data attributes (closest() answers for its own selector only).
    const over = dataset => {
        const classes = new Set()
        const el = { disabled: false, dataset, classes, classList: { add: c => classes.add(c), remove: c => classes.delete(c) } }
        const has = selector => selector.split(',').some(part => {
            const name = /\[data-([a-z-]+)\]/.exec(part)
            return name && name[1].replace(/-(.)/g, (_, c) => c.toUpperCase()) in dataset
        })
        el.closest = selector => (has(selector) ? el : null)
        return el
    }
    api.visibility(true)
    api.state({ locked: true })
    return { clock, tickers, sent, handlers, drag_handle, body, document, by_id, fire, over, visibility: api.visibility, weapon: api.weapon, state: api.state }
}

function strip_window(view, start_ms = T0) {
    const p = page('weapon.html', start_ms)
    p.weapon(view)
    const slot = i => p.over({ group: String(i), col: String(i), ammoCycle: '', tipGroup: String(i) })
    return {
        ...p,
        strip: p.by_id('strip'), tray: p.by_id('tray'), readout: p.by_id('readout'),
        slot,
        timers: () => p.by_id('strip').timers,
        slots: () => slots_of(p.by_id('strip').html),
        text: () => { const m = /wp-readout__text">([^<]*)</.exec(p.by_id('readout').html); return m ? m[1] : '' },
        hover: key => p.fire('mousemove', p.over(key == null ? {} : key === 'fit' ? { tip: 'fit' } : key[0] === 'g' ? { tipGroup: key.slice(1) } : { tipCharge: key.slice(1) })),
        click_group: i => p.fire('click', slot(i)),
        right_click: i => p.fire('contextmenu', slot(i)),
        click_corner: i => p.fire('click', p.over({ ammoOpen: String(i) })),
        click_ammo: (id, group = 0, extra) => p.fire('click', p.over({ ammo: String(id), ammoGroup: String(group), tipCharge: String(id) }), extra),
        click: dataset => p.fire('click', p.over(dataset)),
        click_hull: () => p.fire('click', p.over({ weaponPicker: '', tip: 'fit' })),
        // Press on slot `from`, move `dx` px with slot `to` (or nothing) under the cursor, and let go. A browser
        // then sends a click; it goes to the slot pressed when the cursor never left it.
        drag: (from, to, dx = 20) => {
            const source = slot(from)
            p.fire('pointerdown', source, { clientX: 100, clientY: 50 })
            p.document.point = to == null ? null : slot(to)
            p.fire('pointermove', source, { clientX: 100 + dx / 2, clientY: 50 })
            const during = { ...p.by_id('strip').attrs }
            p.fire('pointermove', source, { clientX: 100 + dx, clientY: 50 })
            p.fire('pointerup', source, { clientX: 100 + dx, clientY: 50 })
            p.fire('click', source)
            p.document.point = null
            return { during, source }
        },
    }
}

test('the rack has no box, no glass and no resize grip; only its controls take the mouse', () => {
    const html = fs.readFileSync(path.join(RENDERER, 'weapon.html'), 'utf8')
    assert.doesNotMatch(html, /eve-window__header|class="eve-window|id="resize"/)
    // The rack itself never takes the mouse (EVE gets every click between the slots); its controls do.
    assert.match(html, /<section class="wp-rack" aria-label="FC Weapon Timer">/)
    assert.doesNotMatch(/<section[^>]*>/.exec(html)[0], /data-interactive|data-drag-handle/)
    assert.match(html, /id="strip"/)
    assert.match(html, /id="tray"/)
    // Unpinning, moving and hiding work from the rack, so it can be moved while the Fleets window is closed.
    assert.match(html, /<span class="wp-grip" data-interactive data-drag-handle/)
    assert.match(html, /id="lock" data-interactive data-command="lock:toggle"/)
    assert.match(html, /data-interactive data-command="window:close"/)
    // weapon.css: one EVE UI unit is 1/444 of the window, slots on EVE's 51-unit pitch, ammo tray and
    // readout above the row, below it with the HUD at the top, and no box or glass of its own.
    const css = fs.readFileSync(path.join(RENDERER, 'weapon.css'), 'utf8')
    assert.match(css, /--u: calc\(100vw \/ 444\)/)
    assert.match(css, /left: calc\(\(37\.5 \+ 51 \* var\(--col, 0\)\) \* var\(--u\)\)/)
    for (let i = 1; i < 8; i++) assert.match(css, new RegExp(`\\.wp-slot\\[data-col="${i}"\\] \\{ --col: ${i}; \\}`))
    assert.match(css, /body\.is-top \{ --row: 28; \}/)
    assert.match(css, /\.wp-readout \{[^}]*pointer-events: none/)

    // eve_window.js moves the window by the grip, while unpinned only.
    const w = strip_window(view_of())
    const press = () => w.drag_handle.handlers.pointerdown({ button: 0, pointerId: 1, screenX: 10, screenY: 20, target: { closest: () => null } })
    w.drag_handle.setPointerCapture = () => {}
    press()
    assert.equal(w.sent.length, 0)                       // pinned: nothing moves
    w.body.classList.toggle('is-locked', false)
    press()
    assert.deepEqual(w.sent, [['drag:start', { kind: 'move', point: { x: 10, y: 20 } }]])
})

test("EVE's ship HUD at the top flips the rack: the tray and readout go below the row", () => {
    const w = strip_window(view_of())
    assert.equal(w.body.classList.contains('is-top'), false)
    w.state({ locked: true, eve_window: { ship_ui_top: true } })
    assert.equal(w.body.classList.contains('is-top'), true)
    w.state({ locked: true, eve_window: { ship_ui_top: false } })
    assert.equal(w.body.classList.contains('is-top'), false)
    w.state({ locked: true })
    assert.equal(w.body.classList.contains('is-top'), false)
})

test('a click cycles one group; a right-click or the ammo corner opens its tray, and an ammo loads that group', () => {
    const w = strip_window(view_of({ weapon: BIFROST }))
    assert.deepEqual(w.slots().length, 5)
    assert.equal(w.readout.html, '')                      // quiet

    w.click_group(3)
    assert.equal(w.timers().length, 1)
    assert.match(w.strip.html, /class="wp-slot is-cycle" data-timer [^>]*data-group="3"/)
    assert.match(w.readout.html, /Nova Rage Rocket · 8\.4 km<\/span><span class="wp-readout__state">Cycling/)

    // Right-click on slot 2: its tray, and the game's menu is not asked for.
    assert.equal(w.right_click(1).prevented, true)
    assert.match(w.tray.html, /data-pop-col="1"/)
    assert.equal(w.right_click(1).prevented, true)        // again: closed
    assert.equal(w.tray.html, '')
    w.click_corner(1)
    assert.match(w.tray.html, /data-pop-col="1"/)
    // The tray's group shows in the readout while it is open.
    assert.equal(w.text(), 'Nova Rage Rocket · 8.4 km · Exp')
    w.click_ammo(266, 1)
    assert.equal(w.tray.html, '')                         // picked: it closes
    assert.equal(w.timers().length, 2)
    assert.match(w.strip.html, /class="wp-slot is-reload" data-timer [^>]*data-group="1"/)
    assert.match(w.readout.html, /Scourge Rocket · 10\.1 km<\/span><span class="wp-readout__state">Reloading/)
    assert.equal(w.sent.length, 0)                        // nothing leaves the window

    // A right-click on nothing of ours is left alone; a click on anything else of ours closes the tray.
    assert.equal(w.fire('contextmenu', w.over({})).prevented, false)
    w.click_corner(0)
    w.click({})
    assert.equal(w.tray.html, '')
    // A tray stays put while a poll brings the same fit, and closes when another fit comes on show.
    w.right_click(4)
    w.weapon(view_of({ weapon: BIFROST }))
    assert.match(w.tray.html, /data-pop-col="4"/)
    w.weapon(view_of({ weapon: NAPOC }))
    assert.equal(w.tray.html, '')
    assert.equal(w.slots().length, 8)
    // Back again: the reload and the cycle still run where they were.
    w.weapon(view_of({ weapon: BIFROST }))
    assert.equal(w.timers().length, 2)
    // The hull badge: one command, and the tray closes. A second click is the same command (main toggles).
    w.right_click(0)
    w.click_hull()
    w.click_hull()
    assert.deepEqual(w.sent, [['weapon:picker'], ['weapon:picker']])
    assert.equal(w.tray.html, '')
    // Hiding closes the tray too.
    w.right_click(0)
    w.visibility(false)
    w.visibility(true)
    assert.equal(w.tray.html, '')
})

test('All, or Shift, loads every group; Ungroup in the tray splits a stack; Group All toggles', () => {
    const w = strip_window(view_of({ weapon: BIFROST }))
    w.right_click(2)
    w.click({ ammoAll: '' })
    assert.match(w.tray.html, /data-ammo-all aria-pressed="true"/)
    w.click_ammo(266, 2)
    assert.equal(w.timers().length, 5)
    assert.equal((w.strip.html.match(/is-reload/g) || []).length, 5)
    // The toggle is forgotten once used; Shift on a tile does the same once.
    w.right_click(0)
    assert.match(w.tray.html, /data-ammo-all aria-pressed="false"/)
    w.clock.now = T0 + 1000
    w.click_ammo(24473, 0, { shiftKey: true })
    assert.equal((w.strip.html.match(new RegExp(`data-timer-started="${T0 + 1000}"`, 'g')) || []).length, 5)

    // Group All: one stack of five, with EVE's count on it.
    w.click({ groupAll: '' })
    assert.deepEqual(w.slots(), [[0, 0]])
    assert.match(w.strip.html, /class="wp-slot__count" aria-label="5 grouped">5</)
    assert.match(w.strip.html, /data-group-all aria-pressed="true"/)
    // Its tray offers Ungroup, which puts the five back where they were.
    w.right_click(0)
    assert.match(w.tray.html, /data-group-split="0"/)
    w.click({ groupSplit: '0' })
    assert.equal(w.tray.html, '')
    assert.equal(w.slots().length, 5)
    assert.equal(w.timers().length, 5)                    // each keeps the reload that was running
    // Ungroup All from a mix: every gun on its own.
    w.click({ groupAll: '' })
    w.click({ groupAll: '' })
    assert.equal(w.slots().length, 5)
    assert.equal(w.sent.length, 0)
})

test("Reload in the menu reloads that group's ammo; with All groups or Shift, every group its own", () => {
    const w = strip_window(view_of({ weapon: BIFROST }))
    // Group 1 on Scourge, the rest on Nova; let that reload run out.
    w.right_click(1)
    w.click_ammo(266, 1)
    w.clock.now = T0 + 60_000
    w.tickers.at(-1)()
    assert.equal(w.timers().length, 0)
    // Reload on group 1: the menu closes and an amber countdown starts on that group alone, still Scourge.
    w.right_click(1)
    assert.match(w.tray.html, /data-ammo-reload="1"/)
    w.click({ ammoReload: '1' })
    assert.equal(w.tray.html, '')
    assert.equal(w.timers().length, 1)
    assert.match(w.strip.html, new RegExp(`class="wp-slot is-reload" data-timer data-timer-started="${T0 + 60_000}"[^>]*data-group="1"[^>]*aria-label="Rocket Launcher II, Scourge Rocket loaded, reloading`))
    // All groups on, then Reload: every group reloads its own ammo (Scourge stays Scourge, Nova stays Nova).
    w.clock.now = T0 + 120_000
    w.right_click(0)
    w.click({ ammoAll: '' })
    w.click({ ammoReload: '0' })
    assert.equal(w.tray.html, '')
    assert.equal((w.strip.html.match(/is-reload/g) || []).length, 5)
    assert.match(w.strip.html, /data-group="1"[^>]*Scourge Rocket loaded, reloading/)
    for (const i of [0, 2, 3, 4]) assert.match(w.strip.html, new RegExp(`data-group="${i}"[^>]*Nova Rage Rocket loaded, reloading`))
    // The toggle is forgotten once used; Shift on Reload does the same once.
    w.clock.now = T0 + 180_000
    w.right_click(3)
    assert.match(w.tray.html, /data-ammo-all aria-pressed="false"/)
    w.fire('click', w.over({ ammoReload: '3' }), { shiftKey: true })
    assert.equal((w.strip.html.match(new RegExp(`data-timer-started="${T0 + 180_000}"`, 'g')) || []).length, 5)
    assert.equal(w.sent.length, 0)                        // nothing leaves the window
})

test("the menu takes the readout's place while it is open; a notice keeps it", () => {
    const w = strip_window(view_of({ weapon: BIFROST }))
    w.right_click(0)
    assert.equal(w.readout.classList.contains('is-notice'), false)
    w.weapon(view_of({ weapon: BIFROST, notice: 'Could not load that fit' }))
    assert.equal(w.readout.classList.contains('is-notice'), true)
    w.weapon(view_of({ weapon: BIFROST }))
    assert.equal(w.readout.classList.contains('is-notice'), false)
    const css = fs.readFileSync(path.join(RENDERER, 'weapon.css'), 'utf8')
    assert.match(css, /\.wp-tray-anchor:not\(:empty\) \+ \.wp-readout:not\(\.is-notice\) \{ display: none; \}/)
    // The page puts the readout right after the menu's anchor, so that rule can find it.
    const html = fs.readFileSync(path.join(RENDERER, 'weapon.html'), 'utf8')
    assert.match(html, /<div class="wp-tray-anchor" id="tray"><\/div>\s*<div class="wp-readout" id="readout"/)
})

test('the ammo menu stays inside the 444-unit window over every high slot, and grows away from the row', () => {
    const css = fs.readFileSync(path.join(RENDERER, 'weapon.css'), 'utf8')
    assert.match(css, /--row: 232;/)
    const tray = /\.wp-tray \{([^}]*)\}/.exec(css)[1]
    assert.match(tray, /bottom: calc\(\(260 - var\(--row\) \+ 25\) \* var\(--u\)\)/)
    assert.match(tray, /flex-direction: column/)
    assert.match(tray, /max-height: calc\(202 \* var\(--u\)\)/)
    assert.match(tray, /overflow-y: auto/)
    const width = Number(/width: calc\((\d+(?:\.\d+)?) \* var\(--u\)\)/.exec(tray)[1])
    assert.equal(width, 212)
    assert.match(css, /body\.is-top \.wp-tray \{ top: calc\(\(var\(--row\) \+ 25\) \* var\(--u\)\); bottom: auto; \}/)
    for (let col = 0; col < 8; col++) {
        const m = new RegExp(`\\.wp-tray\\[data-pop-col="${col}"\\] \\{ (left|right): calc\\((\\d+(?:\\.\\d+)?) \\* var\\(--u\\)\\); \\}`).exec(css)
        assert.ok(m, `col ${col}`)
        const left = m[1] === 'left' ? Number(m[2]) : 444 - Number(m[2]) - width
        assert.ok(left >= 0 && left + width <= 444, `col ${col}: ${left}..${left + width}`)
        // Lined up with its own slot's left edge (1-4) or right edge (5-8).
        if (m[1] === 'left') assert.equal(Number(m[2]), 37.5 + 51 * col)
        else assert.equal(Number(m[2]), 444 - 79.5 - 51 * col)
    }
    // Upward from 4 units above the slots (top at 232 - 21 = 211), and its 202 never pass the window's top.
    const bottom_edge = 260 - (260 - 232 + 25)
    assert.equal(211 - bottom_edge, 4)
    assert.ok(bottom_edge - 202 >= 0)
    // With the HUD at the top: down from 4 below the slots (bottom at 28 + 21 = 49), inside the 260.
    assert.equal(28 + 25 - 49, 4)
    assert.ok(28 + 25 + 202 <= 260)
    // The readout sits just above the row too (below it at the top), never at the far end of the headroom.
    assert.match(css, /\.wp-readout \{[^}]*bottom: calc\(\(260 - var\(--row\) \+ 25\) \* var\(--u\)\)/)
    assert.match(css, /body\.is-top \.wp-readout \{ bottom: auto; top: calc\(\(var\(--row\) \+ 25\) \* var\(--u\)\); \}/)
})

test('drag a gun onto another to group them; a short wobble is still a click', () => {
    const w = strip_window(view_of({ weapon: NAPOC }))
    assert.equal(w.slots().length, 8)
    // While the drag runs the whole rack takes the mouse, so a drop in the gap between slots stays ours.
    const { during, source } = w.drag(0, 3)
    assert.deepEqual(during, { 'data-interactive': '' })
    assert.deepEqual(w.strip.attrs, {})
    assert.equal(source.classes.size, 0)                  // is-dragging is cleared
    // Merged: seven slots, the stack (2) where slot 4 was; the click after the drop started no cycle.
    assert.equal(w.slots().length, 7)
    assert.match(w.strip.html, /class="wp-slot__count" aria-label="2 grouped">2</)
    assert.equal(w.timers().length, 0)
    // Onto the stack: it grows to 3.
    w.drag(6, 2)
    assert.match(w.strip.html, /aria-label="3 grouped">3</)
    assert.equal(w.slots().length, 6)
    // Let go over nothing, or over the slot it started on: no change, and still no cycle.
    w.drag(0, null)
    w.drag(1, 1)
    assert.equal(w.slots().length, 6)
    assert.equal(w.timers().length, 0)
    // Less than 6 px is a click: that group cycles.
    w.drag(4, 5, 4)
    assert.equal(w.slots().length, 6)
    assert.equal(w.timers().length, 1)
    assert.match(w.strip.html, /class="wp-slot is-cycle" data-timer [^>]*data-group="4"/)
    // A right-button press, or a press on the ammo corner, never starts a drag.
    w.fire('pointerdown', w.slot(0), { button: 2 })
    w.fire('pointermove', w.slot(0), { clientX: 300 })
    assert.deepEqual(w.strip.attrs, {})
    w.fire('pointerdown', w.over({ ammoOpen: '0', group: '0' }), { clientX: 0 })
    w.fire('pointermove', w.slot(0), { clientX: 300 })
    assert.deepEqual(w.strip.attrs, {})
    assert.equal(w.sent.length, 0)
})

test('a press on a slot captures the pointer and lets it go on release, cancel or a short click', () => {
    const w = strip_window(view_of({ weapon: NAPOC }))
    const captured = slot => {
        const calls = []
        slot.setPointerCapture = id => calls.push(['set', id])
        slot.releasePointerCapture = id => calls.push(['release', id])
        return calls
    }
    // A drag onto another slot: captured on press, released on the drop.
    let source = w.slot(0)
    let calls = captured(source)
    w.fire('pointerdown', source, { pointerId: 7, clientX: 100, clientY: 50 })
    w.document.point = w.slot(3)
    w.fire('pointermove', source, { pointerId: 7, clientX: 120, clientY: 50 })
    w.fire('pointerup', source, { pointerId: 7, clientX: 120, clientY: 50 })
    w.document.point = null
    assert.deepEqual(calls, [['set', 7], ['release', 7]])
    assert.deepEqual(w.strip.attrs, {})
    // A short click (no drag) still lets it go.
    source = w.slot(1)
    calls = captured(source)
    w.fire('pointerdown', source, { pointerId: 8, clientX: 100, clientY: 50 })
    w.fire('pointerup', source, { pointerId: 8, clientX: 102, clientY: 50 })
    assert.deepEqual(calls, [['set', 8], ['release', 8]])
    // A cancelled drag clears the rack and lets it go.
    source = w.slot(2)
    calls = captured(source)
    w.fire('pointerdown', source, { pointerId: 9, clientX: 100, clientY: 50 })
    w.fire('pointermove', source, { pointerId: 9, clientX: 130, clientY: 50 })
    assert.deepEqual(w.strip.attrs, { 'data-interactive': '' })
    w.fire('pointercancel', source, { pointerId: 9 })
    assert.deepEqual(calls, [['set', 9], ['release', 9]])
    assert.deepEqual(w.strip.attrs, {})
})

test('another fit coming on show mid-drag ends the drag: the rack gives EVE its clicks back', () => {
    for (const next of [view_of({ weapon: BIFROST }), view_of({ weapon: null, fleet: [] }), OFF]) {
        const w = strip_window(view_of({ weapon: NAPOC }))
        const source = w.slot(0)
        const calls = []
        source.setPointerCapture = id => calls.push(['set', id])
        source.releasePointerCapture = id => calls.push(['release', id])
        w.fire('pointerdown', source, { pointerId: 4, clientX: 100, clientY: 50 })
        w.fire('pointermove', source, { pointerId: 4, clientX: 130, clientY: 50 })
        assert.deepEqual(w.strip.attrs, { 'data-interactive': '' })
        w.weapon(next)
        assert.deepEqual(w.strip.attrs, {}, JSON.stringify(next.weapon && next.weapon.key))
        assert.deepEqual(calls, [['set', 4], ['release', 4]])
        // The release then lands on the new fit's slots: no merge there.
        w.document.point = w.slot(1)
        w.fire('pointerup', source, { pointerId: 4, clientX: 130, clientY: 50 })
        w.document.point = null
        assert.doesNotMatch(w.strip.html, /×2|is-dragging|is-drop-target/)
    }
    // The same fit again (a poll) leaves the drag alone.
    const w = strip_window(view_of({ weapon: NAPOC }))
    w.fire('pointerdown', w.slot(0), { pointerId: 5, clientX: 100, clientY: 50 })
    w.fire('pointermove', w.slot(0), { pointerId: 5, clientX: 130, clientY: 50 })
    w.weapon(view_of({ weapon: NAPOC }))
    assert.deepEqual(w.strip.attrs, { 'data-interactive': '' })
})

test('with no fit on show the slot does nothing, and the badge still opens the picker', () => {
    const w = strip_window(view_of({ weapon: null, fleet: [] }))
    assert.equal(w.text(), 'Pick a weapon fit')
    w.click_group(0)
    w.right_click(0)
    w.click_ammo(21918)
    w.drag(0, 1)
    assert.equal(w.timers().length, 0)
    assert.equal(w.tray.html, '')
    assert.equal(w.sent.length, 0)
    w.click_hull()
    assert.deepEqual(w.sent, [['weapon:picker']])
    // The fleet ends, or the pilot signs out: nothing left to draw (the main process hides the window).
    w.weapon(OFF)
    assert.equal(w.strip.html, '')
    assert.equal(w.readout.html, '')
    w.weapon(null)
    assert.equal(w.strip.html, '')
})

test('the readout follows the cursor and goes quiet when it leaves or the window hides', () => {
    const w = strip_window(view_of())
    const strip_html = w.strip.html
    w.right_click(0)
    w.click({})                                           // open and close: the slots are drawn the same
    w.hover('c12765')
    assert.equal(w.text(), 'Tremor · 108 + 43.8 km · Exp/Kin')
    w.hover('fit')
    assert.equal(w.text(), 'Tempest Fleet Issue · 1400mm Howitzer Artillery II')
    w.hover('g0')
    assert.equal(w.text(), 'Phased Plasma · 30 + 43.8 km · Therm/Kin')
    // Only the readout is rewritten: the slots under the cursor stay the same elements.
    assert.equal(w.strip.html, strip_html)
    w.hover(null)
    assert.equal(w.readout.html, '')

    w.hover('fit')
    w.visibility(false)
    w.visibility(true)
    assert.equal(w.readout.html, '')
    w.hover('fit')
    w.handlers['window:blur'][0]()
    assert.equal(w.readout.html, '')
})

test('a poll with nothing new keeps the running sweep; coming back into view sets it from the clock again', () => {
    const w = strip_window(view_of())
    w.click_group(0)
    const [sweep] = w.timers()
    assert.equal(sweep.props['--wp-timer-ms'], '18070ms')
    assert.equal(sweep.props['--wp-timer-delay'], '0ms')

    // Hidden for a moment within the same second: the slot's HTML is the same, so the element stays.
    w.visibility(false)
    w.clock.now = T0 + 50
    w.visibility(true)
    assert.equal(w.timers()[0], sweep)
    assert.equal(sweep.__timed, true)
    assert.equal(sweep.props['--wp-timer-delay'], '-50ms')

    // The same view again while it stays in view leaves the running sweep alone, and so does a tray.
    w.clock.now = T0 + 60
    w.weapon(view_of())
    w.right_click(0)
    assert.equal(w.timers()[0], sweep)
    assert.equal(sweep.props['--wp-timer-delay'], '-50ms')
})

test('a draw reads the clock once: a countdown ends on its last millisecond, never half-way', () => {
    const w = strip_window(view_of())
    w.click_group(0)
    assert.equal(w.tickers.length, 1)

    // The clock moves on between every reading. One millisecond before the end the countdown is still drawn,
    // and it is still running by the same reading.
    w.visibility(false)
    w.clock.now = T0 + 18069
    w.clock.step = 1
    w.visibility(true)
    assert.equal(w.timers().length, 1)
    assert.equal(w.timers()[0].props['--wp-timer-delay'], '-18069ms')
    assert.equal(w.timers()[0].querySelector().textContent, '1s')

    // On the end exactly: the ticker finds it over and the slot is ready again, with nothing left counting.
    w.clock.step = 0
    w.clock.now = T0 + 18070
    w.tickers[0]()
    assert.equal(w.timers().length, 0)
    assert.doesNotMatch(w.strip.html, /is-cycle|data-timer-started/)
    assert.equal(w.readout.html, '')
})

test("nothing the rack draws is styled inline (the window's CSP is style-src 'self')", () => {
    const w = strip_window(view_of({ weapon: NAPOC }))
    const seen = []
    const look = () => seen.push(w.strip.html, w.tray.html, w.readout.html)
    look()
    w.click_group(2); look()
    w.right_click(2); look()
    w.drag(0, 1); look()
    w.click({ groupAll: '' }); look()
    w.right_click(0); look()
    w.hover('fit'); look()
    w.state({ locked: true, eve_window: { ship_ui_top: true } }); look()
    for (const html of seen) assert.doesNotMatch(html, /style=|undefined|NaN/)
    assert.doesNotMatch(picker(view_of({ nudged: true })), /style=/)
})

// ---- weapon_picker.js

test('the picker window: a row sends its fit, the first row sends follow, and an open group survives a redraw', () => {
    const html = fs.readFileSync(path.join(RENDERER, 'weapon_picker.html'), 'utf8')
    // A plain list window with a close button, and no drag handle or pin: it lives and dies with the strip.
    assert.match(html, /data-command="window:close"/)
    assert.doesNotMatch(html, /data-drag-handle|lock:toggle|id="resize"/)

    const p = page('weapon_picker.html')
    const list = p.by_id('list')
    p.weapon(view_of())
    assert.match(list.html, /data-pick="f:30"/)
    p.fire('click', p.over({ pick: 'f:30' }))
    p.fire('click', p.over({ pickFollow: '' }))
    p.fire('click', p.over({ command: 'window:close' }))
    p.fire('click', p.over({}))                           // a heading or a group's summary: nothing to send
    p.fire('click', p.over({ weaponSnap: '' }))           // back onto the high slots
    assert.deepEqual(p.sent, [['weapon:pick', 'f:30'], ['weapon:pick', null], ['window:close'], ['weapon:snap']])

    // The same list again is not rewritten (a group the FC opened stays open); a changed one is.
    list.html = 'opened by hand'
    p.weapon(view_of())
    assert.equal(list.html, 'opened by hand')
    p.weapon(view_of({ follow: false }))
    assert.match(list.html, /data-pick="f:1" aria-pressed="true"/)
})

test('the picker says why it lists no fleet fit', () => {
    const empty = fleet_state => picker(view_of({ weapon: null, fleet: [], fleet_state }))
    assert.match(empty('ready'), /No fit in this fleet has a weapon\./)
    assert.match(empty('loading'), /Loading this fleet&#39;s fits…/)
    assert.match(empty('failed'), /Could not load this fleet&#39;s fits\. Trying again soon\./)
    assert.doesNotMatch(empty('failed'), /No fit in this fleet/)
})
