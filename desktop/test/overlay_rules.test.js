const { test } = require('node:test')
const assert = require('node:assert/strict')
const { overlay_should_show, client_on_screen, hide_instantly, window_has_content, fc_live_fleet } = require('../src/main/overlay_rules')
const { window_def } = require('../src/main/windows')

const client = { hwnd: '7', title: 'EVE - Kaleb Snowden', min: false, x: 0, y: 0, w: 1920, h: 1080 }
const base = { helper_ready: true, eve_running: true, own_pids: new Set([42]), active_client: client }
const fg = (extra) => ({ hwnd: '100', pid: 7, proc: 'chrome', cls: 'Chrome_WidgetWin_1', client: false, ...extra })

test('shows over an EVE client or this app', () => {
    assert.equal(overlay_should_show({ ...base, foreground: fg({ client: true, proc: 'exefile', title: 'EVE - Kaleb Snowden' }) }), true)
    assert.equal(overlay_should_show({ ...base, foreground: fg({ pid: 42 }) }), true)
})

test('another app in front: stays on the client underneath while it is logged in and on screen', () => {
    assert.equal(overlay_should_show({ ...base, foreground: fg() }), true)
    assert.equal(overlay_should_show({ ...base, active_client: { ...client, min: true }, foreground: fg() }), false)
    assert.equal(overlay_should_show({ ...base, active_client: { ...client, title: 'EVE' }, foreground: fg() }), false)
    assert.equal(overlay_should_show({ ...base, active_client: null, foreground: fg() }), false)
})

test('client_on_screen needs a logged-in, unminimised client with a real rect', () => {
    assert.equal(client_on_screen(client), true)
    assert.equal(client_on_screen({ ...client, min: true }), false)
    assert.equal(client_on_screen({ ...client, title: 'EVE' }), false)
    assert.equal(client_on_screen(null), false)
    // A rect Windows has not filled in yet (a client being created or restored) is not on screen.
    for (const rect of [{ w: 0, h: 0 }, { w: 1920, h: 0 }, { w: -1, h: 1080 }, { x: undefined }, { y: null }, { x: NaN }, { w: undefined }]) {
        assert.equal(client_on_screen({ ...client, ...rect }), false, JSON.stringify(rect))
    }
    // Off the primary monitor (negative coordinates) is still on screen.
    assert.equal(client_on_screen({ ...client, x: -1920, y: -200 }), true)
})

test('screenshot tools keep the overlay where it is (so it is in the capture)', () => {
    for (const proc of ['ScreenClippingHost', 'SnippingTool', 'ShareX', 'Greenshot', 'Lightshot']) {
        assert.equal(overlay_should_show({ ...base, foreground: fg({ proc }) }), null, proc)
    }
})

test('taskbar / Alt+Tab / Start keep it; the desktop and File Explorer do not', () => {
    assert.equal(overlay_should_show({ ...base, foreground: fg({ proc: 'explorer', cls: 'Shell_TrayWnd' }) }), null)
    assert.equal(overlay_should_show({ ...base, foreground: fg({ proc: 'explorer', cls: 'XamlExplorerHostIslandWindow' }) }), null)
    assert.equal(overlay_should_show({ ...base, foreground: fg({ proc: 'StartMenuExperienceHost' }) }), null)
    assert.equal(overlay_should_show({ ...base, active_client: null, foreground: fg({ proc: 'explorer', cls: 'CabinetWClass' }) }), false)
})

test('mid-switch (no foreground window) keeps the current state', () => {
    assert.equal(overlay_should_show({ ...base, foreground: fg({ hwnd: '0' }) }), null)
})

test('hidden while no EVE client is running, even with this app in front', () => {
    assert.equal(overlay_should_show({ ...base, eve_running: false, active_client: null, foreground: fg() }), false)
    assert.equal(overlay_should_show({ ...base, eve_running: false, active_client: null, foreground: fg({ pid: 42 }) }), false)
})

test('always visible without the helper (no way to tell where EVE is)', () => {
    assert.equal(overlay_should_show({ ...base, helper_ready: false, eve_running: false, foreground: fg() }), true)
})

test('a client still at character select does not get the overlay', () => {
    assert.equal(overlay_should_show({ ...base, foreground: fg({ client: true, proc: 'exefile', title: 'EVE' }) }), false)
    assert.equal(overlay_should_show({ ...base, foreground: fg({ client: true, proc: 'exefile', title: 'EVE - ' }) }), false)
})

test('switching to a client at character select hides instantly; other apps fade', () => {
    assert.equal(hide_instantly(fg({ client: true, proc: 'exefile', title: 'EVE' })), true)
    assert.equal(hide_instantly(fg({ client: true, proc: 'exefile', title: 'EVE - Kaleb Snowden' })), false)
    assert.equal(hide_instantly(fg()), false)
})

test('the FC Weapon Timer is only on screen while the pilot is the FC of a live fleet, doctrine or not', () => {
    const def = window_def('fc_weapon')
    assert.deepEqual([def.size, def.default_enabled, def.title, def.shows], [{ width: 444, height: 260 }, false, 'FC Weapon Timer', 'fc_live'])
    const snapshot = (fleet, kind = 'current') => ({ focus: { kind, id: 7, fleet } })
    const fc = { mode: 'fc', fleet: { id: 7 }, weapons: [{ key: 'f:1', charges: [{ type_id: 1 }] }] }
    assert.equal(fc_live_fleet(snapshot(fc)), fc)
    assert.equal(window_has_content(def, snapshot(fc)), true)
    // No doctrine, no weapon in it, or an older backend that sends none: still up, so the FC can pick a fit.
    for (const weapons of [[], null, undefined]) assert.equal(window_has_content(def, snapshot({ ...fc, weapons })), true)
    // A pilot in the fleet or someone looking at it: never.
    for (const mode of ['member', 'viewer']) {
        assert.equal(fc_live_fleet(snapshot({ ...fc, mode })), null)
        assert.equal(window_has_content(def, snapshot({ ...fc, mode })), false)
    }
    // Only the live fleet: not the pre-flight, a wrap-up, a form-up, the next fleet, or no fleet at all.
    for (const kind of ['prep', 'wrapup', 'formup', 'next', 'none']) assert.equal(window_has_content(def, snapshot(fc, kind)), false, kind)
    for (const none of [snapshot(null), { focus: null }, {}, null, undefined]) assert.equal(window_has_content(def, none), false)
    // The other windows always have something to show.
    for (const id of ['fleets', 'campaigns', 'intel']) assert.equal(window_has_content(window_def(id), null), true)
    assert.equal(window_has_content(null, null), true)
})
