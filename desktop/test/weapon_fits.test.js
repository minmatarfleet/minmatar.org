// Which fit the FC Weapon Timer shows (weapon_fits.js): the pick, the fleet's doctrine, a catalog fit; the catalog
// reads; and where the picker opens.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { WeaponFits, picker_bounds, PICKER_SIZE, CATALOG_MS } = require('../src/main/weapon_fits')
const { ApiError } = require('../src/main/api')

// Real type ids and all-V stats (the backend's extract_primary_weapon on each hull).
const PHASED_PLASMA = { type_id: 21918, name: 'Republic Fleet Phased Plasma L', optimal_km: 30, falloff_km: 43.8, damage_types: ['thermal', 'kinetic'] }
const ARTILLERY = { type_id: 2961, name: '1400mm Howitzer Artillery II', cycle_s: 18.07, charges: [PHASED_PLASMA] }
const AUTOCANNON = { type_id: 2913, name: '425mm AutoCannon II', cycle_s: 3.93, charges: [{ type_id: 12777, name: 'Hail M', optimal_km: 1.5, falloff_km: 15.2, damage_types: ['explosive', 'kinetic'] }] }
const MAELSTROM_ARTILLERY = { ...ARTILLERY, cycle_s: 28.92 }
const MAELSTROM_AUTOCANNON = { type_id: 2929, name: '800mm Repeating Cannon II', cycle_s: 5.67, charges: [{ type_id: 12779, name: 'Hail L', optimal_km: 3, falloff_km: 19.4, damage_types: ['explosive', 'kinetic'] }] }
const gun = (key, ship_type_id, ship_name, weapon = ARTILLERY, role = 'primary') => ({ key, ship_name, ship_type_id, role, reload_s: 10, ...weapon })
const TFI = gun('f:1', 17732, 'Tempest Fleet Issue')
const SLEIPNIR = gun('f:2', 22444, 'Sleipnir', AUTOCANNON, 'support')
const OWN = gun('m:9', 24694, "FC's own Maelstrom", MAELSTROM_ARTILLERY)
const row = (id, ship_type_id, name, ship_group = 'Battleship', [weapon_type_id, weapon_name] = [2961, '1400mm Howitzer Artillery II']) => ({
    key: `f:${id}`, fitting_id: id, name, ship_type_id, ship_name: name, ship_group, weapon_type_id, weapon_name,
})
const CATALOG = [
    row(30, 24694, '[FL33T] Maelstrom'),
    row(31, 24694, '[FL33T] Maelstrom Autocannon', 'Battleship', [2929, '800mm Repeating Cannon II']),
    row(1, 17732, '[FL33T] Tempest Fleet Issue'),
    row(50, 587, '[FL33T] Rifter', 'Frigate', [2889, '200mm AutoCannon II']),
]
const MONITOR = 45534
const fleet_of = ({ weapons = [TFI, SLEIPNIR], ship = null, id = 7 } = {}) => ({
    mode: 'fc', fleet: { id }, weapons, you: ship ? { character_id: 5000, ship_type_id: ship } : null,
})

// The API: the catalog, and one weapon per catalog fitting. Promises settle on tick().
function setup({ catalog = CATALOG, details = {}, fail = {} } = {}) {
    const calls = { catalog: 0, detail: [] }
    const clock = { now: 1_000_000 }
    const state = { catalog, details: { 30: gun('f:30', 24694, 'Maelstrom', MAELSTROM_ARTILLERY, ''), 31: gun('f:31', 24694, 'Maelstrom', MAELSTROM_AUTOCANNON, ''), ...details }, fail }
    const fits = new WeaponFits({
        api: {
            async weapon_fittings() {
                calls.catalog += 1
                if (state.fail.catalog) throw state.fail.catalog
                return { body: { fittings: state.catalog }, changed: true }
            },
            async weapon_fitting(id) {
                calls.detail.push(id)
                if (state.fail[id]) throw state.fail[id]
                if (!(id in state.details)) throw new ApiError(404, 'gone')
                return { body: state.details[id], changed: true }
            },
        },
        now: () => clock.now,
        timers: { setTimeout: (fn) => { state.notice_timer = fn; return 1 }, clearTimeout() {} },
    })
    const views = []
    let unauthorized = 0
    fits.on('change', v => views.push(v))
    fits.on('unauthorized', () => { unauthorized += 1 })
    const tick = async () => { for (let i = 0; i < 6; i++) await Promise.resolve() }
    return { fits, calls, clock, state, views, tick, last: () => views.at(-1), unauthorized: () => unauthorized }
}

// The timer's window is open and the pilot is the FC of a live fleet.
async function up(options = {}, fleet = fleet_of()) {
    const s = setup(options)
    s.fits.set_active(true)
    s.fits.set_fleet(fleet)
    await s.tick()
    return s
}

test('nothing is shown or read until the pilot is the FC of a live fleet with the timer open', async () => {
    const s = setup()
    assert.deepEqual(s.fits.view(), { active: false, weapon: null, selected: null, follow: true, source: null, loading: false, fleet_fits: [], catalog: [], notice: null, nudged: false })
    // The window is open, but there is no fleet to FC.
    s.fits.set_active(true)
    s.fits.set_fleet(null)
    await s.tick()
    assert.equal(s.calls.catalog, 0)
    assert.equal(s.last().active, false)
    // A fleet, but the timer's window is off: the fleet's own fits are known, the catalog is not read.
    s.fits.set_active(false)
    s.fits.set_fleet(fleet_of())
    await s.tick()
    assert.equal(s.calls.catalog, 0)
    assert.equal(s.last().active, true)
    assert.deepEqual(s.last().catalog, [])
    // Both: one read of the catalog.
    s.fits.set_active(true)
    await s.tick()
    assert.equal(s.calls.catalog, 1)
    assert.deepEqual(s.last().catalog, CATALOG)
})

test('following fleet doctrine: the mainline, whatever the FC flies that is not a mainline hull', async () => {
    const s = await up()
    // Not in the member list yet: the fleet's first weapon fit.
    assert.deepEqual([s.last().selected, s.last().source, s.last().follow], ['f:1', 'mainline', true])
    assert.equal(s.last().weapon, TFI)
    assert.deepEqual(s.last().fleet_fits, [
        { key: 'f:1', ship_name: 'Tempest Fleet Issue', ship_type_id: 17732, name: '1400mm Howitzer Artillery II' },
        { key: 'f:2', ship_name: 'Sleipnir', ship_type_id: 22444, name: '425mm AutoCannon II' },
    ])
    // A Monitor (no guns), an off-doctrine Maelstrom (one the catalog has fittings for), and the fleet's
    // own support Sleipnir: still the mainline, and no catalog fitting is ever read.
    for (const ship of [MONITOR, 24694, 22444]) {
        s.fits.set_fleet(fleet_of({ ship }))
        await s.tick()
        assert.deepEqual([s.last().selected, s.last().source, s.last().weapon], ['f:1', 'mainline', TFI], String(ship))
    }
    assert.deepEqual(s.calls.detail, [])
    // Out of the member list for a moment is not a change of ship.
    s.fits.set_fleet(fleet_of({ ship: null }))
    assert.equal(s.fits.view().selected, 'f:1')
    assert.equal(s.fits.hull, 22444)
})

test("following fleet doctrine: in one of the fleet's mainline hulls, that hull's fit", async () => {
    // Two mainline fits: the FC in the second one's hull sees it.
    const SLEIPNIR_PRIMARY = { ...SLEIPNIR, role: 'primary' }
    const s = await up({}, fleet_of({ weapons: [SLEIPNIR_PRIMARY, TFI], ship: 17732 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:1', 'ship'])
    assert.equal(s.last().weapon, TFI)
    // In the first mainline's hull: that one.
    s.fits.set_fleet(fleet_of({ weapons: [SLEIPNIR_PRIMARY, TFI], ship: 22444 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:2', 'ship'])
    // Two fits on one mainline hull: the first listed.
    const alt = { ...TFI, key: 'f:3' }
    s.fits.set_fleet(fleet_of({ weapons: [SLEIPNIR, TFI, alt], ship: 17732 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:1', 'ship'])
    // A support fit on that hull is not the mainline: the fleet's first weapon fit shows instead.
    s.fits.set_fleet(fleet_of({ weapons: [TFI, SLEIPNIR], ship: 22444 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:1', 'mainline'])
    // The fleet's own fit (role from the fleet window) for the FC's hull only counts when it is mainline.
    s.fits.set_fleet(fleet_of({ weapons: [TFI, { ...OWN, role: 'support' }], ship: 24694 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:1', 'mainline'])
    s.fits.set_fleet(fleet_of({ weapons: [TFI, OWN], ship: 24694 }))
    assert.deepEqual([s.last().selected, s.last().source], ['m:9', 'ship'])
    await s.tick()
    assert.deepEqual(s.calls.detail, [])
})

test("following, in a fleet with no weapon fit: the first catalog fitting for the FC's hull", async () => {
    const s = await up({}, fleet_of({ weapons: [], ship: 24694 }))
    assert.deepEqual(s.calls.detail, [30])                  // the first Maelstrom by name, read once
    assert.deepEqual([s.last().selected, s.last().source, s.last().follow, s.last().loading], ['f:30', 'ship', true, false])
    assert.equal(s.last().weapon.name, '1400mm Howitzer Artillery II')
    // Later polls read nothing more.
    s.fits.set_fleet(fleet_of({ weapons: [], ship: 24694 }))
    await s.tick()
    assert.deepEqual(s.calls.detail, [30])
    // The fleet gets a doctrine: its mainline takes over from the catalog's Maelstrom.
    s.fits.set_fleet(fleet_of({ ship: 24694 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:1', 'mainline'])
})

test('following, in a fleet with no weapon fit: loading while the catalog fitting is read', async () => {
    const s = setup()
    s.fits.set_active(true)
    await s.tick()                                         // no fleet yet: nothing read
    s.fits.set_fleet(fleet_of({ weapons: [] }))
    await s.tick()                                         // the catalog is in
    s.fits.set_fleet(fleet_of({ weapons: [], ship: 24694 }))
    assert.deepEqual([s.fits.view().weapon, s.fits.view().source, s.fits.view().loading], [null, null, true])
    await s.tick()
    assert.deepEqual([s.last().selected, s.last().loading], ['f:30', false])
})

test('a fleet with no doctrine: nothing on show until a fit is picked, or the FC flies a catalog hull', async () => {
    const s = await up({}, fleet_of({ weapons: [] }))
    assert.deepEqual([s.last().active, s.last().weapon, s.last().source, s.last().loading], [true, null, null, false])
    assert.deepEqual(s.last().fleet_fits, [])
    assert.equal(s.last().catalog.length, 4)
    // Two clicks: the badge (main.js), then the fitting.
    s.fits.pick('f:30')
    assert.deepEqual([s.last().weapon, s.last().loading, s.last().follow], [null, true, false])
    await s.tick()
    assert.deepEqual([s.last().selected, s.last().source, s.last().loading], ['f:30', 'pick', false])
    // Without a pick, in a Maelstrom: the catalog's Maelstrom by itself.
    const t = await up({}, fleet_of({ weapons: [], ship: 24694 }))
    assert.deepEqual([t.last().selected, t.last().source, t.last().follow], ['f:30', 'ship', true])
    // An older backend sends no weapons at all.
    const old = fleet_of()
    delete old.weapons
    const u = await up({}, old)
    assert.deepEqual([u.last().active, u.last().weapon], [true, null])
})

test('a pick holds through polls, another ship and another fleet, until Follow is chosen again', async () => {
    const s = await up({}, fleet_of({ ship: 17732 }))
    assert.deepEqual([s.last().selected, s.last().source], ['f:1', 'ship'])
    // One of the fleet's fits.
    s.fits.pick('f:2')
    assert.deepEqual([s.last().selected, s.last().source, s.last().follow], ['f:2', 'pick', false])
    assert.deepEqual(s.calls.detail, [])                    // the fleet already carries its weapon
    // A catalog fitting.
    s.fits.pick('f:31')
    await s.tick()
    assert.deepEqual([s.last().selected, s.last().weapon.name], ['f:31', '800mm Repeating Cannon II'])
    const picked = s.last()
    // Polls, a reship into a doctrine ship, and a whole new fleet: the pick stays.
    s.fits.set_fleet(fleet_of({ ship: 17732 }))
    s.fits.set_fleet(fleet_of({ ship: 22444 }))
    assert.equal(s.last(), picked)
    s.fits.set_fleet(null)
    assert.equal(s.last().active, false)
    assert.equal(s.last().follow, false)
    s.fits.set_fleet(fleet_of({ id: 8, weapons: [], ship: 22444 }))
    assert.deepEqual([s.last().selected, s.last().source, s.last().follow], ['f:31', 'pick', false])
    assert.deepEqual(s.calls.detail, [31])
    // Follow fleet doctrine.
    s.fits.set_fleet(fleet_of({ ship: 22444 }))
    s.fits.pick(null)
    assert.deepEqual([s.last().selected, s.last().source, s.last().follow], ['f:1', 'mainline', true])
})

test('only a fit the picker is showing can be picked', async () => {
    const s = await up()
    for (const key of ['f:999', 'm:1', 'x', '', undefined, 30, {}]) s.fits.pick(key)
    assert.equal(s.last().follow, true)
    assert.deepEqual(s.calls.detail, [])
    // Before the catalog has been read, only the fleet's fits are on offer.
    const early = setup()
    early.fits.set_fleet(fleet_of())
    early.fits.pick('f:30')
    assert.equal(early.fits.view().follow, true)
    early.fits.pick('f:2')
    assert.equal(early.fits.view().selected, 'f:2')
})

test('a picked fleet fit that leaves the fleet goes back to following', async () => {
    const s = await up({}, fleet_of({ weapons: [TFI, OWN] }))
    s.fits.pick('m:9')
    assert.equal(s.last().selected, 'm:9')
    s.fits.set_fleet(fleet_of({ weapons: [TFI] }))
    assert.deepEqual([s.last().selected, s.last().source, s.last().follow], ['f:1', 'mainline', true])
})

test('a picked fitting that has no weapon after all, or would not load, says so and follows again', async () => {
    // Listed, but gone by the time it is read (404).
    const s = await up({ catalog: [...CATALOG, row(77, 1, '[FL33T] Deleted')] })
    s.fits.pick('f:77')
    assert.equal(s.fits.view().loading, true)
    await s.tick()
    assert.deepEqual([s.last().selected, s.last().follow, s.last().notice], ['f:1', true, 'That fit has no weapon'])
    s.state.notice_timer()
    assert.equal(s.last().notice, null)
    // It is not asked for again.
    s.fits.pick('f:77')
    await s.tick()
    assert.deepEqual(s.calls.detail, [77])
    assert.equal(s.last().follow, true)

    // The API is down: the same, and it can be tried again in a minute.
    const t = await up({ fail: { 30: new Error('offline') } })
    t.fits.pick('f:30')
    await t.tick()
    assert.deepEqual([t.last().selected, t.last().follow, t.last().notice], ['f:1', true, 'Could not load that fit'])
    t.state.fail = {}
    t.fits.pick('f:30')
    await t.tick()
    assert.deepEqual(t.calls.detail, [30])                  // too soon: not asked again yet
    assert.equal(t.last().follow, true)
    t.clock.now += 60_000
    t.fits.pick('f:30')
    await t.tick()
    assert.deepEqual([t.calls.detail, t.last().selected], [[30, 30], 'f:30'])

    // A body that is not a weapon (no ammo) counts as none.
    const u = await up({ details: { 30: { ...gun('f:30', 24694, 'Maelstrom', MAELSTROM_ARTILLERY, ''), charges: [] } } })
    u.fits.pick('f:30')
    await u.tick()
    assert.deepEqual([u.last().selected, u.last().follow], ['f:1', true])
})

test('the catalog is read at most every ten minutes, and an older backend without one still works', async () => {
    const s = await up()
    for (let i = 0; i < 5; i++) s.fits.set_fleet(fleet_of())   // 30 s polls
    await s.tick()
    assert.equal(s.calls.catalog, 1)
    s.clock.now += CATALOG_MS
    s.state.catalog = [CATALOG[0]]
    s.fits.set_fleet(fleet_of())
    await s.tick()
    assert.equal(s.calls.catalog, 2)
    assert.deepEqual(s.last().catalog, [CATALOG[0]])
    // Rows the picker could not use are left out.
    s.clock.now += CATALOG_MS
    s.state.catalog = [CATALOG[0], null, { key: 'm:3', ship_type_id: 1 }, { key: 'f:4' }, { ...CATALOG[1] }]
    s.fits.set_fleet(fleet_of())
    await s.tick()
    assert.deepEqual(s.last().catalog.map(r => r.key), ['f:30', 'f:31'])

    // No such endpoint (404), or the API is down: the fleet's own fits show, and it is not asked every poll.
    for (const error of [new ApiError(404, 'no route'), new Error('offline')]) {
        const old = await up({ fail: { catalog: error } })
        assert.deepEqual([old.last().selected, old.last().catalog], ['f:1', []])
        old.fits.set_fleet(fleet_of({ ship: 17732 }))
        await old.tick()
        assert.equal(old.calls.catalog, 1)
        assert.deepEqual([old.last().selected, old.last().source], ['f:1', 'ship'])
    }
})

test('a dead session signs the pilot out; signing out forgets the pick and ignores reads still in flight', async () => {
    const dead = await up({ fail: { catalog: new ApiError(401, 'expired') } })
    assert.equal(dead.unauthorized(), 1)
    const s = await up({ fail: { 30: new ApiError(401, 'expired') } })
    s.fits.pick('f:30')
    await s.tick()
    assert.equal(s.unauthorized(), 1)

    const t = await up()
    t.fits.pick('f:30')                                     // its weapon is still being read
    t.fits.reset()
    await t.tick()
    assert.deepEqual(t.fits.view(), { active: false, weapon: null, selected: null, follow: true, source: null, loading: false, fleet_fits: [], catalog: [], notice: null, nudged: false })
    // The next pilot starts clean: following, with the catalog read again for them.
    t.fits.set_active(true)
    t.fits.set_fleet(fleet_of())
    await t.tick()
    assert.deepEqual([t.last().selected, t.last().follow, t.calls.catalog], ['f:1', true, 2])
})

test('a change is only announced when something the windows draw changed', async () => {
    const s = await up()
    const count = s.views.length
    s.fits.set_fleet(fleet_of())
    s.fits.set_active(true)
    s.fits.pick(null)
    await s.tick()
    assert.equal(s.views.length, count)
    s.fits.pick('f:2')
    assert.equal(s.views.length, count + 1)
})

test('the picker opens above the strip, below it near the top of the screen, and always on the screen', () => {
    const area = { x: 0, y: 0, width: 1920, height: 1040 }
    const strip = { x: 800, y: 764, width: 320, height: 56 }
    // Above, with a small gap, lined up with the strip's left edge.
    assert.deepEqual(picker_bounds(strip, area), { x: 800, y: 764 - 6 - 360, width: 320, height: 360 })
    assert.deepEqual(PICKER_SIZE, { width: 320, height: 360 })
    // No room above: below.
    assert.deepEqual(picker_bounds({ ...strip, y: 100 }, area), { x: 800, y: 100 + 56 + 6, width: 320, height: 360 })
    assert.equal(picker_bounds({ ...strip, y: 366 }, area).y, 0)           // it just fits above
    assert.equal(picker_bounds({ ...strip, y: 365 }, area).y, 365 + 62)
    // Near the right edge, or off the left: pulled back in.
    assert.equal(picker_bounds({ ...strip, x: 1800 }, area).x, 1600)
    assert.equal(picker_bounds({ ...strip, x: -50 }, area).x, 0)
    // A second monitor to the left, with its own origin.
    const left = { x: -1280, y: 200, width: 1280, height: 720 }
    assert.deepEqual(picker_bounds({ x: -1000, y: 300, width: 320, height: 56 }, left), { x: -1000, y: 362, width: 320, height: 360 })
    // Every corner of a screen too small for it: all of the picker stays on that screen.
    const small = { x: 0, y: 0, width: 640, height: 300 }
    for (const x of [-100, 0, 300, 900]) {
        for (const y of [-100, 0, 150, 280, 900]) {
            const at = picker_bounds({ x, y, width: 320, height: 56 }, small)
            assert.ok(at.x >= 0 && at.x + at.width <= 640, `x ${x},${y}`)
            assert.ok(at.y >= 0 && at.y + at.height <= 300, `y ${x},${y}`)
        }
    }
})
