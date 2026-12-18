// Where the FC Weapon Timer's rack sits: a row of gun slots just above EVE's High Slots 1-8.
//
// EVE centres the ship HUD (the capacitor) on the client, moved sideways by `shipuialignleftoffset`
// (core_char_<id>.dat, UI units from the client's centre) and docked to the bottom of the client, or to
// the top with `shipuialigntop`. UI units become pixels through EVE's UI scale (core_public__.yaml), as
// for Sneak (mascot.js). Calibrated against a 3440x1334 client at UI scale 0.9 with the offset at -489:
// the capacitor centre is at x 1279.9, High Slot 1's centre 104.5 UI units right of it, each next high
// slot 51 further, and the high-slot row 149 UI units up from the client's bottom edge.
//
// We only read EVE's settings files. Nothing here reads the game's memory or screen.
const HIGH_SLOT_DX = 104.5   // High Slot 1's centre, right of the capacitor centre
const SLOT_PITCH = 51        // centre to centre across High Slots 1-8
const SLOT_SIZE = 42         // a slot's circle
const HIGH_SLOT_ROW = 149    // EVE's high-slot row centre, from the docked edge
const ROW_FROM_EDGE = 197    // our row's centre, from the docked edge: 48 above the high slots, clear of the heat arcs
const RACK_LEFT_DX = 46      // the rack window's left edge, right of the capacitor centre (room for the fit badge and Group All)
const RACK_WIDTH = 444       // through High Slot 8 (104.5 + 7 * 51 + 21 = 482.5), plus a margin
const RACK_HEIGHT = 260      // the row, 211 of see-through headroom for the ammo menu and readout, and a 7 margin
const ROW_CY_BOTTOM = 232    // row centre from the window's top when the HUD is docked at the bottom
const ROW_CY_TOP = 28        // ... and when it is docked at the top (the headroom is below the row)
const ROW_BAND = 56          // the visible row band around its centre: the slots, their badges and the rail

const scale_of = scale => (Number.isFinite(scale) && scale > 0 ? scale : 1)
const finite = value => (Number.isFinite(value) ? value : 0)

// Physical-pixel centre of EVE's High Slot `index` (0 = High Slot 1). client: { x, y, w, h }.
function high_slot_center(client, index = 0, { offset = 0, top = false, scale = 1 } = {}) {
    const s = scale_of(scale)
    const cap_cx = client.x + client.w / 2 + finite(offset) * s
    return {
        x: cap_cx + (HIGH_SLOT_DX + index * SLOT_PITCH) * s,
        y: top ? client.y + HIGH_SLOT_ROW * s : client.y + client.h - HIGH_SLOT_ROW * s,
    }
}

// The rack's spot before it is kept inside the client.
function raw_rack(client, { offset = 0, top = false, scale = 1, nudge = null } = {}) {
    const s = scale_of(scale)
    const nx = nudge && Number.isFinite(nudge.x) ? nudge.x : 0
    const ny = nudge && Number.isFinite(nudge.y) ? nudge.y : 0
    const cap_cx = client.x + client.w / 2 + finite(offset) * s
    const row_cy = (top ? client.y + ROW_FROM_EDGE * s : client.y + client.h - ROW_FROM_EDGE * s) + ny * s
    return {
        x: cap_cx + (RACK_LEFT_DX + nx) * s,
        y: row_cy - (top ? ROW_CY_TOP : ROW_CY_BOTTOM) * s,
        width: Math.round(RACK_WIDTH * s),
        height: Math.round(RACK_HEIGHT * s),
    }
}

// The rack window in physical pixels: { x, y, width, height }. nudge: the FC's own move, in UI units
// ({ x, y }, or null for right above the high slots). Always inside the client, so an extreme offset on a
// narrow window never pushes it off.
function weapon_rack_rect(client, options = {}) {
    const raw = raw_rack(client, options)
    const clamp = (value, low, high) => Math.max(low, Math.min(value, high))
    return {
        x: Math.round(clamp(raw.x, client.x, Math.max(client.x, client.x + client.w - raw.width))),
        y: Math.round(clamp(raw.y, client.y, Math.max(client.y, client.y + client.h - raw.height))),
        width: raw.width,
        height: raw.height,
    }
}

// The nudge (UI units, to 0.1) that puts the rack at `target` (physical pixels), where the FC dragged it.
function nudge_from_drag(client, target, { offset = 0, top = false, scale = 1 } = {}) {
    const s = scale_of(scale)
    const base = raw_rack(client, { offset, top, scale: s, nudge: null })
    const round = value => Math.round(value * 10) / 10
    return { x: round((target.x - base.x) / s), y: round((target.y - base.y) / s) }
}

// The band of the rack window the gun row takes, in the window's own coordinates (DIPs): the rest is
// see-through headroom. bounds: the rack window's { x, y, width, height }; top: EVE's HUD is at the top.
// The fit picker lines up with this rather than with the whole window.
function rack_row_rect(bounds, { top = false } = {}) {
    const u = bounds.width / RACK_WIDTH
    return {
        x: bounds.x,
        y: top ? bounds.y : Math.round(bounds.y + (ROW_CY_BOTTOM - ROW_BAND / 2) * u),
        width: bounds.width,
        height: Math.round(ROW_BAND * u),
    }
}

module.exports = {
    weapon_rack_rect, high_slot_center, nudge_from_drag, rack_row_rect,
    HIGH_SLOT_DX, SLOT_PITCH, SLOT_SIZE, ROW_FROM_EDGE, RACK_LEFT_DX, RACK_WIDTH, RACK_HEIGHT,
    ROW_CY_BOTTOM, ROW_CY_TOP,
}
