// When the overlay windows should be on screen.
//
// They only live on EVE: directly on top of the EVE client in the window order (main.js stacks them there),
// so another app brought in front of EVE (Discord, a browser) covers them just as it covers EVE. They stay
// up while that client is on screen underneath, and hide when it's minimised, closed or back at character
// select, and while no client is running at all.
// A client still at character select (window title "EVE", not "EVE - <Character>") doesn't count.
// Some windows that come to the front keep whatever is showing:
//   - screenshot tools: Win+Shift+S / Snipping Tool, ShareX, Greenshot, Lightshot. They take the
//     foreground just before capturing, so hiding would cut the overlay out of every screenshot.
//   - Windows shell surfaces: taskbar, Alt+Tab, Start, search, notification centre.
// Without the helper (not Windows, or PowerShell blocked) there is no way to tell, so they always show.

const CAPTURE_PROCS = new Set([
    'screenclippinghost', 'snippingtool', 'screensketch',
    'sharex', 'greenshot', 'lightshot', 'flameshot',
])
const SHELL_PROCS = new Set([
    'startmenuexperiencehost', 'searchhost', 'searchapp', 'shellexperiencehost', 'shellhost',
])
// explorer.exe also owns the desktop and File Explorer windows, so only its shell classes count.
const EXPLORER_SHELL_CLASSES = new Set([
    'Shell_TrayWnd', 'Shell_SecondaryTrayWnd', 'MultitaskingViewFrame', 'XamlExplorerHostIslandWindow',
    'ForegroundStaging', 'TaskListThumbnailWnd', 'NotifyIconOverflowWindow', 'TopLevelWindowForOverflowXamlIsland',
])

function is_logged_in_client(foreground) {
    return !!foreground.client && /^EVE - \S/.test(foreground.title || '')
}

// An EVE client from the helper's client list that is logged in and not minimised, with a real rect: Windows
// can report 0x0 or no position while a client is being created or restored.
function client_on_screen(client) {
    return !!client && !client.min && /^EVE - \S/.test(client.title || '')
        && Number.isFinite(client.x) && Number.isFinite(client.y) && client.w > 0 && client.h > 0
}

function is_passthrough_window(foreground) {
    const proc = (foreground.proc || '').toLowerCase()
    if (CAPTURE_PROCS.has(proc) || SHELL_PROCS.has(proc)) return true
    return proc === 'explorer' && EXPLORER_SHELL_CLASSES.has(foreground.cls || '')
}

// Returns true (show), false (hide) or null (no opinion: keep whatever is showing now).
// active_client: the client the windows sit on (the last logged-in client in front).
function overlay_should_show({ helper_ready, eve_running, foreground, own_pids, active_client }) {
    if (!helper_ready) return true
    if (!eve_running) return false
    if (!foreground || foreground.hwnd === '0') return null      // focus is mid-switch; wait for the next window
    if (foreground.client) return is_logged_in_client(foreground)
    if (own_pids.has(foreground.pid)) return true
    if (is_passthrough_window(foreground)) return null
    return client_on_screen(active_client)   // another app in front: stay on EVE underneath it
}

// Sneak follows the last logged-in client that was in front and sits on its notification badge, never
// without a client to sit on. Like the windows, he stays on that client under other apps.
function mascot_should_show({ helper_ready, foreground, own_pids, active_client }) {
    if (!helper_ready || !active_client || active_client.min) return false
    if (!foreground || foreground.hwnd === '0') return null
    if (foreground.client) return is_logged_in_client(foreground)
    if (own_pids.has(foreground.pid)) return true
    if (is_passthrough_window(foreground)) return null
    return client_on_screen(active_client)
}

// The live fleet's view (fleet_window.js view_of) when the pilot is its FC, from the fleet snapshot; else null.
function fc_live_fleet(snapshot) {
    const focus = snapshot && snapshot.focus
    const fleet = focus && focus.kind === 'current' ? focus.fleet : null
    return fleet && fleet.mode === 'fc' ? fleet : null
}

// Windows that are only on screen while they have something to show (windows.js `shows`), from the fleet
// snapshot. fc_live: the pilot is the FC of a live fleet. The FC Weapon Timer shows then even when the fleet
// has no doctrine, so the FC can pick a fit for it.
const WINDOW_SHOWS = {
    fc_live: snapshot => !!fc_live_fleet(snapshot),
}

// def: the window's entry in windows.js. A window without a rule always has something to show.
function window_has_content(def, fleet_snapshot) {
    const rule = def && def.shows ? WINDOW_SHOWS[def.shows] : null
    return rule ? rule(fleet_snapshot) : true
}

// Switching to an EVE client that isn't logged in: hide at once (no delay, no fade). Even a short fade
// leaves the overlay visibly sitting on the login screen. Other apps get the short fade.
function hide_instantly(foreground) {
    return !!(foreground && foreground.client && !is_logged_in_client(foreground))
}

module.exports = { overlay_should_show, mascot_should_show, is_passthrough_window, is_logged_in_client, client_on_screen, hide_instantly, window_has_content, fc_live_fleet }
