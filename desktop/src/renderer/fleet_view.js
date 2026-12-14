// The Fleets window's three tabs as HTML: Fleet (the fleet you are in, its loss card and wrap-up, the
// form-up of a sign-up that formed without you, the FC's pre-flight, or your next fleet), Upcoming (the
// schedule and one fleet opened from it) and Recent (SRP you still owe, your last fleets). Plus the return
// strip shown on the other tabs while you are in a live fleet, and the status bar.
//
// Pure functions from the main process's snapshot (src/main/fleet_window.js). fleets.js only rewrites a
// part whose HTML changed, so a poll that brings nothing new touches no DOM and ship icons never reload.
// No inline styles (the window's CSP is style-src 'self'): bar widths ride in data-pct. Clocks carry their
// time in data-clock / data-since and fleets.js ticks them. Shared by the window (global `fleet_view`) and
// the node tests (module.exports).
(function (root) {
    const node = typeof module !== 'undefined' && module.exports
    const fmt = node ? require('./fleet_format') : root.fleet_format
    const { esc, plural, type_icon, type_render, portrait: portrait_url } = node ? require('./ui_helpers') : root.ui_helpers
    const ROLE_LABELS = { logi: 'Logi', links: 'Links', cyno: 'Cyno' }
    const ATTENTION_LABELS = {
        capsule: 'In a pod', off_doctrine: 'Off doctrine', docked: 'Docked', away: 'Not with the fleet', not_in_fleet: 'Signed up, not in fleet',
    }
    // srp_covered is false when SRP has no program for the hull (older backends leave it out: covered).
    const srp_covered = loss => loss.srp_covered !== false
    const SRP_LABELS = { none: 'SRP not filed', pending: 'SRP pending', approved: 'SRP paid', rejected: 'SRP rejected' }
    const pad = n => String(n).padStart(2, '0')

    // One image URL per type (64 px, crisp at 2x for the 20-48 px icons) so the cache serves every use.
    const ship_icon = (type_id, size, extra = '') => type_id
        ? `<img class="fw-icon" src="${type_icon(Number(type_id))}" alt="" width="${size}" height="${size}" decoding="async"${extra}>`
        : `<span class="fw-icon fw-s${size}"></span>`
    const portrait = (character_id, size) => character_id
        ? `<img class="fw-portrait" src="${portrait_url(Number(character_id))}" alt="" width="${size}" height="${size}" decoding="async">`
        : `<span class="fw-portrait fw-s${size}"></span>`
    const render_img = type_id => type_id
        ? `<img class="fw-render" src="${type_render(Number(type_id))}" alt="" decoding="async">` : ''

    // 1.42B, 312M, 48K. A value that rounds up to the next unit reads in it (999.7M is 1.00B, not 1000M).
    function isk(value) {
        const n = Math.round(Number(value) || 0)
        if (n >= 999.5e6) return `${(n / 1e9).toFixed(2)}B`
        if (n >= 999.5e3) return `${Math.round(n / 1e6)}M`
        if (n >= 1e3) return `${Math.round(n / 1e3)}K`
        return String(n)
    }

    function elapsed(since, now = new Date(), { seconds = true } = {}) {
        const s = Math.max(0, Math.floor((now - new Date(since)) / 1000))
        const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60)
        return seconds ? `${h}:${pad(m)}:${pad(s % 60)}` : `${h}:${pad(m)}`
    }

    function until(start, now = new Date()) {
        const s = Math.max(0, Math.round((new Date(start) - now) / 1000))
        const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60)
        return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`
    }

    const eve_clock = fmt.eve_time

    function duration(seconds) {
        const h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60)
        return h ? `${h}h ${pad(m)}m` : `${m}m`
    }

    const fit_label = name => String(name || '').replace(/^\[[^\]]*\]\s*/, '')
    const fleet_title = row => row.doctrine || `${row.type_label} fleet`

    // ------------------------------------------------------------ small parts

    // Every clickable thing is a real button carrying its command and the ids it acts on.
    function button(command, label, { primary = false, quiet = false, id = null, key = null, disabled = false, aria = null, title = null } = {}) {
        const cls = primary ? ' eve-button--primary' : quiet ? ' fw-button--quiet' : ''
        return `<button class="eve-button fw-button${cls}" data-interactive data-fleet-command="${command}"${id != null ? ` data-id="${Number(id)}"` : ''}${key ? ` data-key="${esc(key)}"` : ''}${disabled ? ' disabled' : ''}${aria ? ` aria-label="${esc(aria)}"` : ''}${title ? ` title="${esc(title)}"` : ''}>${esc(label)}</button>`
    }
    const section = (label, aside = '', tone = '') => `<div class="fw-section${tone ? ` fw-section--${tone}` : ''}"><span>${esc(label)}</span>${aside ? `<span class="fw-section__aside">${esc(aside)}</span>` : ''}</div>`
    const live_clock = since => `<span class="fw-live" data-since="${esc(since)}">${elapsed(since)}</span>`
    // The fleet clock: HH:MM:SS to the start, then fleet-red and counting up (fleets.js ticks it).
    const fleet_clock = (iso, big = false) => {
        const c = fmt.clock(iso)
        return `<span class="fw-clock${big ? ' fw-clock--big' : ''}${c.started ? ' is-started' : ''}" data-clock="${esc(iso)}">${esc(c.text)}</span>`
    }
    // EVE time and the pilot's local time together; local is coloured by their hour, with the word for it.
    const when = iso => {
        const local = fmt.local_time(iso)
        return `<span class="fw-when">${eve_clock(iso)} EVE <span class="fw-local ${local.band}" title="${local.word}">${local.text} local</span></span>`
    }
    const destination_button = (system_id, label = 'Set destination') => system_id
        ? button('fleet:destination', label, { id: system_id, aria: `${label} in EVE` }) : ''

    // ------------------------------------------------------------ Fleet tab: member, live

    function fleet_header(v, right) {
        const f = v.fleet, c = v.counts
        // fc_alt_name: the FC runs the fleet in game on another character (older backends send none).
        const fc = f.fc_name ? `FC ${f.fc_name}${f.fc_alt_name ? ` as ${f.fc_alt_name}` : ''}` : 'No FC'
        const bits = [fc, f.type_label]
        if (f.live && c) bits.push(plural(c.in_fleet, 'pilot'), `${plural(c.kills, 'kill')} / ${c.losses} lost`)
        return `<section class="fw-head" aria-label="Fleet">
                ${portrait(f.fc_character_id, 36)}
                <span class="fw-title">${esc(f.title)}</span>
                ${right}
                <span class="fw-meta">${esc(bits.join(' · '))}</span>
            </section>`
    }

    function loss_card(v) {
        const loss = v.loss, f = v.fleet
        const srp = loss.srp_filed
            ? '<span class="fw-done">SRP filed ✓</span>'
            : srp_covered(loss) ? button('fleet:srp', 'File SRP', { primary: true, id: loss.killmail_id }) : ''
        const srp_note = loss.srp_filed ? '' : srp_covered(loss) ? ' · killmail ready for SRP' : ' · not covered by SRP'
        const reship = f.location_system_id
            ? button('fleet:destination', `Reship in ${f.location_system_name || 'staging'}`, { id: f.location_system_id }) : ''
        return `<section class="fw-loss" aria-label="Ship lost">
                ${render_img(loss.ship_type_id)}
                <div class="fw-loss__head">
                    <div class="fw-loss__text">
                        <span class="fw-kicker fw-danger">Ship lost · ${eve_clock(loss.killmail_time)} EVE</span>
                        <span class="fw-loss__ship">${esc(loss.ship_name)}</span>
                        <span class="fw-meta">${esc(loss.solar_system_name)} · ${isk(loss.isk_value)} ISK${srp_note}</span>
                    </div>
                    <button class="eve-icon-button fw-close" data-interactive data-fleet-command="fleet:dismiss-loss" data-id="${Number(loss.killmail_id)}" aria-label="Close. SRP stays in Recent" title="Close. SRP stays in Recent"><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 2.5l7 7M9.5 2.5l-7 7"/></svg></button>
                </div>
                <div class="fw-loss__actions">${srp}${reship}</div>
            </section>`
    }

    // Where you are against the fleet: the headline, and where the fleet is underneath it.
    function where_line(v) {
        const f = v.fleet
        const system = f.fc_system_name || f.location_system_name || ''
        if (v.jumps === 0) return { text: `With the fleet in ${system}`, sub: '', warn: false }
        if (v.jumps == null) return { text: system ? `Fleet is in ${system}` : 'Fleet location unknown', sub: '', warn: false }
        return { text: `${plural(v.jumps, 'jump')} behind`, sub: system ? `Fleet is in ${system}` : '', warn: true }
    }

    function fits(v) {
        return v.ships.map(ship => `<div class="fw-row">
                ${ship_icon(ship.ship_type_id, 24)}
                <span class="fw-row__name">${esc(ship.ship_name)} <span class="eve-dim">${esc(ship.role_label)}</span></span>
                ${button('fleet:copy-fit', 'Copy', { quiet: true, id: v.fleet.id, key: ship.key, aria: `Copy ${ship.ship_name} fit` })}
            </div>`).join('')
    }

    function needs_chips(v) {
        return v.needs.map(n => n.kind === 'ship'
            ? `<span class="fw-chip">${ship_icon(n.ship_type_id, 22)}${n.count} ${esc(n.label)}</span>`
            : `<span class="fw-chip fw-chip--text">${n.count} ${esc((ROLE_LABELS[n.label] || n.label).toLowerCase())}</span>`).join('')
    }

    function member_main(v) {
        const you = v.you, f = v.fleet
        const where = where_line(v)
        const ship_line = !you ? ''
            : you.capsule ? '<span class="fw-danger">In a pod · reship, then come back</span>'
            : you.doctrine ? '<span class="eve-dim">✓ Doctrine ship</span>'
            : v.ships.length ? '<span class="fw-warn">Not a doctrine ship</span>' : ''
        const needs = needs_chips(v)
        const route = v.jumps === 0 ? '' : destination_button(f.fc_system_id)
        return `${fleet_header(v, live_clock(f.started_at))}
            ${v.loss ? loss_card(v) : ''}
            <div class="fw-card">
                ${you ? `<div class="fw-you">${ship_icon(you.ship_type_id, 44)}<span class="fw-you__ship">${esc(you.ship_name)}</span><span class="fw-you__who">${esc(you.character_name)}</span>${ship_line}</div>` : ''}
                <div class="fw-where"><span class="fw-where__text"><span${where.warn ? ' class="fw-warn"' : ''}>${esc(where.text)}</span>${where.sub ? `<span class="fw-meta">${esc(where.sub)}</span>` : ''}</span>${route}</div>
            </div>
            ${v.fights && v.fights.latest.fighting ? section('Fighting now') + round_card(v.fights.latest) : ''}
            ${needs ? section('Fleet needs') + `<div class="fw-chips">${needs}</div>` : ''}
            ${v.ships.length ? section('Doctrine fits', 'EFT to clipboard') + fits(v) : ''}`
    }

    // ------------------------------------------------------------ Fleet tab: FC, live

    function fc_head(v, view) {
        const f = v.fleet, c = v.counts
        const chip = (key, label, aside = '') => `<button role="tab" data-interactive data-view="${key}" aria-selected="${view === key}">${esc(label)}${aside ? ` <span class="eve-dim">${esc(aside)}</span>` : ''}</button>`
        return `<section class="fw-fc-head" aria-label="Your fleet">
                <div class="fw-id"><span class="fw-title">${esc(f.title)}</span>${live_clock(f.started_at)}</div>
                <div class="fw-meta">${esc(f.type_label)}${f.fc_system_name ? ` · ${esc(f.fc_system_name)}` : ''} · you are FC</div>
                <div class="fw-stats">
                    <div><span class="fw-stat">${c.in_fleet}</span><span>in fleet</span></div>
                    <div><span class="fw-stat">${c.with_fc}</span><span>with you</span></div>
                    <div><span class="fw-stat">${c.kills}<span class="fw-stat__sep"> / </span>${c.losses}</span><span>kills / losses</span></div>
                </div>
                <div class="fw-chipbar" role="tablist" aria-label="Fleet detail">
                    ${chip('overview', 'Overview')}${chip('pilots', 'Pilots', String(c.in_fleet))}${fights_chip(v, chip)}
                </div>
            </section>`
    }

    function roles_line(roles) {
        if (!roles.length) return ''
        return `<div class="fw-roles">${roles.map(r => r.covered
            ? `<span>${ROLE_LABELS[r.role] || esc(r.role)} ✓</span>`
            : `<span class="fw-warn">No ${(ROLE_LABELS[r.role] || esc(r.role)).toLowerCase()}</span>`).join('')}</div>`
    }

    // The switch for the FC Weapon Timer window (weapon.html), on the FC's Doctrine heading, so they find it
    // without opening Settings. on: the window is up; null when this app has no such window.
    function weapon_timer_toggle(on) {
        if (on == null) return ''
        return `<button class="fw-section__toggle" data-interactive data-window-toggle="fc_weapon" aria-pressed="${!!on}" title="${on ? 'Hide' : 'Show'} the FC Weapon Timer: a weapon fit's ammo ranges and your own reload countdown, in a small strip">Weapon timer</button>`
    }

    function fc_overview(v, ui = {}) {
        const ships = v.ships.map(ship => `<div class="fw-row">
                ${ship_icon(ship.ship_type_id, 24)}
                <span class="fw-row__name">${esc(ship.ship_name)}</span>
                <span class="fw-count${ship.flying < ship.signed_up ? ' fw-warn' : ''}">${ship.flying}<span class="fw-stat__sep"> / </span>${ship.signed_up}</span>
            </div>`).join('')
        const people = v.attention.reduce((n, group) => n + group.names.length, 0)
        const attention = v.attention.map(group => `<div class="fw-attention fw-attention--${esc(group.reason)}">
                <span class="fw-dot" aria-hidden="true"></span>
                <span class="fw-row__name"><span class="fw-attention__label">${esc(ATTENTION_LABELS[group.reason] || group.reason)}</span> <span class="eve-dim">${esc(group.names.join(', '))}</span></span>
            </div>`).join('')
        // A fleet without a doctrine keeps the heading for the switch: the timer takes any fitting.
        const toggle = weapon_timer_toggle(ui.weapon_timer)
        const doctrine = v.ships.length || toggle
            ? `<div class="fw-section"><span>Doctrine</span>${toggle}<span class="fw-section__aside">${v.ships.length ? 'flying / signed up' : 'none set'}</span></div>` : ''
        return doctrine + (v.ships.length ? ships + roles_line(v.roles) : '')
            + section('Needs a nudge', people ? plural(people, 'pilot') : '')
            + (attention || '<div class="fw-quiet">Everyone is in a doctrine ship with the fleet.</div>')
    }

    function fc_pilots(v) {
        const groups = []
        for (const pilot of v.pilots) {
            let group = groups.find(g => g.system === pilot.solar_system_name)
            if (!group) groups.push(group = { system: pilot.solar_system_name, here: pilot.solar_system_id === v.fleet.fc_system_id, pilots: [] })
            group.pilots.push(pilot)
        }
        return groups.map(group => section(`${group.system}${group.here ? ' · with you' : ''}`, String(group.pilots.length))
            + group.pilots.map(p => {
                const tag = p.capsule ? '<span class="fw-tag fw-danger">in pod</span>'
                    : !p.doctrine && v.ships.length ? '<span class="fw-tag fw-warn">off doctrine</span>'
                    : p.docked ? '<span class="fw-tag">docked</span>' : '<span></span>'
                return `<div class="fw-pilot">
                    ${portrait(p.character_id, 22)}
                    <span class="fw-row__name">${esc(p.character_name)}</span>
                    ${tag}
                    <span title="${esc(p.ship_name)}">${ship_icon(p.ship_type_id, 22, ` title="${esc(p.ship_name)}"`)}</span>
                </div>`
            }).join('')).join('') || '<div class="fw-quiet">Nobody in fleet yet.</div>'
    }

    function isk_summary(c) {
        const total = c.isk_destroyed + c.isk_lost
        const pct = total ? Math.round(c.isk_destroyed / total * 100) : 0
        return `<div class="fw-stats fw-stats--two">
                <div><span class="fw-stat">${isk(c.isk_destroyed)}</span><span>destroyed · ${plural(c.kills, 'ship')}</span></div>
                <div><span class="fw-stat">${isk(c.isk_lost)}</span><span>lost · ${plural(c.losses, 'ship')}</span></div>
            </div>
            ${total ? `<div class="fw-efficiency" role="img" aria-label="ISK efficiency ${pct} percent"><span class="fw-efficiency__bar"><span data-pct="${pct}"></span></span><span class="eve-dim">${pct}%</span></div>` : ''}`
    }

    // ------------------------------------------------------- Fights: the fleet's engagements

    const round_name = r => r.kind === 'round' ? `Engagement ${r.number}` : 'Skirmish'
    const round_span = r => eve_clock(r.start) === eve_clock(r.end) ? eve_clock(r.start) : `${eve_clock(r.start)}–${eve_clock(r.end)}`

    // The Kills chip becomes Fights once the fleet has a round; it names the round being fought.
    function fights_chip(v, chip) {
        const c = v.counts
        if (!v.fights) return chip('kills', 'Kills', `${c.kills} / ${c.losses}`)
        const latest = v.fights.latest
        return chip('kills', 'Fights', latest.fighting ? round_name(latest).replace('Engagement ', 'E') : `${c.kills} / ${c.losses}`)
    }

    function round_bars(bins) {
        const peak = bins.reduce((most, [k, l]) => Math.max(most, k, l), 1)
        return `<div class="fw-round__bars" aria-hidden="true">${bins.map(([k, l]) => `<span>
                <span class="fw-round__up"><span data-h="${Math.round(k / peak * 100)}"></span></span>
                <span class="fw-round__down"><span data-h="${Math.round(l / peak * 100)}"></span></span>
            </span>`).join('')}</div>`
    }

    function efficiency(pct) {
        return pct == null ? '' : `<div class="fw-efficiency" role="img" aria-label="ISK efficiency ${pct} percent"><span class="fw-efficiency__bar"><span data-pct="${pct}"></span></span><span class="eve-dim">${pct}%</span></div>`
    }

    // The round being fought (or the last one), in full.
    function round_card(r) {
        const span = r.fighting ? `${eve_clock(r.start)} → now · ${r.minutes} min` : `${eve_clock(r.start)}–${eve_clock(r.end)} · ${r.minutes} min`
        const vs = r.hostiles.map(h => `${h.name} ${h.pilots}`).join(' · ')
        return `<section class="fw-round${r.fighting ? ' is-fighting' : ''}" aria-label="${esc(round_name(r))}">
                <div class="fw-round__head"><span class="fw-round__name">${r.fighting ? '<span class="fw-round__dot" aria-hidden="true"></span>' : ''}${esc(round_name(r))}</span><span class="eve-dim">${esc(span)}</span></div>
                <div class="fw-stats fw-stats--two">
                    <div><span class="fw-stat fw-kill-text">${isk(r.isk_destroyed)}</span><span>destroyed · ${plural(r.kills, 'ship')}</span></div>
                    <div><span class="fw-stat fw-danger">${isk(r.isk_lost)}</span><span>lost · ${plural(r.losses, 'ship')}</span></div>
                </div>
                ${efficiency(r.efficiency)}
                ${r.bins ? round_bars(r.bins) : ''}
                <span class="eve-dim fw-round__vs">${esc([vs ? `vs ${vs}` : '', r.systems.join(', ')].filter(Boolean).join(' · '))}</span>
            </section>`
    }

    function earlier_rounds(rounds) {
        if (!rounds.length) return ''
        return section('Earlier', 'kills / losses · eff.') + rounds.map(r => `<div class="fw-row fw-round-row${r.kind === 'round' ? '' : ' is-skirmish'}">
                <span class="fw-row__name">${esc(round_name(r))} <span class="eve-dim">${round_span(r)}${r.hostiles.length ? ` · ${esc(r.hostiles.map(h => h.name).join(', '))}` : ''}</span></span>
                <span class="fw-count">${r.kills} / ${r.losses}</span>
                <span class="fw-count eve-dim">${r.kind !== 'round' || r.efficiency == null ? '' : `${r.efficiency}%`}</span>
            </div>`).join('')
    }

    function fc_kills(v) {
        if (v.fights) return fights_view(v)
        return feed_view(v)
    }

    function fights_view(v) {
        // Pods add to the ISK but not to the fight's story: newest ships only.
        const ships = { ...v, feed: v.feed.filter(k => !k.capsule) }
        return `<div class="fw-gap"></div>${round_card(v.fights.latest)}${feed_rows(ships, 4)}${earlier_rounds(v.fights.earlier)}`
    }

    function feed_rows(v, limit = Infinity) {
        const rows = v.feed.slice(0, limit).map(k => {
            const loss = k.outcome === 'loss'
            const who = loss ? k.victim_name : `${k.solar_system_name}`
            const sub = loss ? `${k.solar_system_name} · ${k.capsule ? 'pod' : 'ship'} lost` : `${plural(k.fleet_pilots, 'pilot')} on it${k.victim_name ? ` · ${k.victim_name}` : ''}`
            return `<div class="fw-kill${loss ? ' fw-kill--loss' : ''}">
                <span class="fw-kill__time">${eve_clock(k.killmail_time)}</span>
                ${ship_icon(k.ship_type_id, 26)}
                <span class="fw-kill__text"><span><span class="${loss ? 'fw-danger' : 'fw-kill-text'}">${loss ? 'Loss' : 'Kill'}</span> <span class="fw-row__name">${esc(k.ship_name || 'Unknown')}</span></span><span class="fw-meta">${esc(loss ? `${who} · ${k.solar_system_name}` : sub)}</span></span>
                <span class="fw-count">${isk(k.isk_value)}</span>
            </div>`
        }).join('')
        return `${section('Newest first', 'EVE time')}${rows || '<div class="fw-quiet">No kills or losses yet.</div>'}`
    }

    function feed_view(v) {
        return `<div class="fw-gap"></div>${isk_summary(v.counts)}${feed_rows(v)}`
    }

    // Window at its minimum size: the count, the doctrine bars and one line for who needs a nudge.
    function fc_compact(v) {
        const c = v.counts
        const people = v.attention.reduce((n, group) => n + group.names.length, 0)
        const gaps = v.roles.filter(r => !r.covered).map(r => `no ${(ROLE_LABELS[r.role] || r.role).toLowerCase()}`)
        const reasons = v.attention.map(g => `${g.names.length} ${(ATTENTION_LABELS[g.reason] || g.reason).toLowerCase()}`).concat(gaps)
        const bars = v.ships.map(ship => {
            const pct = ship.signed_up ? Math.min(100, Math.round(ship.flying / ship.signed_up * 100)) : 100
            const short = ship.flying < ship.signed_up
            return `<div class="fw-bar-row">
                ${ship_icon(ship.ship_type_id, 20)}
                <span class="fw-bar"><span class="${short ? 'fw-bar--short' : ''}" data-pct="${pct}"></span></span>
                <span class="fw-count${short ? ' fw-warn' : ''}">${ship.flying}/${ship.signed_up}</span>
            </div>`
        }).join('')
        return `<div class="fw-compact-count"><span class="fw-stat fw-stat--big">${c.in_fleet}</span><span class="eve-dim">in fleet · ${c.with_fc} with you</span><span class="fw-compact-kl">${c.kills} / ${c.losses}</span></div>
            <div class="fw-bars">${bars}</div>
            ${people || gaps.length ? `<div class="fw-compact-alert"><span class="fw-warn">!</span> <span>${people ? `${plural(people, 'pilot')} ${people === 1 ? 'needs' : 'need'} attention` : 'Roles missing'}</span> <span class="eve-dim">${esc(reasons.join(' · '))}</span></div>` : ''}`
    }

    // ------------------------------------------------------------ Fleet tab: wrap-up, form-up, pre-flight, next

    function wrapup_main(v, next) {
        const f = v.fleet, a = v.after_action
        const items = []
        if (!a.aar_link) items.push(`<div class="fw-action"><span>Link the AAR <span class="eve-dim">· no thread yet</span></span>${button('fleet:open-site', 'Add link', { primary: true, id: f.id })}</div>`)
        if (a.losses) items.push(`<div class="fw-action"><span>SRP <span class="eve-dim">· ${a.srp_filed} of ${plural(a.losses, 'loss', 'losses')} filed</span></span>${button('fleet:open-site', 'Review', { quiet: true, id: f.id })}</div>`)
        return `<section class="fw-card fw-wrap" aria-label="Fleet ended">
                <div class="fw-banner">${render_img(v.ships[0] && v.ships[0].ship_type_id)}
                    <div class="fw-banner__text">
                        <span class="fw-kicker">Fleet ended · ${eve_clock(f.ended_at)} EVE</span>
                        <span class="fw-title">${esc(f.title)}</span>
                        <span class="fw-meta">${duration(a.duration_seconds)} · ${plural(a.pilots, 'pilot')} · you were FC</span>
                    </div>
                </div>
                <div class="fw-wrap__body">
                    ${isk_summary(v.counts)}
                    ${items.length ? section('Wrap up', `${items.length} left`, 'warn') + items.join('') : ''}
                    <div class="fw-wrap__done">${button('fleet:done', 'Done, move to Recent')}</div>
                </div>
            </section>
            ${next ? section('Your next fleet') + next_card(next) : ''}`
    }

    function step(n, title, sub, action = '', done = false) {
        return `<div class="fw-step">
                <span class="fw-step__n${done ? ' is-done' : ''}" aria-hidden="true">${done ? '✓' : n}</span>
                <span class="fw-step__title">${title}</span>
                <span class="fw-step__action">${action}</span>
                <span class="fw-meta">${sub}</span>
            </div>`
    }

    function picked_ship(v) {
        return v.ships.find(ship => ship.key === v.signed_up_key) || null
    }

    function formup_main(v) {
        const f = v.fleet
        const picked = picked_ship(v)
        const place_id = f.live ? f.fc_system_id : f.location_system_id
        const place = f.live ? f.fc_system_name : (f.location_system_name || f.location_name)
        const jumps = v.jumps == null ? '' : v.jumps === 0 ? 'you are there' : `<span class="fw-warn">${plural(v.jumps, 'jump')}</span> from you`
        const needs = needs_chips(v)
        const clock = f.live ? live_clock(f.started_at) : fleet_clock(f.start_time)
        return `${fleet_header(v, clock)}
            <div class="fw-card">
                <div class="fw-card__head"><span class="fw-card__title">You're not in the fleet yet</span><span class="fw-meta">${v.you ? esc(v.you.character_name) : 'Signed up'}${picked ? ` · as ${esc(picked.ship_name)}` : ''}</span></div>
                ${step(1, `Get to ${esc(place || 'the fleet')}`, jumps || esc(f.location_name || ''), v.jumps === 0 ? '' : destination_button(place_id), v.jumps === 0)}
                ${step(2, picked ? `Board a ${esc(picked.ship_name)}` : 'Pick a ship', picked ? 'fit to clipboard' : 'from the doctrine below',
                    picked ? button('fleet:copy-fit', 'Copy fit', { quiet: true, id: f.id, key: picked.key }) : '')}
                ${step(3, 'X up for an invite', `Fleet chat in game${f.fc_alt_name || f.fc_name ? ` · FC ${esc(f.fc_alt_name || f.fc_name)}` : ''}`)}
            </div>
            ${v.fights && v.fights.latest.fighting ? section('Fighting now') + round_card(v.fights.latest) : ''}
            ${needs ? section('Fleet needs') + `<div class="fw-chips">${needs}</div>` : ''}
            ${picked ? '' : picks(v)}`
    }

    function check(ok, label, sub, action = '') {
        return `<div class="fw-check">
                <span class="fw-check__mark${ok ? ' is-ok' : ''}" aria-hidden="true">${ok ? '✓' : ''}</span>
                <span class="fw-row__name">${esc(label)} <span class="${ok ? 'eve-dim' : 'fw-warn'}">${esc(sub)}</span></span>
                ${action}
            </div>`
    }

    function prep_main(v) {
        const f = v.fleet
        const signed = v.ships.reduce((n, ship) => n + ship.signed_up, 0)
        // No Discord pre-ping step: the alliance pings once, when the fleet starts (Start fleet).
        const checks = [
            check(!!f.doctrine_name, 'Doctrine', f.doctrine_name || 'not set'),
            check(!!f.location_name, 'Form-up', f.location_name || 'not set'),
        ]
        const ready = [!!f.doctrine_name, !!f.location_name].filter(Boolean).length
        const most = Math.max(1, ...v.ships.map(ship => ship.signed_up))
        const ships = v.ships.map(ship => `<div class="fw-hull">
                ${ship_icon(ship.ship_type_id, 24)}
                <span class="fw-row__name">${esc(ship.ship_name)} <span class="eve-dim">${esc(ship.role_label)}</span></span>
                <span class="fw-bar"><span data-pct="${Math.round(ship.signed_up / most * 100)}"></span></span>
                <span class="fw-count">${ship.signed_up}</span>
            </div>`).join('')
        return `<section class="fw-fc-head" aria-label="Your fleet">
                <div class="fw-id"><span class="fw-title">${esc(f.title)}</span>${fleet_clock(f.start_time, true)}</div>
                <div class="fw-meta">${esc(f.type_label)} · ${when(f.start_time)} · you are FC</div>
            </section>
            ${section('Ready to start', `${ready} of ${checks.length}`)}
            ${checks.join('')}
            ${v.ships.length ? section('Signed up', plural(signed, 'pilot')) + ships + roles_line(v.roles) : '<div class="fw-quiet">No doctrine set yet.</div>'}`
    }

    // "FC <name>", led by an outlined chip naming the tribe group that hosts the fleet.
    function fc_with_group(row) {
        const chip = row.host_group ? `<span class="fw-group-chip">${esc(row.host_group.name)}</span> ` : ''
        return `${chip}FC ${esc(row.fc_name)}`
    }

    function next_card(row, signup = null) {
        return `<button class="fw-next" data-interactive data-open="${Number(row.id)}">
                ${portrait(row.fc_character_id, 36)}
                <span class="fw-next__title">${esc(fleet_title(row))}</span>
                ${fleet_clock(row.start_time)}
                <span class="fw-meta">${when(row.start_time)} · ${fc_with_group(row)}</span>
                ${signup ? `<span class="fw-next__signed">Signed up as ${esc(fit_label(signup.fit_name) || 'a fit')}</span>` : ''}
            </button>`
    }

    // ------------------------------------------------------------ Fleet tab

    // { main, actions, site_id } for the Fleet tab. ui = { fc_view, compact, weapon_timer }: weapon_timer is
    // whether the FC Weapon Timer window is up (null when the app has none).
    function fleet_tab(s, ui = {}) {
        const focus = s.focus || { kind: 'none' }
        const v = focus.fleet
        if (!s.loaded && !v) return { main: '<div class="fw-quiet">Loading…</div>', actions: '', site_id: null }
        if (focus.kind === 'current' && v) {
            if (v.mode === 'fc') {
                if (ui.compact) return { main: fc_compact(v), actions: '', site_id: v.fleet.id, compact: true }
                const view = ['pilots', 'kills'].includes(ui.fc_view) ? ui.fc_view : 'overview'
                const body = view === 'pilots' ? fc_pilots(v) : view === 'kills' ? fc_kills(v) : fc_overview(v, ui)
                return {
                    main: `${v.loss ? loss_card(v) : ''}${fc_head(v, view)}${body}`,
                    actions: button('fleet:refresh-motd', s.busy === 'motd' ? 'Refreshing…' : 'Refresh MOTD', { primary: true, disabled: !!s.busy }),
                    site_id: v.fleet.id,
                }
            }
            return { main: member_main(v), actions: '', site_id: v.fleet.id }
        }
        if (focus.kind === 'wrapup' && v) return { main: wrapup_main(v, s.next), actions: '', site_id: v.fleet.id }
        if (focus.kind === 'formup') return v ? { main: formup_main(v), actions: '', site_id: v.fleet.id } : loading(focus.id)
        if (focus.kind === 'prep') {
            if (!v) return loading(focus.id)
            return {
                main: prep_main(v),
                actions: start_button(s, v),
                site_id: v.fleet.id,
            }
        }
        const next = s.next
        const signup = next && s.signups ? s.signups[next.id] : null
        return {
            main: `<div class="fw-idle"><span class="fw-card__title">You're not in a fleet</span><span class="fw-meta">This fills in by itself when one of your characters joins a fleet, or a fleet you signed up for forms.</span></div>
                ${next ? section(signup ? 'Your next fleet' : 'Next fleet') + next_card(next, signup) : '<div class="fw-quiet">No fleets scheduled.</div>'}
                <button class="eve-link fw-more" data-interactive data-tab="upcoming">See all upcoming fleets</button>`,
            actions: '',
            site_id: next ? next.id : null,
        }
    }

    // Start tracking: the API reads the FC's in-game fleet over ESI and pings Discord.
    const start_button = (s, v) => button('fleet:start', s.busy === 'start' ? 'Starting…' : 'Start fleet', {
        primary: true, id: v.fleet.id, disabled: !!s.busy, title: 'Tracks your in-game fleet and pings Discord',
    })

    const loading = id => ({ main: '<div class="fw-quiet">Loading…</div>', actions: '', site_id: id || null })

    // ------------------------------------------------------------ Upcoming tab

    function list_row(row, s) {
        const live_is_mine = s.live && s.live.id === row.id
        const signup = s.signups ? s.signups[row.id] : null
        const tag = live_is_mine ? '<span class="fw-tag fw-good">you are in</span>'
            : signup ? '<span class="fw-tag fw-gold">signed up</span>'
            : (s.reminders || []).includes(row.id) ? '<span class="fw-tag">reminder on</span>'
            : row.status === 'cancelled' ? '<span class="fw-tag fw-danger">cancelled</span>' : '<span></span>'
        const right = row.live ? '<span class="fw-live-tag">● Live</span>' : fleet_clock(row.start_time)
        return `<button class="fw-list-row${row.status === 'cancelled' ? ' is-cancelled' : ''}" data-interactive data-open="${Number(row.id)}">
                ${portrait(row.fc_character_id, 32)}
                <span class="fw-row__name">${esc(fleet_title(row))} <span class="fleet-type fleet-type--${esc(row.type)}">${esc(row.type_label)}</span></span>
                ${right}
                <span class="fw-meta">${row.live ? 'Live now' : when(row.start_time)} · ${fc_with_group(row)}${row.location ? ` · ${esc(row.location)}` : ''}</span>
                ${tag}
            </button>`
    }

    function list_main(s, list) {
        if (!list.length) return s.loaded === false ? '<div class="fw-quiet">Loading…</div>' : '<div class="fw-quiet">No fleets scheduled.</div>'
        return fmt.group_by_day(list).map(group =>
            section(group.label, String(group.fleets.length), group.label === 'Live now' ? 'live' : '')
            + group.fleets.map(row => list_row(row, s)).join('')).join('')
    }

    function picks(v) {
        if (!v.ships.length) return '<div class="fw-quiet">No doctrine set yet. Ask the FC.</div>'
        const rows = v.ships.map(ship => {
            const on = ship.key === v.signed_up_key
            return `<button class="fw-pick${on ? ' is-on' : ''}" role="radio" aria-checked="${on}" data-interactive data-fleet-command="fleet:sign-up" data-id="${Number(v.fleet.id)}" data-key="${esc(ship.key)}">
                ${ship_icon(ship.ship_type_id, 28)}
                <span class="fw-row__name">${esc(ship.ship_name)} <span class="eve-dim">${esc(ship.role_label)}</span></span>
                <span class="fw-count eve-dim">${ship.signed_up}</span>
            </button>`
        }).join('')
        return section('What will you fly?', 'signed up') + `<div role="radiogroup" aria-label="Pick your ship">${rows}</div>`
    }

    function detail_main(s) {
        const o = s.opened
        const row = o.row
        const v = o.fleet
        const title = v ? v.fleet.title : row ? fleet_title(row) : 'Fleet'
        const crumb = `<nav class="fw-crumb" aria-label="Breadcrumb"><button class="fw-crumb__back" data-interactive data-close aria-label="Back to upcoming fleets"><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M7.5 2.5L4 6l3.5 3.5"/></svg>Upcoming</button><span class="fw-crumb__sep">/</span><span class="fw-crumb__here">${esc(title)}</span></nav>`
        if (!v) return crumb + '<div class="fw-quiet">Loading…</div>'
        if (v.mode === 'fc' && !v.fleet.live) return crumb + prep_main(v)
        const f = v.fleet
        const picked = picked_ship(v)
        const place = f.location_name || f.location_system_name
        const jumps = v.jumps == null ? '' : v.jumps === 0 ? 'You are here' : `${plural(v.jumps, 'jump')} from you`
        return `${crumb}
            ${fleet_header(v, f.live ? live_clock(f.started_at) : fleet_clock(f.start_time))}
            <div class="fw-meta fw-detail-when">${f.live ? 'Live now' : when(f.start_time)}</div>
            ${place ? `<div class="fw-card"><div class="fw-where"><span class="fw-where__text"><span>Form up in ${esc(place)}</span>${jumps ? `<span class="fw-meta">${esc(jumps)}</span>` : ''}</span>${v.jumps === 0 ? '' : destination_button(f.live ? f.fc_system_id : f.location_system_id)}</div></div>` : ''}
            ${picks(v)}
            ${picked ? `<div class="fw-picked"><span class="eve-dim">Signed up as ${esc(picked.ship_name)}</span>${button('fleet:copy-fit', 'Copy fit', { quiet: true, id: f.id, key: picked.key })}</div>` : ''}
            ${f.live ? '' : `<button class="fw-toggle" role="switch" aria-checked="${v.reminder}" data-interactive data-fleet-command="fleet:remind" data-id="${Number(f.id)}"><span class="fw-toggle__box" aria-hidden="true"></span>Remind me 15 min before form-up</button>`}`
    }

    function upcoming_tab(s, list) {
        if (s.opened) {
            const v = s.opened.fleet
            const prep = v && v.mode === 'fc' && !v.fleet.live
            return {
                main: detail_main(s),
                actions: prep ? start_button(s, v) : '',
                site_id: s.opened.id,
            }
        }
        return { main: list_main(s, list), actions: '', site_id: null }
    }

    // ------------------------------------------------------------ Recent tab

    const owes = l => l.srp_status === 'none' && srp_covered(l)
    const srp_label = l => (l.srp_status === 'none' && !srp_covered(l) ? 'No SRP'
        : SRP_LABELS[l.srp_status] + (l.srp_status === 'approved' && l.srp_amount ? ` ${isk(l.srp_amount)}` : ''))

    // Your losses' SRP in one tag: the same state twice reads "No SRP ×2", not "No SRP · No SRP".
    function srp_tag(losses) {
        if (!losses.length) return ''
        const counts = new Map()
        for (const l of losses) counts.set(srp_label(l), (counts.get(srp_label(l)) || 0) + 1)
        const text = [...counts].map(([label, n]) => n > 1 ? `${label} ×${n}` : label).join(' · ')
        const tone = losses.some(owes) ? 'fw-warn' : losses.every(l => l.srp_status === 'approved') ? 'fw-good' : 'eve-dim'
        return `<span class="fw-tag ${tone}" title="${esc(text)}">${esc(text)}</span>`
    }

    // Kills blue, losses red; a zero stays dim so colour only marks what happened.
    const tally = (n, label, tone) => `<span class="${n ? tone : 'eve-dim'}">${label}</span>`

    function recent_row(f) {
        const length = f.ended_at ? duration(Math.round((new Date(f.ended_at) - new Date(f.started_at)) / 1000)) : null
        const who = f.was_fc ? 'you were FC' : f.fc_name ? `FC ${esc(f.fc_name)}` : ''
        const total = (f.isk_destroyed || 0) + (f.isk_lost || 0)
        const pct = total ? Math.round(f.isk_destroyed / total * 100) : null
        const badge = f.type ? ` <span class="fleet-type fleet-type--${esc(f.type)}">${esc(f.type_label)}</span>` : ''
        const bar = pct == null ? ''
            : `<span class="fw-efficiency__bar" role="img" aria-label="ISK efficiency ${pct} percent: ${isk(f.isk_destroyed)} destroyed, ${isk(f.isk_lost)} lost"><span data-pct="${pct}"></span></span><span>${pct}%</span>`
        const srp = srp_tag(f.my_losses)
        return `<button class="fw-list-row fw-recent" data-interactive data-fleet-command="fleet:open-site" data-id="${Number(f.fleet_id)}" title="Open on my.minmatar.org">
                ${portrait(f.fc_character_id, 32)}
                <span class="fw-row__name">${esc(f.title)}${badge}</span>
                ${f.live ? '<span class="fw-live-tag">● Live</span>' : `<span class="fw-count">${tally(f.kills, plural(f.kills, 'kill'), 'fw-kill-text')}<span class="fw-stat__sep"> · </span>${tally(f.losses, `${f.losses} lost`, 'fw-danger')}</span>`}
                <span class="fw-meta">${[`${eve_clock(f.started_at)} EVE`, length, who].filter(Boolean).join(' · ')}</span>
                ${bar || srp ? `<span class="fw-recent__foot">${bar}${srp}</span>` : ''}
            </button>`
    }

    function recent_tab(s) {
        if (!s.recent) return { main: '<div class="fw-quiet">Loading your recent fleets…</div>', actions: '', site_id: null }
        const owed = []
        for (const f of s.recent.fleets) for (const loss of f.my_losses) if (owes(loss)) owed.push({ f, loss })
        const owed_html = owed.map(({ f, loss }) => `<div class="fw-owed">
                ${ship_icon(loss.ship_type_id, 32)}
                <span class="fw-row__name">${esc(loss.ship_name)}</span>
                ${button('fleet:srp', 'File SRP', { primary: true, id: loss.killmail_id })}
                <span class="fw-meta">${esc(fmt.day_label(loss.killmail_time))} · ${isk(loss.isk_value)} ISK · ${esc(f.title)} · ${esc(loss.solar_system_name)}</span>
            </div>`).join('')
        // Grouped by day like Upcoming; group_by_day reads start_time.
        const days = fmt.group_by_day(s.recent.fleets.map(f => ({ ...f, start_time: f.started_at })))
        const rows = days.map(group => section(group.label, String(group.fleets.length), group.label === 'Live now' ? 'live' : '')
            + group.fleets.map(recent_row).join('')).join('')
        return {
            main: `${owed.length ? section('SRP to file', plural(owed.length, 'loss', 'losses'), 'warn') + owed_html : ''}
                ${rows || '<div class="fw-quiet">No fleets in the last 30 days.</div>'}`,
            actions: '',
            site_id: null,
        }
    }

    // ------------------------------------------------------------ chrome

    // Shown on Upcoming and Recent while you are in a live fleet: the way back, and what matters about you.
    function strip(s) {
        const live = s.live
        if (!live) return ''
        const note = live.mode === 'fc' ? '<span class="eve-dim">you are FC</span>'
            : live.you && live.you.capsule ? '<span class="fw-danger">in a pod</span>'
            : live.jumps ? `<span class="fw-warn">${plural(live.jumps, 'jump')} behind</span>` : ''
        return `<button class="fw-strip" data-interactive data-tab="fleet" aria-label="Back to your live fleet, ${esc(live.title)}">
                <span class="fw-strip__dot" aria-hidden="true"></span>
                <span class="fw-strip__title">${esc(live.title)}</span>
                <span class="fw-live fw-live--bare" data-since="${esc(live.started_at)}">${elapsed(live.started_at)}</span>
                ${note}
                <span class="fw-strip__back">Back to fleet ›</span>
            </button>`
    }

    // The status bar's message: a confirmation replaces the sync line for a moment, never sits beside it.
    function status(s, { update = null } = {}) {
        if (s.notice) return `<span class="fw-status fw-status--notice" role="status"><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 6.5l2.2 2.2 4.8-5.2"/></svg>${esc(s.notice)}</span>`
        // The update prompt stays beside an error: a pilot whose old version can't reach the API needs it most.
        if (s.error) return `<span class="fw-status fw-status--error" role="status">${esc(s.error)}</span>${update || ''}`
        const synced = s.synced_at ? `Synced ${eve_clock(s.synced_at)} EVE` : s.loaded ? 'Synced' : 'Connecting…'
        const waiting = !s.synced_at && !s.loaded
        return `<span class="fw-status"><span class="fw-status__dot${waiting ? ' is-waiting' : ''}" aria-hidden="true"></span>${synced}</span>${update || ''}`
    }

    function tabs(s, list) {
        return {
            live: !!s.live,
            upcoming: list.filter(f => f.status !== 'cancelled').length,
            owed: !!(s.recent && s.recent.srp_owed),
        }
    }

    const api = {
        fleet_tab, upcoming_tab, recent_tab, strip, status, tabs,
        isk, elapsed, until, esc, fit_label,
    }
    if (typeof module !== 'undefined' && module.exports) module.exports = api
    else root.fleet_view = api
})(this)
