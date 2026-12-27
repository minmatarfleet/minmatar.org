/**
 * The rows of a timer board (Universe > Timers and a campaign's Timers tab):
 * what is active now, then one section for each EVE day. TimerBoard draws
 * them, and `timer_board_members` keeps them right in the browser.
 */
import type { CampaignTimer, UniverseTimer } from '@dtypes/api.minmatar.org'

export type BoardTimer = Pick<UniverseTimer, 'id' | 'name' | 'structure_type' | 'type_name' | 'system' | 'state' | 'at' | 'repair_ends' | 'repair_known'>
    & Partial<Pick<UniverseTimer, 'type_id' | 'alliance_id' | 'alliance_name' | 'corporation_id' | 'corporation_name' | 'campaign_name' | 'campaign_slug' | 'final' | 'ours' | 'done'>>
    & Partial<Pick<CampaignTimer, 'alliance_ticker'>>

export interface TimerSection {
    /** `active`, or the EVE day as 2026-12-27. */
    id:     string
    timers: BoardTimer[]
}

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR
/** From here on a countdown is in days. */
const DAYS_FROM = 48 * HOUR

/** Later than any date we show. */
const UNKNOWN_LAST = 1e14

const ms = (iso: string) => new Date(iso).getTime()

/** Soonest to repair first, then the ones whose repair time is only our guess. */
export const repair_order = (timer: BoardTimer) => ms(timer.repair_ends) + (timer.repair_known ? 0 : UNKNOWN_LAST)

/** Active now, soonest to repair first; then a section for each EVE day. Repaired timers are left out. */
export function timer_sections(timers: BoardTimer[], now: number = Date.now()): TimerSection[] {
    const active = timers
        .filter((timer) => ms(timer.at) <= now && ms(timer.repair_ends) > now)
        .sort((a, b) => repair_order(a) - repair_order(b))
    const days = new Map<string, BoardTimer[]>()
    timers
        .filter((timer) => ms(timer.at) > now)
        .sort((a, b) => ms(a.at) - ms(b.at))
        .forEach((timer) => {
            const day = new Date(timer.at).toISOString().slice(0, 10)
            days.set(day, [...(days.get(day) ?? []), timer])
        })
    return [
        { id: 'active', timers: active },
        ...[...days].map(([id, rows]) => ({ id, timers: rows })),
    ]
}

/** How many EVE days a section's day is from today: 0 today, 1 tomorrow. */
export const days_from_today = (day: string, now: number = Date.now()): number =>
    Math.round((ms(`${day}T00:00:00Z`) - ms(`${new Date(now).toISOString().slice(0, 10)}T00:00:00Z`)) / DAY)

/** "Orbital Skyhook (Varkesh VI)": the planet is only in the name, and older timers don't have it. */
const SKYHOOK_PLANET = /\(([^()]+)\)\s*$/

/** Where it is: system and planet for a Skyhook, the system for the rest. */
export function timer_place(timer: BoardTimer): string {
    const place = timer.structure_type === 'orbital_skyhook' ? timer.name.match(SKYHOOK_PLANET)?.[1].trim() : undefined
    return place?.toLowerCase().startsWith(timer.system.toLowerCase()) ? place : timer.system
}

/** The structure's own name, or '' for a Skyhook, whose name says only what and where it is. */
export function timer_own_name(timer: BoardTimer): string {
    if (timer.structure_type === 'orbital_skyhook') return ''
    const prefix = `${timer.system} - `
    const name = timer.name.trim()
    return name.toLowerCase().startsWith(prefix.toLowerCase()) ? name.slice(prefix.length) : name
}

/**
 * The parts of a countdown, as [number, unit]. Minutes and seconds while
 * active; days and hours from 48 hours; hours and minutes between, with
 * seconds for the next timer (`seconds`). `timer_board_members` has the same
 * rules for the browser.
 */
export function countdown_units(left: number, { active = false, seconds = false } = {}): [number, 'd' | 'h' | 'm' | 's'][] {
    const rest = Math.max(0, left)
    const s = Math.floor(rest / 1000) % 60
    if (active) return [[Math.floor(rest / MINUTE), 'm'], [s, 's']]
    if (rest >= DAYS_FROM) return [[Math.floor(rest / DAY), 'd'], [Math.floor(rest / HOUR) % 24, 'h']]
    const h = Math.floor(rest / HOUR)
    return [
        ...(h > 0 ? [[h, 'h'] as [number, 'h']] : []),
        [Math.floor(rest / MINUTE) % 60, 'm'],
        ...(seconds ? [[s, 's'] as [number, 's']] : []),
    ]
}

/**
 * The board's Alpine members. Each second: a row whose timer comes out moves
 * to Active now, one whose structure has repaired goes, and the countdowns
 * tick. The same nodes move, so an open row stays open. At EVE midnight the
 * list is loaded again, for its Today and Tomorrow.
 */
export const timer_board_members = `
    interval: null,
    day: '',
    empty: false,
    init() {
        this.day = this.eve_day()
        this.tick()
        this.interval = setInterval(() => this.tick(), 1000)
        this.show_linked()
    },
    destroy() {
        clearInterval(this.interval)
    },
    eve_day() {
        return new Date().toISOString().slice(0, 10)
    },
    /* The pilot's own clock, in its own 12 or 24 hours; only the browser knows it. */
    local_time(at) {
        return this.your_time.replace('~TIME', new Date(at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }))
    },
    /* A link to one timer (#timer-12) opens its row. */
    show_linked() {
        const id = window.location.hash.slice(1)
        if (!id.startsWith('timer-')) return
        const row = document.getElementById(id)
        if (!row || !this.$root.contains(row)) return
        row.open = true
        this.$nextTick(() => row.scrollIntoView({ block: 'center' }))
    },
    units(left, active, seconds) {
        const rest = Math.max(0, left)
        const s = Math.floor(rest / 1000) % 60
        const m = Math.floor(rest / 60000)
        const h = Math.floor(rest / 3600000)
        if (active) return [[m, 'm'], [s, 's']]
        if (h >= 48) return [[Math.floor(h / 24), 'd'], [h % 24, 'h']]
        return [...(h > 0 ? [[h, 'h']] : []), [m % 60, 'm'], ...(seconds ? [[s, 's']] : [])]
    },
    count(row, units) {
        const text = units?.map(([number, unit]) => number + unit).join(' ') ?? this.unknown
        const place = row.querySelector('[data-count]')
        if (place.dataset.count === text) return
        place.dataset.count = text
        place.classList.toggle('is-unknown', !units)
        if (!units) return place.replaceChildren(this.unknown)
        place.replaceChildren(...units.map(([number, unit]) => {
            const part = document.createElement('span')
            const label = document.createElement('small')
            label.textContent = unit
            part.append(String(number), label)
            return part
        }))
    },
    tick() {
        if (this.day !== this.eve_day()) {
            this.day = this.eve_day()
            this.$dispatch('structure-timers-changed')
        }
        const now = Date.now()
        const active = this.$root.querySelector('[data-section=active]')
        const rows = () => [...this.$root.querySelectorAll('[data-timer]')]
        rows().forEach((row) => {
            if (Date.parse(row.dataset.repairs) <= now && Date.parse(row.dataset.at) <= now) return row.remove()
            if (Date.parse(row.dataset.at) > now || active.contains(row)) return
            const after = [...active.querySelectorAll('[data-timer]')].find((other) => Number(other.dataset.order) > Number(row.dataset.order))
            active.querySelector('[data-rows]').insertBefore(row, after ?? null)
        })
        const sections = [...this.$root.querySelectorAll('[data-section]')]
        sections.forEach((section) => { section.hidden = !section.querySelector('[data-timer]') })
        const days = sections.filter((section) => section !== active && !section.hidden)
        days.forEach((section, index) => section.classList.toggle('is-first', index === 0))
        const next = active.hidden ? days[0]?.querySelector('[data-timer]') : null
        rows().forEach((row) => {
            const out = active.contains(row)
            row.classList.toggle('is-lit', out || row === next)
            if (out && !('known' in row.dataset)) return this.count(row, null)
            this.count(row, this.units(Date.parse(out ? row.dataset.repairs : row.dataset.at) - now, out, row === next))
        })
        this.empty = active.hidden && !days.length
    },
`
