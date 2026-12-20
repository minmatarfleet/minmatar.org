// The FC Weapon Timer's fit picker: a short list above the strip. The rows are weapon_view.js picker(); a
// click on one tells the main process which fit to show (weapon_fits.js), which then closes this window.
// It never takes focus, so everything here works with the mouse alone.
const { send, on_state, on_visibility, on_weapon } = window.minmatar

window.eve_window.follow_visibility(on_visibility)
on_state(state => window.eve_window.apply(state))

// Rewritten only when the list changed, so a group the FC opened stays open.
let drawn = null
on_weapon(view => {
    const html = window.weapon_view.picker(view)
    if (html === drawn) return
    drawn = html
    document.getElementById('list').innerHTML = html
})

document.addEventListener('click', event => {
    const close = event.target.closest('[data-command]')
    if (close) return send(close.dataset.command)
    // Back onto EVE's high slots, after the FC dragged the rack away while it was unpinned.
    if (event.target.closest('[data-weapon-snap]')) return send('weapon:snap')
    const row = event.target.closest('[data-pick], [data-pick-follow]')
    if (!row) return
    send('weapon:pick', 'pickFollow' in row.dataset ? null : row.dataset.pick)
})
