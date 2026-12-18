// Where the FC Weapon Timer's rack sits: just above EVE's High Slots 1-8 (src/main/ship_hud.js).
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { weapon_rack_rect, high_slot_center, nudge_from_drag, rack_row_rect, HIGH_SLOT_DX, SLOT_PITCH, SLOT_SIZE, RACK_LEFT_DX, RACK_WIDTH, RACK_HEIGHT, ROW_CY_BOTTOM, ROW_CY_TOP } = require('../src/main/ship_hud')
const fs = require('node:fs')
const path = require('node:path')
const { window_def } = require('../src/main/windows')

// The weapon.css layout, in UI units from the rack's top left: slot i's centre, with the HUD at the bottom
// (row centre 232) or the top (28).
const css_slot_center = (i, top = false) => ({ x: 37.5 + 21 + 51 * i, y: top ? 28 : 232 })

// Measured on a real client: 3440x1334 client area at (0, 45), UI scale 0.9, shipuialignleftoffset -489.
const CALIBRATED = { x: 0, y: 45, w: 3440, h: 1334 }
const CAL = { offset: -489, top: false, scale: 0.9 }

test('the calibrated client: High Slot 1, and our slot 1 right above it', () => {
    const hs = high_slot_center(CALIBRATED, 0, CAL)
    assert.equal(Math.round(hs.x), 1374)                     // 1720 - 489 * 0.9 + 104.5 * 0.9
    assert.equal(Math.round(hs.y), Math.round(45 + 1334 - 149 * 0.9))
    const rack = weapon_rack_rect(CALIBRATED, CAL)
    assert.deepEqual([rack.width, rack.height], [Math.round(444 * 0.9), Math.round(260 * 0.9)])
    const slot = css_slot_center(0)
    assert.equal(Math.round(rack.x + slot.x * 0.9), 1374)    // lined up with High Slot 1
    // 48 UI units above it: 1201.7, within the pixel the window's whole-pixel position costs.
    assert.ok(Math.abs(rack.y + slot.y * 0.9 - 1202) <= 1, String(rack.y + slot.y * 0.9))
    // Every slot of the eight lines up with its high slot, within a pixel of rounding.
    for (let i = 0; i < 8; i++) {
        assert.ok(Math.abs(rack.x + css_slot_center(i).x * 0.9 - high_slot_center(CALIBRATED, i, CAL).x) <= 1, `slot ${i + 1}`)
    }
    // The last slot fits inside the rack.
    assert.ok(css_slot_center(7).x + SLOT_SIZE / 2 <= RACK_WIDTH)
})

test('1080p at 100%, 4K at 150%, and a client on a second monitor', () => {
    const p1080 = weapon_rack_rect({ x: 0, y: 0, w: 1920, h: 1080 })
    assert.deepEqual(p1080, { x: 960 + RACK_LEFT_DX, y: 1080 - 197 - 232, width: 444, height: 260 })
    assert.deepEqual(high_slot_center({ x: 0, y: 0, w: 1920, h: 1080 }, 7), { x: 960 + HIGH_SLOT_DX + 7 * SLOT_PITCH, y: 1080 - 149 })

    const uhd = weapon_rack_rect({ x: 0, y: 0, w: 3840, h: 2160 }, { scale: 1.5 })
    assert.deepEqual(uhd, { x: Math.round(1920 + 46 * 1.5), y: Math.round(2160 - 197 * 1.5 - 232 * 1.5), width: 666, height: 390 })
    assert.equal(Math.round(uhd.x + css_slot_center(0).x * 1.5), Math.round(high_slot_center({ x: 0, y: 0, w: 3840, h: 2160 }, 0, { scale: 1.5 }).x))

    const left = weapon_rack_rect({ x: -2560, y: 100, w: 2560, h: 1440 }, { offset: 120 })
    assert.deepEqual([left.x, left.y], [-2560 + 1280 + 120 + 46, 100 + 1440 - 197 - 232])
})

test('the ship HUD at the top: the row 197 units down, the headroom below it', () => {
    const client = { x: 0, y: 0, w: 1920, h: 1080 }
    const rack = weapon_rack_rect(client, { top: true, scale: 1.25 })
    assert.equal(Math.round(rack.y + css_slot_center(0, true).y * 1.25), Math.round(197 * 1.25))
    assert.equal(high_slot_center(client, 0, { top: true, scale: 1.25 }).y, 149 * 1.25)
    // The rack's row is below EVE's high slots there, and above them with the HUD at the bottom.
    assert.ok(rack.y + 28 * 1.25 > 149 * 1.25)
    const bottom = weapon_rack_rect(client, { scale: 1.25 })
    assert.ok(bottom.y + 232 * 1.25 < 1080 - 149 * 1.25)
})

test('a narrow window or an extreme offset keeps the rack inside the client', () => {
    const narrow = { x: 100, y: 50, w: 800, h: 600 }
    const far_right = weapon_rack_rect(narrow, { offset: 2000 })
    assert.equal(far_right.x, 100 + 800 - 444)
    const far_left = weapon_rack_rect(narrow, { offset: -2000 })
    assert.equal(far_left.x, 100)
    // Smaller than the rack: pinned to the client's top left rather than off it.
    const tiny = weapon_rack_rect({ x: 10, y: 20, w: 300, h: 80 })
    assert.deepEqual([tiny.x, tiny.y], [10, 20])
    // A nudge that would push it off is held at the edge too.
    assert.equal(weapon_rack_rect(narrow, { nudge: { x: 0, y: 5000 } }).y, 50 + 600 - 260)
    // Nonsense settings are ignored: scale 1, no offset, no nudge.
    assert.deepEqual(weapon_rack_rect({ x: 0, y: 0, w: 1920, h: 1080 }, { scale: 0, offset: NaN, nudge: { x: 'a', y: null } }), weapon_rack_rect({ x: 0, y: 0, w: 1920, h: 1080 }))
})

test('a drag becomes a nudge in UI units, and the nudge puts the rack back where it was dropped', () => {
    for (const [client, options] of [[CALIBRATED, CAL], [{ x: 0, y: 0, w: 3840, h: 2160 }, { scale: 1.5, top: true, offset: 40 }], [{ x: 0, y: 0, w: 1920, h: 1080 }, {}]]) {
        const base = weapon_rack_rect(client, options)
        const dropped = { ...base, x: base.x - 75, y: base.y - 33 }
        const nudge = nudge_from_drag(client, dropped, options)
        const scale = options.scale || 1
        // The drop, in UI units (to within the pixel the window's whole-pixel position rounds off).
        assert.ok(Math.abs(nudge.x - -75 / scale) <= 1 / scale && Math.abs(nudge.y - -33 / scale) <= 1 / scale, JSON.stringify(nudge))
        assert.equal(nudge.x, Math.round(nudge.x * 10) / 10)
        const back = weapon_rack_rect(client, { ...options, nudge })
        assert.ok(Math.abs(back.x - dropped.x) <= 1 && Math.abs(back.y - dropped.y) <= 1, JSON.stringify({ back, dropped }))
        // In UI units, so the same nudge stays put relative to the HUD at another UI scale.
        const rescaled = { ...options, scale: scale * 1.2 }
        const moved = weapon_rack_rect(client, { ...rescaled, nudge })
        const unmoved = weapon_rack_rect(client, rescaled)
        assert.ok(Math.abs(moved.x - unmoved.x - nudge.x * scale * 1.2) <= 1)
    }
    assert.deepEqual(nudge_from_drag({ x: 0, y: 0, w: 1920, h: 1080 }, weapon_rack_rect({ x: 0, y: 0, w: 1920, h: 1080 })), { x: 0, y: 0 })
})

test("the rack window, weapon.css and windows.js agree on its height and the row's place in it", () => {
    assert.equal(RACK_HEIGHT, 260)
    assert.equal(ROW_CY_BOTTOM, 232)
    assert.equal(ROW_CY_TOP, 28)
    // 7 units below the row's slots with the HUD at the bottom, and the same above them at the top.
    assert.equal(RACK_HEIGHT - ROW_CY_BOTTOM - SLOT_SIZE / 2, 7)
    assert.equal(ROW_CY_TOP - SLOT_SIZE / 2, 7)
    const def = window_def('fc_weapon')
    assert.deepEqual(def.size, { width: RACK_WIDTH, height: RACK_HEIGHT })
    // The minimum is the smallest rack main.js sets (any UI scale or DPI), so Windows never stretches it.
    assert.deepEqual(def.min_size, { width: 64, height: 32 })
    const css = fs.readFileSync(path.join(__dirname, '..', 'src', 'renderer', 'weapon.css'), 'utf8')
    assert.match(css, new RegExp(`--row: ${ROW_CY_BOTTOM};`))
    assert.match(css, new RegExp(`body\\.is-top \\{ --row: ${ROW_CY_TOP}; \\}`))
})

test('rack_row_rect: the band of the window the guns take, which the fit picker lines up with', () => {
    // UI scale 1: the 56-unit band around the row centre, 204 units down with the HUD at the bottom.
    const bounds = { x: 1006, y: 623, width: 444, height: 260 }
    assert.deepEqual(rack_row_rect(bounds), { x: 1006, y: 623 + 204, width: 444, height: 56 })
    // At the top of the window with the HUD at the top.
    assert.deepEqual(rack_row_rect(bounds, { top: true }), { x: 1006, y: 623, width: 444, height: 56 })
    // At another UI scale the band scales with the window.
    const scaled = { x: 0, y: 100, width: 666, height: 390 }
    assert.deepEqual(rack_row_rect(scaled), { x: 0, y: 100 + 306, width: 666, height: 84 })
    // The band holds the slots: their top and bottom are inside it.
    const band = rack_row_rect(bounds)
    assert.ok(band.y <= bounds.y + ROW_CY_BOTTOM - SLOT_SIZE / 2 && band.y + band.height >= bounds.y + ROW_CY_BOTTOM + SLOT_SIZE / 2)
})
