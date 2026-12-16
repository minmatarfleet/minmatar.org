// Boots main.js against a stand-in Electron and a stand-in EVE helper, signed in from a stored session,
// and drives what has no page of its own: the tray menu, About, Sneak and windows closed to the tray.
const { test, before } = require('node:test')
const assert = require('node:assert/strict')
const { EventEmitter } = require('events')
const fs = require('fs')
const os = require('os')
const path = require('path')

// main.js starts intervals (reminders, polling) that would keep this test process alive; the test's own
// waits keep a real timer.
const wait = global.setTimeout
for (const name of ['setTimeout', 'setInterval']) {
    const original = global[name]
    global[name] = (...args) => { const handle = original(...args); if (handle && handle.unref) handle.unref(); return handle }
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mf-main-'))
const handlers = new Map()
const dialogs = []
const opened_urls = []
let tray = null
const windows = []

class FakeWebContents extends EventEmitter {
    constructor(owner) { super(); this.owner = owner; this.sent = [] }
    send(channel, value) { this.sent.push([channel, value]) }
    isLoading() { return false }
    setWindowOpenHandler() {}
}

class FakeWindow extends EventEmitter {
    constructor(options) {
        super()
        this.options = options
        this.bounds = { x: options.x || 0, y: options.y || 0, width: options.width || 100, height: options.height || 100 }
        this.visible = false
        this.destroyed = false
        this.focusable = options.focusable !== false
        this.webContents = new FakeWebContents(this)
        windows.push(this)
    }
    static fromWebContents(contents) { return contents.owner }
    loadFile(file) { this.page = path.basename(file); setImmediate(() => { this.emit('ready-to-show'); this.webContents.emit('did-finish-load') }) }
    show() { this.visible = true }
    showInactive() { this.visible = true }
    hide() { this.visible = false }
    isVisible() { return this.visible }
    isDestroyed() { return this.destroyed }
    getBounds() { return { ...this.bounds } }
    // Like Electron on Windows: never smaller than the window's minimum size.
    setBounds(bounds) {
        const next = { ...this.bounds, ...bounds }
        this.bounds = { ...next, width: Math.max(next.width, this.options.minWidth || 0), height: Math.max(next.height, this.options.minHeight || 0) }
    }
    setIgnoreMouseEvents() {}
    setAlwaysOnTop() {}
    moveTop() {}
    minimize() {}
    focus() {}
    isFocusable() { return this.focusable }
    setFocusable(on) { this.focusable = on }
    getNativeWindowHandle() { return Buffer.alloc(8) }
    close() {
        const event = { prevented: false, preventDefault() { this.prevented = true } }
        this.emit('close', event)
        if (!event.prevented) this.destroy()
    }
    destroy() { if (this.destroyed) return; this.destroyed = true; this.visible = false; this.emit('closed') }
}

const app = new EventEmitter()
Object.assign(app, {
    requestSingleInstanceLock: () => true, exit() {}, quit() {}, getVersion: () => '9.9.9', isPackaged: false,
    whenReady: () => Promise.resolve(), setAppUserModelId() {},
    getPath: name => path.join(tmp, name), getAppMetrics: () => [{ pid: process.pid }],
})

const display = { workArea: { x: 0, y: 0, width: 1920, height: 1040 } }
// The monitors screenToDipRect and dipToScreenRect convert on: the primary at 100%, and a 2880x1620 one to its
// right at 150% (1920x1080 DIPs). A window converts on the monitor it is on, a rect alone (null) on its own.
const MONITORS = [
    { physical: { x: 0, y: 0, width: 1920, height: 1080 }, dip: { x: 0, y: 0 }, scale: 1 },
    { physical: { x: 1920, y: 0, width: 2880, height: 1620 }, dip: { x: 1920, y: 0 }, scale: 1.5 },
]
const monitor_at = (x, area) => MONITORS.find(m => x >= m[area].x && x < m[area].x + (area === 'dip' ? m.physical.width / m.scale : m.physical.width)) || MONITORS[0]
const centre = r => r.x + r.width / 2
const to_dip = (win, r) => {
    const m = win ? monitor_at(centre(win.getBounds()), 'dip') : monitor_at(centre(r), 'physical')
    return { x: m.dip.x + (r.x - m.physical.x) / m.scale, y: m.dip.y + (r.y - m.physical.y) / m.scale, width: r.width / m.scale, height: r.height / m.scale }
}
const to_screen = (win, r) => {
    const m = monitor_at(centre(win ? win.getBounds() : r), 'dip')
    return { x: m.physical.x + (r.x - m.dip.x) * m.scale, y: m.physical.y + (r.y - m.dip.y) * m.scale, width: r.width * m.scale, height: r.height * m.scale }
}
const electron = {
    app,
    BrowserWindow: FakeWindow,
    ipcMain: { on: (channel, fn) => handlers.set(channel, fn) },
    shell: { openExternal: url => opened_urls.push(url) },
    safeStorage: { isEncryptionAvailable: () => true, encryptString: s => Buffer.from(s), decryptString: b => b.toString() },
    screen: {
        getPrimaryDisplay: () => display, getAllDisplays: () => [display], getDisplayNearestPoint: () => display,
        getCursorScreenPoint: () => ({ x: 0, y: 0 }), screenToDipRect: to_dip, dipToScreenRect: to_screen,
    },
    Tray: class extends EventEmitter {
        constructor() { super(); tray = this }
        setToolTip(text) { this.tooltip = text }
        setContextMenu(menu) { this.menu = menu }
    },
    Menu: { buildFromTemplate: template => template },
    nativeImage: { createFromPath: () => ({}) },
    clipboard: { readText: () => '', writeText() {} },
    Notification: { isSupported: () => false },
    dialog: { showMessageBox: options => { dialogs.push(options); return Promise.resolve({ response: 0 }) } },
}

// The EVE helper: ready, with one logged-in client in front. It records the windows it puts glass on, and
// those it only takes the native caption off (no glass).
let fake_eve = null
const glassed = new Set()
const framed = new Set()
class FakeEveClients extends EventEmitter {
    constructor() {
        super()
        fake_eve = this
        this.supported = true
        this.ready = false
        this.failed = false
        this.clients = [{ hwnd: '11', title: 'EVE - Kesra Lund', x: 0, y: 0, w: 1920, h: 1080, min: false }]
        this.foreground = { client: true, hwnd: '11', pid: 4242, title: 'EVE - Kesra Lund', proc: 'exefile', cls: '' }
    }
    get eve_running() { return this.clients.length > 0 }
    start() { setImmediate(() => { this.ready = true; this.emit('ready') }) }
    stop() {}
    apply_glass(win) { glassed.add(win) }
    apply_no_glass(win) { framed.add(win) }
    watch_buttons() {}
    stack() {}
}

// The API: who you are, your saved settings, the fleet you are in (none until a test sets one), and empty
// lists for the rest.
let current_fleet = null
let current_calls = 0
let catalog_calls = 0
let weapons_calls = 0
const contract = name => JSON.parse(fs.readFileSync(path.join(__dirname, 'contracts', `${name}.json`), 'utf8'))
const WEAPON_FITTINGS = contract('weapon_fittings')
const WEAPON_FITTING = contract('weapon_fitting')
// The FC Weapon Timer's own read of the fleet's weapons: the fleet's fits with a weapon, none for a fleet
// whose window lists no ships.
const FC_WEAPONS = contract('fleet_window_weapons').weapons

global.fetch = async url => {
    const path_only = new URL(url).pathname
    const body = path_only === '/api/users/me'
        ? { user_id: 7, username: 'kesra', eve_character_profile: { character_id: 90000001, character_name: 'Kesra Lund' }, discord_user_profile: null }
        : path_only === '/api/users/me/desktop-settings' ? { values: {} }
        : path_only.startsWith('/api/fleets/v3') ? []
        : path_only === '/api/fleets/window/current' ? (current_calls++, { window: current_fleet })
        : /^\/api\/fleets\/\d+\/window\/weapons$/.test(path_only) ? (weapons_calls++, { weapons: current_fleet && current_fleet.ships && current_fleet.ships.length ? FC_WEAPONS : [] })
        : path_only === '/api/fleets/window/weapon-fittings' ? (catalog_calls++, WEAPON_FITTINGS)
        : path_only === `/api/fleets/window/weapon-fittings/${WEAPON_FITTING.key.slice(2)}` ? WEAPON_FITTING
        : {}
    return { ok: true, status: 200, headers: { get: () => null }, json: async () => body }
}

// EVE's own UI settings (eve_settings.js), which main.js reads on Windows: a test emits 'change'.
let fake_eve_window = null
class FakeEveWindowSettings extends EventEmitter {
    constructor() { super(); fake_eve_window = this }
    start() { return this }
    stop() {}
    set_character() {}
}

const flush = () => new Promise(resolve => wait(resolve, 150))
const by_page = page => windows.filter(w => w.page === page && !w.destroyed)
const item = (label, menu = tray.menu) => menu.find(i => typeof i.label === 'string' && i.label.startsWith(label))
const send = (channel, win, value) => handlers.get(channel)({ sender: win.webContents }, value)
const last_state = win => win.webContents.sent.filter(([c]) => c === 'state').at(-1)[1]

before(async () => {
    process.argv.push(`--logs=${path.join(tmp, 'logs')}`)
    // A stored session, so start-up signs straight in.
    fs.mkdirSync(path.join(tmp, 'userData'), { recursive: true })
    fs.writeFileSync(path.join(tmp, 'userData', 'session.bin'), 'header.e30.sig')
    const inject = (id, exports) => { require.cache[id] = { id, filename: id, loaded: true, exports } }
    inject(require.resolve('electron'), electron)
    inject(require.resolve('../src/main/eve_clients'), { EveClients: FakeEveClients })
    inject(require.resolve('../src/main/eve_settings'), { ...require('../src/main/eve_settings'), EveWindowSettings: FakeEveWindowSettings })
    // main.js reads EVE's settings files on Windows only: be Windows while it starts.
    const platform = Object.getOwnPropertyDescriptor(process, 'platform')
    Object.defineProperty(process, 'platform', { ...platform, value: 'win32' })
    process.env.LOCALAPPDATA = path.join(tmp, 'LocalAppData')
    try {
        require('../src/main/main')
        await flush()
    } finally {
        Object.defineProperty(process, 'platform', platform)
    }
    assert.ok(fake_eve_window, 'main.js follows EVE\'s UI settings')
})

test('signed in from the stored session: the Fleets window opens and the tray names the pilot', () => {
    assert.equal(by_page('fleets.html').length, 1)
    assert.match(tray.tooltip, /Kesra Lund/)
    assert.equal(item('Sign out').label, 'Sign out (Kesra Lund)')
})

test('tray About shows the version and the CCP notice', async () => {
    item('About').click()
    assert.equal(dialogs.length, 1)
    assert.equal(dialogs[0].message, 'Minmatar Fleet v9.9.9')
    assert.match(dialogs[0].detail, /© CCP hf\. All rights reserved/)
})

test('tray Windows turns windows on and off, like Settings', async () => {
    const submenu = item('Windows').submenu
    assert.deepEqual(submenu.map(i => [i.label, i.checked]), [['Fleets', true], ['Campaigns', false], ['Intel', false], ['FC Weapon Timer', false]])
    submenu[1].click({ checked: true })
    await flush()
    assert.equal(by_page('campaigns.html').length, 1)
    assert.equal(item('Windows').submenu[1].checked, true)
    item('Windows').submenu[1].click({ checked: false })
    await flush()
    assert.equal(by_page('campaigns.html').length, 0)
})

test('a window closed with × is marked hidden in Settings, and Show brings it back', async () => {
    const fleets = by_page('fleets.html')[0]
    fleets.close()
    await flush()
    assert.equal(fleets.destroyed, false)                     // hidden to the tray, not destroyed
    assert.equal(last_state(fleets).windows.find(w => w.id === 'fleets').hidden, true)
    send('window:set-enabled', fleets, { id: 'fleets', enabled: true })   // Settings' Show button
    await flush()
    assert.equal(fleets.visible, true)
    assert.equal(last_state(fleets).windows.find(w => w.id === 'fleets').hidden, false)
})

test('Sneak opens Settings and a second click on him closes it; the gear only ever opens it', async () => {
    const sneak = by_page('mascot.html')[0]
    assert.ok(sneak, 'Sneak is up on the logged-in client')
    send('settings:open', sneak)
    await flush()
    assert.equal(by_page('settings.html').length, 1)
    send('settings:open', sneak)
    await flush()
    assert.equal(by_page('settings.html').length, 0)

    const fleets = by_page('fleets.html')[0]
    send('settings:open', fleets)
    await flush()
    send('settings:open', fleets)
    await flush()
    assert.equal(by_page('settings.html').length, 1)
})

// ---- the FC Weapon Timer (fc_weapon): a window that is only on screen while it has something to show

const FC_FLEET = JSON.parse(fs.readFileSync(path.join(__dirname, 'contracts', 'fleet_window_fc.json'), 'utf8'))
const last_fleet = win => win.webContents.sent.filter(([c]) => c === 'fleet').at(-1)[1]
// A window that goes fades out first (a short delay, then the fade), so wait past both.
const settle = async () => { await flush(); await flush() }
const refresh = async () => { item('Refresh').click(); await settle() }

// The rack over EVE's high slots (ship_hud.js) on the 1920x1080 client at UI scale 1, centred: 46 units
// right of the capacitor centre, its row 197 up from the bottom.
const RACK = { x: 960 + 46, y: 1080 - 197 - 232, width: 444, height: 260 }

test('the FC Weapon Timer is off by default, and opens right above the high slots of the client in front', async () => {
    assert.equal(by_page('weapon.html').length, 0)
    send('window:set-enabled', by_page('fleets.html')[0], { id: 'fc_weapon', enabled: true })   // the switch in the Fleets window
    await settle()
    const [timer] = by_page('weapon.html')
    assert.ok(timer)
    assert.equal(item('Windows').submenu[3].checked, true)
    assert.deepEqual(timer.getBounds(), RACK)
    // Small enough for the smallest rack (UI scale and monitor DPI): Windows never stretches it.
    assert.deepEqual([timer.options.minWidth, timer.options.minHeight], [64, 32])
    // Clear of where the Fleets window opens.
    assert.ok(by_page('fleets.html')[0].getBounds().y + 520 < timer.getBounds().y)
    // No glass on the rack (it draws its own see-through slots); every other window keeps it.
    assert.equal(glassed.has(timer), false)
    assert.equal(glassed.has(by_page('fleets.html')[0]), true)
    // ...but it still loses the native caption Windows would paint over it; the glassed windows get theirs
    // off with the glass, and Sneak is left alone.
    assert.equal(framed.has(timer), true)
    assert.equal(framed.has(by_page('fleets.html')[0]), false)
})

const last_weapon = win => win.webContents.sent.filter(([c]) => c === 'weapon').at(-1)[1]

test('the FC Weapon Timer stays off screen until you FC a live fleet, with or without a doctrine weapon', async () => {
    const [timer] = by_page('weapon.html')
    const fleets = by_page('fleets.html')[0]
    // Not in a fleet: the window is on, but there is nothing to show, and the fittings catalog is not read.
    assert.equal(timer.visible, false)
    assert.equal(fleets.visible, true)
    assert.equal(last_state(fleets).windows.find(w => w.id === 'fc_weapon').enabled, true)
    assert.equal(last_weapon(timer).active, false)
    assert.equal(catalog_calls, 0)

    // You are the FC of a live fleet with guns: the timer comes up on the mainline's weapon, with the
    // fleet's fits and the catalog for its picker.
    current_fleet = FC_FLEET
    await refresh()
    assert.equal(timer.visible, true)
    assert.equal(last_fleet(fleets).focus.kind, 'current')
    assert.deepEqual([last_weapon(timer).selected, last_weapon(timer).source, last_weapon(timer).follow], [FC_WEAPONS[0].key, 'mainline', true])
    assert.deepEqual(last_weapon(timer).weapon, FC_WEAPONS[0])
    assert.deepEqual(last_weapon(timer).fleet_fits.map(f => f.key), FC_WEAPONS.map(w => w.key))
    assert.deepEqual(last_weapon(timer).catalog, WEAPON_FITTINGS.fittings)
    assert.equal(catalog_calls, 1)
    assert.equal(weapons_calls, 1)

    // The doctrine loses its fits mid-fleet: its weapons are read again, and the strip stays up, with
    // nothing on show yet, so the FC can pick a fit.
    current_fleet = { ...FC_FLEET, ships: [] }
    await refresh()
    assert.equal(weapons_calls, 2)
    assert.equal(timer.visible, true)
    assert.deepEqual([last_weapon(timer).active, last_weapon(timer).weapon, last_weapon(timer).fleet_fits], [true, null, []])
    assert.equal(last_weapon(timer).catalog.length, WEAPON_FITTINGS.fittings.length)

    // A pilot in the fleet, not its FC: nothing for them.
    current_fleet = { ...FC_FLEET, mode: 'member' }
    await refresh()
    assert.equal(timer.visible, false)
    assert.equal(last_weapon(timer).active, false)
    current_fleet = FC_FLEET
    await refresh()
    assert.equal(timer.visible, true)
    assert.equal(catalog_calls, 1)                           // read once, not on every poll
    assert.equal(weapons_calls, 3)                           // again only because the fleet's fits changed
})

test('the hull badge opens a picker above the strip that never takes focus; a pick shows that fit and closes it', async () => {
    const [timer] = by_page('weapon.html')
    const fleets = by_page('fleets.html')[0]
    const strip = timer.getBounds()
    // Only the strip's badge opens it.
    send('weapon:picker', fleets)
    await settle()
    assert.equal(by_page('weapon_picker.html').length, 0)
    send('weapon:picker', timer)
    await settle()
    let [picker] = by_page('weapon_picker.html')
    assert.ok(picker)
    assert.equal(picker.visible, true)
    assert.equal(glassed.has(picker), true)
    // 6 above the row of guns (204 units down the 260-unit window at UI scale 1), not above the see-through
    // headroom over it.
    assert.deepEqual(picker.getBounds(), { x: strip.x, y: strip.y + 204 - 6 - 360, width: 320, height: 360 })
    assert.deepEqual([picker.options.focusable, picker.options.skipTaskbar, picker.options.type], [false, true, 'toolbar'])
    // It draws the same view as the strip.
    assert.deepEqual(last_weapon(picker), last_weapon(timer))

    // A fit that is not on offer, or a pick from any other window, changes nothing.
    send('weapon:pick', picker, 'f:999999')
    send('weapon:pick', picker, { key: WEAPON_FITTING.key })
    send('weapon:pick', timer, WEAPON_FITTING.key)
    await settle()
    assert.equal(last_weapon(timer).follow, true)

    // One of the fleet's fits, picked from either list (the catalog names the same fitting): no read needed.
    send('weapon:picker', timer)
    await settle()
    picker = by_page('weapon_picker.html')[0] || picker
    const second = FC_WEAPONS[1]
    send('weapon:pick', picker, second.key)
    await settle()
    assert.equal(by_page('weapon_picker.html').length, 0)
    assert.deepEqual([last_weapon(timer).selected, last_weapon(timer).source, last_weapon(timer).follow], [second.key, 'pick', false])
    assert.deepEqual(last_weapon(timer).weapon, second)

    // The pick holds through polls; "Follow fleet doctrine" lets go of it.
    await refresh()
    assert.equal(last_weapon(timer).selected, second.key)
    send('weapon:picker', timer)
    await settle()
    send('weapon:pick', by_page('weapon_picker.html')[0], null)
    await settle()
    assert.equal(by_page('weapon_picker.html').length, 0)
    assert.deepEqual([last_weapon(timer).selected, last_weapon(timer).follow], [FC_WEAPONS[0].key, true])
})

test('a fleet with no doctrine weapon: two clicks put a catalog fitting on the strip', async () => {
    const [timer] = by_page('weapon.html')
    current_fleet = { ...FC_FLEET, ships: [] }
    await refresh()
    assert.deepEqual([timer.visible, last_weapon(timer).weapon], [true, null])
    send('weapon:picker', timer)                             // the badge
    await settle()
    send('weapon:pick', by_page('weapon_picker.html')[0], WEAPON_FITTING.key)   // the fitting
    await settle()
    assert.equal(by_page('weapon_picker.html').length, 0)
    assert.deepEqual([last_weapon(timer).selected, last_weapon(timer).source], [WEAPON_FITTING.key, 'pick'])
    assert.deepEqual(last_weapon(timer).weapon, WEAPON_FITTING)   // read from /window/weapon-fittings/{id}
    // Back in a fleet with a doctrine, the pick still holds until Follow.
    current_fleet = FC_FLEET
    await refresh()
    assert.equal(last_weapon(timer).source, 'pick')
    send('weapon:picker', timer)
    await settle()
    send('weapon:pick', by_page('weapon_picker.html')[0], null)
    await settle()
    assert.equal(last_weapon(timer).source, 'mainline')
})

test('the picker closes on a second click on the badge, its own ×, when the strip moves, and when the strip goes', async () => {
    const [timer] = by_page('weapon.html')
    const open = async () => { send('weapon:picker', timer); await settle(); return by_page('weapon_picker.html')[0] }
    const gone = () => by_page('weapon_picker.html').length === 0

    assert.ok(await open())
    send('weapon:picker', timer)                             // the badge again
    await settle()
    assert.ok(gone())

    send('window:close', await open())                       // its own ×
    await settle()
    assert.ok(gone())

    assert.ok(await open())                                  // the strip is dragged away from under it
    send('lock:toggle', timer)
    send('drag:start', timer, { kind: 'move', point: { x: 0, y: 0 } })
    send('drag:end', timer)
    send('lock:toggle', timer)
    assert.ok(gone())

    assert.ok(await open())                                  // the fleet ends: the strip hides
    current_fleet = null
    await refresh()
    assert.equal(timer.visible, false)
    assert.ok(gone())
    send('weapon:picker', timer)                             // nothing to anchor to: it does not open
    await settle()
    assert.ok(gone())

    current_fleet = FC_FLEET
    await refresh()
    assert.ok(await open())                                  // the strip is closed to the tray
    timer.close()
    await settle()
    assert.ok(gone())
    send('window:set-enabled', timer, { id: 'fc_weapon', enabled: true })
    await settle()
    assert.equal(timer.visible, true)
})

test('with the Fleets window closed, the FC Weapon Timer keeps up with the fleet and can still be unpinned and moved', async () => {
    const [timer] = by_page('weapon.html')
    const fleets = by_page('fleets.html')[0]
    fleets.close()   // × : hidden to the tray
    await settle()
    assert.equal(fleets.visible, false)
    assert.equal(timer.visible, true)

    // Unpin from the rack's own pin button, drag it, and pin it again. Where it was dropped is kept as a
    // nudge from the high slots, so the picker offers to snap it back.
    assert.equal(last_state(timer).locked, true)
    send('lock:toggle', timer)
    assert.equal(last_state(timer).locked, false)
    const at = timer.getBounds()
    assert.deepEqual(at, RACK)
    send('drag:start', timer, { kind: 'move', point: { x: 100, y: 100 } })
    send('drag:move', timer, { x: 60, y: 130 })
    send('drag:end', timer)
    assert.deepEqual(timer.getBounds(), { ...at, x: at.x - 40, y: at.y + 30 })
    await settle()
    assert.equal(last_weapon(timer).nudged, true)
    // Its size follows EVE's UI scale: the resize grip does nothing.
    send('drag:start', timer, { kind: 'resize', point: { x: 0, y: 0 } })
    send('drag:move', timer, { x: -500, y: -500 })
    send('drag:end', timer)
    assert.deepEqual([timer.getBounds().width, timer.getBounds().height], [444, 260])
    send('lock:toggle', timer)

    // The fleet is still polled for it: the fleet ending reaches the timer, and it goes.
    const calls = current_calls
    current_fleet = null
    await refresh()
    assert.ok(current_calls > calls)
    assert.equal(last_fleet(timer).focus.kind, 'none')
    assert.equal(timer.visible, false)

    // Its own × hides it to the tray like any window, and the Fleets switch brings it back.
    current_fleet = FC_FLEET
    await refresh()
    assert.equal(timer.visible, true)
    timer.close()
    await settle()
    assert.equal(timer.destroyed, false)
    assert.equal(timer.visible, false)
    assert.equal(last_state(timer).windows.find(w => w.id === 'fc_weapon').hidden, true)
    send('window:set-enabled', timer, { id: 'fleets', enabled: true })
    send('window:set-enabled', timer, { id: 'fc_weapon', enabled: true })
    await settle()
    assert.equal(timer.visible, true)
    assert.equal(fleets.visible, true)

    // Turned off, it is gone.
    send('window:set-enabled', fleets, { id: 'fc_weapon', enabled: false })
    await settle()
    assert.equal(by_page('weapon.html').length, 0)
    current_fleet = null
    await refresh()
})

test('with every window off, Show windows opens Settings instead of doing nothing', async () => {
    by_page('settings.html').forEach(w => w.close())
    item('Windows').submenu[0].click({ checked: false })
    await flush()
    assert.equal(by_page('fleets.html').length, 0)
    item('Show windows').click()
    await flush()
    assert.equal(by_page('settings.html').length, 1)
})

test('the rack follows the EVE client and its HUD settings, keeps a drag as a nudge, and snaps back', async () => {
    item('Windows').submenu[0].click({ checked: true })     // Fleets
    item('Windows').submenu[3].click({ checked: true })     // FC Weapon Timer
    current_fleet = FC_FLEET
    await refresh()
    const [timer] = by_page('weapon.html')
    assert.equal(timer.visible, true)
    assert.equal(glassed.has(timer), false)
    const nudge = { x: -40, y: 30 }                          // the last test's drag, kept on the account
    assert.deepEqual(timer.getBounds(), { ...RACK, x: RACK.x + nudge.x, y: RACK.y + nudge.y })
    assert.equal(last_weapon(timer).nudged, true)

    // "Snap back to high slots" in the picker: right above them again, the nudge gone, the picker closed.
    send('weapon:picker', timer)
    await settle()
    const [picker] = by_page('weapon_picker.html')
    send('weapon:snap', by_page('fleets.html')[0])           // only the rack or its picker may ask
    await settle()
    assert.equal(last_weapon(timer).nudged, true)
    send('weapon:snap', picker)
    await settle()
    assert.deepEqual(timer.getBounds(), RACK)
    assert.equal(last_weapon(timer).nudged, false)
    assert.equal(by_page('weapon_picker.html').length, 0)

    // The client moves and shrinks: the rack goes with it, and the move is not saved as the pilot's.
    const client = fake_eve.clients[0]
    fake_eve.clients[0] = { ...client, x: 100, y: 50, w: 1600, h: 900 }
    fake_eve.emit('change')
    await flush()
    assert.deepEqual(timer.getBounds(), { x: 100 + 800 + 46, y: 50 + 900 - 197 - 232, width: 444, height: 260 })
    assert.equal(last_weapon(timer).nudged, false)

    // EVE's own settings change: UI scale 1.25, the HUD 100 units left of centre and docked at the top.
    const ui = { transparency: 1, character_id: null, found: true, badge_offset: null, ui_scale: 1.25, ship_ui_offset: -100, ship_ui_top: true }
    fake_eve_window.emit('change', ui)
    await flush()
    assert.deepEqual(timer.getBounds(), {
        x: Math.round(100 + 800 - 100 * 1.25 + 46 * 1.25), y: Math.round(50 + 197 * 1.25 - 28 * 1.25),
        width: Math.round(444 * 1.25), height: Math.round(260 * 1.25),
    })
    assert.equal(last_state(timer).eve_window.ship_ui_top, true)   // the page flips its layout from this
    // The picker lines up with the row of guns, at the top of the window there: no room above it near the
    // screen's top, so it opens 6 below the row (70 units tall at 1.25), not below the headroom under it.
    const top = timer.getBounds()
    send('weapon:picker', timer)
    await settle()
    const [top_picker] = by_page('weapon_picker.html')
    assert.deepEqual(top_picker.getBounds(), { x: top.x, y: top.y + Math.round(56 * 1.25) + 6, width: 320, height: 360 })
    send('weapon:picker', timer)
    await settle()
    assert.equal(by_page('weapon_picker.html').length, 0)

    // A drag at that scale is kept in UI units, so it stays with the HUD when the scale changes back.
    send('lock:toggle', timer)
    const scaled = timer.getBounds()
    send('drag:start', timer, { kind: 'move', point: { x: 0, y: 0 } })
    send('drag:move', timer, { x: 25, y: -50 })
    send('drag:end', timer)
    send('lock:toggle', timer)
    await settle()
    assert.deepEqual(timer.getBounds(), { ...scaled, x: scaled.x + 25, y: scaled.y - 50 })
    fake_eve_window.emit('change', { ...ui, ui_scale: 1, ship_ui_offset: 0, ship_ui_top: false })
    await flush()
    assert.deepEqual(timer.getBounds(), { x: 100 + 800 + 46 + 20, y: 50 + 900 - 197 - 232 - 40, width: 444, height: 260 })

    // A press on the grip that never moves saves nothing new.
    send('lock:toggle', timer)
    send('drag:start', timer, { kind: 'move', point: { x: 0, y: 0 } })
    send('drag:end', timer)
    send('lock:toggle', timer)
    await flush()
    assert.deepEqual(timer.getBounds(), { x: 100 + 800 + 46 + 20, y: 50 + 900 - 197 - 232 - 40, width: 444, height: 260 })

    // The client minimised: the rack stays where it was rather than chasing it.
    const before = timer.getBounds()
    fake_eve.clients[0] = { ...fake_eve.clients[0], x: 0, y: 0, min: true }
    fake_eve.emit('change')
    await flush()
    assert.deepEqual(timer.getBounds(), before)

    fake_eve.clients[0] = client
    fake_eve.emit('change')
    send('weapon:snap', timer)
    current_fleet = null
    await refresh()
})

test('the rack shrinks with UI scale and monitor DPI, follows the client onto another monitor, and leaves the picker open', async () => {
    const { weapon_rack_rect } = require('../src/main/ship_hud')
    current_fleet = FC_FLEET
    await refresh()
    const [timer] = by_page('weapon.html')
    const client = fake_eve.clients[0]
    const ui = { transparency: 1, character_id: null, found: true, badge_offset: null, ui_scale: 0.9, ship_ui_offset: 0, ship_ui_top: false }

    // UI scale 0.9 on the 100% monitor: 400x234 DIPs, under 444x260, and not stretched back up to it.
    fake_eve_window.emit('change', ui)
    await flush()
    const small = weapon_rack_rect(client, { offset: 0, top: false, scale: 0.9 })
    assert.deepEqual(timer.getBounds(), { ...small, width: 400, height: 234 })
    // An open picker stays open while nothing moves: the rack is already where it should be.
    send('weapon:picker', timer)
    await settle()
    assert.equal(by_page('weapon_picker.html').length, 1)
    for (let poll = 0; poll < 3; poll++) {
        fake_eve.emit('change')
        await flush()
    }
    assert.equal(by_page('weapon_picker.html').length, 1)
    assert.deepEqual(timer.getBounds(), { ...small, width: 400, height: 234 })
    send('weapon:picker', timer)
    await settle()

    // The client goes to the 150% monitor (UI scale 1): the rack converts on that monitor, not the one it was
    // on, so it is 444x260 physical pixels (296x173 DIPs) over the high slots there, inside its 1080 DIPs.
    fake_eve_window.emit('change', { ...ui, ui_scale: 1 })
    fake_eve.clients[0] = { ...client, x: 1920, y: 0, w: 2880, h: 1620 }
    fake_eve.emit('change')
    await flush()
    const physical = weapon_rack_rect(fake_eve.clients[0], { offset: 0, top: false, scale: 1 })
    assert.deepEqual(timer.getBounds(), {
        x: Math.round(1920 + (physical.x - 1920) / 1.5), y: Math.round(physical.y / 1.5), width: 296, height: 173,
    })
    assert.ok(timer.getBounds().y + timer.getBounds().height <= 1080)

    fake_eve.clients[0] = client
    fake_eve_window.emit('change', { ...ui, ui_scale: 1 })
    fake_eve.emit('change')
    current_fleet = null
    await refresh()
})
