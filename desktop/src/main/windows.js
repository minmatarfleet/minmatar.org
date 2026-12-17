// The overlay windows the app offers. Settings lists these so pilots choose which ones they use.
// Add a window here (plus its page in src/renderer/) and it shows up in Settings automatically.
//
// Optional: fleet_data (the window gets the fleet snapshot, and fleet polling runs while it is open),
// shows (overlay_rules.js WINDOW_SHOWS: the window is only on screen while that rule holds) and place
// ('bottom': it first opens low on the screen instead of the top right), no_glass (no native acrylic glass:
// the page draws its own see-through controls) and anchor ('ship_hud': the main process keeps it on EVE's
// high slots, ship_hud.js, sized by EVE's UI scale, so it has no resize grip).
const OVERLAY_WINDOWS = [
    {
        id: 'fleets',
        title: 'Fleets',
        description: 'The fleet you are in, upcoming fleets with countdowns, and your recent fleets and SRP.',
        page: 'fleets.html',
        size: { width: 380, height: 520 },
        min_size: { width: 320, height: 220 },
        default_enabled: true,
        fleet_data: true,
    },
    {
        id: 'campaigns',
        title: 'Campaigns',
        description: 'Your live campaign: whether each system is gaining or losing, and who flew in the last hour.',
        page: 'campaigns.html',
        size: { width: 420, height: 340 },
        min_size: { width: 300, height: 220 },
        default_enabled: false,
    },
    {
        id: 'intel',
        title: 'Intel',
        description: 'Paste a d-scan or Local to share it with the alliance, and see recent intel and capital and fleet pings near you.',
        page: 'intel.html',
        size: { width: 420, height: 460 },
        min_size: { width: 340, height: 260 },
        default_enabled: false,
    },
    {
        id: 'fc_weapon',
        title: 'FC Weapon Timer',
        description: 'A row of gun slots just above your high slots while you are the FC of a live fleet: a weapon fit you pick or the doctrine\'s, grouped as you like, with each group\'s ammo, ranges and your own cycle and reload countdown.',
        page: 'weapon.html',
        size: { width: 444, height: 260 },
        // The rack is sized from EVE's UI scale and the monitor's DPI (main.js update_hud_overlays), and can be
        // well under 444x260 DIPs: a larger minimum would make Windows stretch it past the high slots.
        min_size: { width: 64, height: 32 },
        default_enabled: false,
        fleet_data: true,
        shows: 'fc_live',
        place: 'bottom',
        no_glass: true,
        anchor: 'ship_hud',
    },
]

function window_def(id) {
    return OVERLAY_WINDOWS.find(w => w.id === id) || null
}

module.exports = { OVERLAY_WINDOWS, window_def }
