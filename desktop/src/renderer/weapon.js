// The FC Weapon Timer window: a row of gun slots over EVE's high slots, grouped as the FC likes, each group
// with its ammo and the FC's own cycle or reload countdown. The view and the state's rules are
// weapon_view.js; this file keeps the state, routes clicks and drags, and runs the countdowns. The state
// lives here only: nothing is saved, sent to the main process, or read from the game. Which fit is on show
// comes from the main process (weapon_fits.js), which also opens the fit picker, keeps the window on EVE's
// high slots (ship_hud.js) and keeps it off screen unless you are the FC of a live fleet (overlay_rules.js
// WINDOW_SHOWS).
const $ = id => document.getElementById(id)
const { send, on_state, on_visibility, on_weapon } = window.minmatar
const view = window.weapon_view

const DRAG_PX = 6                // a press that moves this far is a drag (to group), not a click

let weapon = null                // weapon_fits.js view(): the fit on show, or none yet
// ammo: what the FC did with each fit (weapon_view.js). hover: what the readout describes ('fit', 'g<group>'
// or 'c<ammo type id>'), or null. open: the group whose ammo tray is open, or null; all: the tray's All
// toggle. key: the fit on show, so the tray closes when it changes. press: a press on a slot that may become
// a drag; dragged: a drag just ended, so the click that follows it is not a cycle.
const ui = { ammo: null, hover: null, open: null, all: false, key: null, press: null, dragged: false }

// Coming back into view redraws, so a countdown that ran on while hidden picks up where it really is: the
// sweeps that are still on screen are set again from the clock, because the animation may have stood still
// while the window was hidden. Hiding forgets what the cursor was on, and closes the ammo tray.
window.eve_window.follow_visibility(apply => on_visibility(visible => {
    apply(visible)
    if (!visible) {
        ui.hover = null
        ui.open = null
        ui.all = false
        end_press()
        return
    }
    document.querySelectorAll('[data-timer]').forEach(el => { el.__timed = false })
    render()
}))

// Rewrite a part only when its HTML changed: a poll with nothing new leaves the DOM (and its images) alone.
function patch(el, html) {
    if (el.__html === html) return false
    el.__html = html
    el.innerHTML = html
    return true
}

// The weapon the clicks act on: the one on show, while you are the FC of a live fleet.
const shown_weapon = () => (weapon && weapon.active ? weapon.weapon : null)

const is_hidden = () => document.hidden || document.body.classList.contains('is-hidden')

// Draw the running cycles and reloads (weapon_view.js slot) from their data attributes: the seconds left
// as text, and each ring as one CSS animation as long as the countdown, started as far in as the
// countdown is (a redraw part-way through must not start the sweep again). True while one still runs.
function sync_timers(now = Date.now()) {
    let running = false
    document.querySelectorAll('[data-timer]').forEach(el => {
        const t = view.timer(Number(el.dataset.timerStarted), Number(el.dataset.timerUntil), now)
        if (!el.__timed) {
            el.__timed = true
            el.style.setProperty('--wp-timer-ms', `${t.total_ms}ms`)
            el.style.setProperty('--wp-timer-delay', `${-Math.round(t.elapsed_ms)}ms`)
        }
        const text = el.querySelector('[data-timer-text]')
        if (text && text.textContent !== t.text) text.textContent = t.text
        running = running || !t.done
    })
    return running
}

// The countdowns tick only while one is on screen: it stops when the time is up, the FC moves to another
// fit or the window hides. render() starts it again.
let ticker = null
function stop_ticker() {
    clearInterval(ticker)
    ticker = null
}
function tick() {
    if (is_hidden()) return stop_ticker()
    if (sync_timers()) {
        render_readout()   // the newest countdown may have ended: the line moves on to the next
        return
    }
    stop_ticker()
    render()   // the time is up: the slots go back to ready
}

function render_readout(now = Date.now()) {
    const el = $('readout')
    // A notice keeps the line while the ammo menu is open; anything else stands aside for the menu (weapon.css).
    el.classList.toggle('is-notice', !!(weapon && weapon.active && weapon.notice))
    patch(el, view.readout(weapon, ui.ammo, ui.hover, now, ui.open))
}

function render() {
    if (!weapon) return
    // One reading of the clock for the whole draw: whether a countdown is over, what the slots show and
    // where the sweeps start must agree.
    const now = Date.now()
    ui.ammo = view.ammo_settle(ui.ammo, now)
    patch($('strip'), view.strip(weapon, ui.ammo, now))
    const tray = view.ammo_tray(weapon, ui.ammo, ui.open, { all: ui.all })
    if (!tray) { ui.open = null; ui.all = false }
    patch($('tray'), tray)
    render_readout(now)
    const running = sync_timers(now)
    if (running && !ticker && !is_hidden()) ticker = setInterval(tick, 200)
}

on_state(state => {
    window.eve_window.apply(state)
    // EVE's ship HUD at the top of the screen: the tray and readout go below the row instead of above it.
    document.body.classList.toggle('is-top', !!(state && state.eve_window && state.eve_window.ship_ui_top))
})

on_weapon(next => {
    weapon = next || { active: false }
    const w = shown_weapon()
    const key = w ? w.key : null
    // A drag on the fit that was on show ends with it: its slots are redrawn, and the rack must not keep
    // taking EVE's clicks (data-interactive) waiting for a release that never comes.
    if (key !== ui.key || !w) end_press()
    if (key !== ui.key) {   // another fit on show: its own tray, if any, starts closed
        ui.key = key
        ui.open = null
        ui.all = false
    }
    render()
})

function toggle_tray(index) {
    ui.open = ui.open === index ? null : index
    ui.all = false
}

// The ammo, the groups and the countdowns are the FC's own note: nothing about them leaves this window.
// The hull badge asks the main process to open (or close) the fit picker.
const CLICKS = '[data-ammo-open], [data-ammo-reload], [data-ammo], [data-ammo-all], [data-group-split], [data-group-all], [data-weapon-picker], [data-group]'
document.addEventListener('click', event => {
    if (ui.dragged) return void (ui.dragged = false)   // the end of a drag onto another gun, not a click
    const target = event.target.closest(CLICKS)
    if (!target || target.disabled) {
        if (ui.open == null) return
        ui.open = null   // a click on anything else of ours closes the tray
        return render()
    }
    const d = target.dataset
    const w = shown_weapon()
    if ('weaponPicker' in d) {
        ui.open = null
        render()
        return send('weapon:picker')
    }
    if ('ammoOpen' in d) toggle_tray(Number(d.ammoOpen))
    else if ('ammoReload' in d) {
        // Reload what this group has loaded, or every group its own with All groups on (or Shift held).
        const group = ui.all || event.shiftKey ? 'all' : Number(d.ammoReload)
        ui.ammo = view.ammo_reload(ui.ammo, w, group)
        ui.open = null
        ui.all = false
    } else if (d.ammo) {
        // Into this group, or every group with All on (or Shift held).
        const group = ui.all || event.shiftKey ? 'all' : Number(d.ammoGroup)
        ui.ammo = view.ammo_load(ui.ammo, w, Number(d.ammo), group)
        ui.open = null
        ui.all = false
    } else if ('ammoAll' in d) ui.all = !ui.all
    else if ('groupSplit' in d) {
        ui.ammo = view.group_split(ui.ammo, w, Number(d.groupSplit))
        ui.open = null
    } else if ('groupAll' in d) {
        ui.ammo = view.group_all(ui.ammo, w)
        ui.open = null
    } else if ('group' in d) {
        ui.ammo = view.ammo_cycle(ui.ammo, w, Number(d.group))
        ui.open = null
    }
    render()
})

// A right-click on a gun or group opens its ammo tray (a second one closes it). Our window is under the
// cursor, so the app's own right-click fade (menu_fade.js) leaves the windows alone.
document.addEventListener('contextmenu', event => {
    const slot = event.target.closest('[data-group]')
    if (!slot) return
    event.preventDefault()
    toggle_tray(Number(slot.dataset.group))
    render()
})

// Drag one gun or group onto another to group them, pinned or not. While a drag runs the whole rack takes
// the mouse, so letting go in the gap between two slots lands here and not on EVE.
function mark(cls, el) {
    document.querySelectorAll(`.${cls}`).forEach(other => { if (other !== el) other.classList.remove(cls) })
    if (el) el.classList.add(cls)
}
function end_press() {
    const press = ui.press
    ui.press = null
    if (!press) return
    if (press.source.releasePointerCapture && press.pointerId != null) {
        try { press.source.releasePointerCapture(press.pointerId) } catch (_) { /* already released */ }
    }
    if (!press.dragging) return
    press.source.classList.remove('is-dragging')
    mark('is-dragging', null)
    mark('is-drop-target', null)
    $('strip').removeAttribute('data-interactive')
}
const drop_target = event => {
    const el = document.elementFromPoint ? document.elementFromPoint(event.clientX, event.clientY) : null
    const slot = el && el.closest ? el.closest('[data-group]') : null
    return slot && ui.press && Number(slot.dataset.group) !== ui.press.index ? slot : null
}
document.addEventListener('pointerdown', event => {
    ui.dragged = false
    if (event.button !== 0 || !event.target.closest || event.target.closest('[data-ammo-open]')) return
    const slot = event.target.closest('[data-group]')
    if (!slot || !shown_weapon()) return
    // Capture the pointer: the gap between slots stays ours mid-press, and the release reaches us even over EVE.
    if (slot.setPointerCapture && event.pointerId != null) slot.setPointerCapture(event.pointerId)
    ui.press = { index: Number(slot.dataset.group), x: event.clientX, y: event.clientY, dragging: false, source: slot, pointerId: event.pointerId }
})
document.addEventListener('pointermove', event => {
    const press = ui.press
    if (!press) return
    if (!press.dragging) {
        if (Math.hypot(event.clientX - press.x, event.clientY - press.y) < DRAG_PX) return
        press.dragging = true
        mark('is-dragging', press.source)
        $('strip').setAttribute('data-interactive', '')
    }
    mark('is-drop-target', drop_target(event))
})
document.addEventListener('pointerup', event => {
    const press = ui.press
    if (!press || !press.dragging) return void end_press()
    const target = drop_target(event)
    end_press()
    ui.dragged = true
    if (target) {
        ui.ammo = view.group_merge(ui.ammo, shown_weapon(), press.index, Number(target.dataset.group))
        ui.open = null
    }
    render()
})
document.addEventListener('pointercancel', end_press)

// The readout follows the cursor onto a slot, the hull badge or an ammo row, and keyboard focus too.
function tip_key(target) {
    const el = target && target.closest ? target.closest('[data-tip], [data-tip-group], [data-tip-charge]') : null
    if (!el) return null
    if (el.dataset.tipCharge) return `c${el.dataset.tipCharge}`
    if (el.dataset.tipGroup) return `g${el.dataset.tipGroup}`
    return el.dataset.tip || null
}
function hover(key) {
    if (key === ui.hover) return
    ui.hover = key
    render_readout()
}
document.addEventListener('mousemove', event => hover(tip_key(event.target)))
document.addEventListener('mouseleave', () => hover(null))
document.addEventListener('focusin', event => hover(tip_key(event.target)))
document.addEventListener('focusout', () => hover(null))
window.addEventListener('blur', () => hover(null))

window.eve_window.wire_overlay(send)
