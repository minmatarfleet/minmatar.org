/**
 * After action reports on the fleet page (docs/fleets/after-action-reports.md):
 * what the editor holds, what it sends, and how the words render.
 */
import type { FleetAar, FleetAarRequest, FleetFightRound, FleetFights, FleetKills } from '@helpers/api.minmatar.org/fleets'
import { query_string } from '@helpers/string'

export const PARTIAL = '/partials/fleet_aar_component/'
export const BATTLE_REPORT_PARTIAL = '/partials/fleet_aar_battle_report_component/'
/** The side panel's battle report, swapped when one is made. */
export const BATTLE_REPORT_ID = 'fleet-aar-battle-report'

/** The dialog that picks fights; `editor` puts the report in the open editor instead of opening it. */
export const battle_report_url = (translatePath: (path: string) => string, fleet_id: number, editor = false) =>
    `${translatePath(BATTLE_REPORT_PARTIAL)}?${query_string({ fleet_id, ...(editor && { editor: 1 }) })}`

/** Screenshots are scaled to fit this, then sent as JPEGs under the API's 5 MB. */
const IMAGE_MAX_SIDE = 2560
const IMAGE_MAX_BYTES = 5 * 1024 * 1024
export const IMAGES_MAX = 10
/** The API's caps on a report's moments and on each list of learnings. */
const MOMENTS_MAX = 60
const LINES_MAX = 30

/** A fleet's rounds; its skirmishes when it had nothing bigger. */
export function main_fights(fights: Pick<FleetFights, 'rounds'>): FleetFightRound[] {
    const rounds = fights.rounds.filter((round) => round.kind === 'round')
    return rounds.length > 0 ? rounds : fights.rounds
}

/** Our share of what died, 0 to 100, by ships; null when nothing did. */
export function killed_share(killed: number, lost: number): number | null {
    return killed + lost > 0 ? Math.round(100 * killed / (killed + lost)) : null
}

/** The most expensive ships we killed. */
export function largest_kills(fleet_kills: Pick<FleetKills, 'killmails'>, count = 4): FleetKills['killmails'] {
    return fleet_kills.killmails
        .filter((killmail) => killmail.outcome === 'kill' && !killmail.is_capsule && killmail.victim_ship_type_id)
        .sort((a, b) => b.isk_value - a.isk_value)
        .slice(0, count)
}

const escape_regexp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const escape_html = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

/**
 * "@Ann Lee" as a highlighted name, in Markdown the page then sanitises.
 * The longest names first, so "@Ann Lee" is never "@Ann" with a word after.
 */
export function highlight_mentions(text: string, names: string[]): string {
    if (names.length === 0) return text
    const ordered = [...names].sort((a, b) => b.length - a.length).map(escape_regexp)
    return text.replace(
        new RegExp(`@(${ordered.join('|')})(?![\\p{L}\\p{N}_])`, 'gu'),
        (_, name) => `<span class="aar-mention">${escape_html(name)}</span>`,
    )
}

const text_of = (value: unknown) => typeof value === 'string' ? value : ''
const list_of = (value: unknown) => Array.isArray(value) ? value : []

/** The editor's JSON as the API's request; null when it isn't the editor's. */
export function read_report(json: string, post: boolean): FleetAarRequest | null {
    let report: any
    try {
        report = JSON.parse(json)
    } catch {
        return null
    }
    if (!report || typeof report !== 'object' || Array.isArray(report)) return null
    return {
        title: text_of(report.title),
        prologue: text_of(report.prologue),
        moments: list_of(report.moments).map((moment) => ({
            at: text_of(moment?.at),
            time: text_of(moment?.time),
            text: text_of(moment?.text),
            auto: moment?.auto === true,
        })),
        went_well: list_of(report.went_well).map(text_of),
        next_time: list_of(report.next_time).map(text_of),
        closing: text_of(report.closing),
        battle_report: report.battle_report !== false,
        image_ids: list_of(report.image_ids).filter(Number.isInteger),
        editor: text_of(report.editor),
        loaded: text_of(report.loaded),
        post,
    }
}

export interface EditorUrls {
    /** POST {size}: a signed link for one screenshot. */
    image: string
}

export interface EditorWords {
    image_failed:   string
    image_type:     string
    image_max:      string
    not_saved:      string
}

/** What the editor starts from. Each list ends with an empty line to type in. */
export function editor_state(report: FleetAar) {
    return {
        title: report.title,
        prologue: report.prologue,
        moments: report.moments.map((moment, index) => ({ ...moment, key: index })),
        went_well: [...report.went_well, ''],
        next_time: [...report.next_time, ''],
        closing: report.closing,
        battle_report: true,
        images: report.images,
        loaded: report.saved_in,
        posted: Boolean(report.posted_at),
        pilots: report.pilots.map((pilot) => pilot.character_name),
    }
}

/**
 * The editor's Alpine scope. A string, like the page's other inline scopes:
 * a factory in a script would not exist yet on a soft navigation.
 */
export function editor_scope(report: FleetAar, urls: EditorUrls, words: EditorWords): string {
    return `{
        ...${JSON.stringify(editor_state(report))},
        words: ${JSON.stringify(words)},
        // This page's own id: the API refuses a save over another editor's.
        editor: Math.random().toString(36).slice(2) + Date.now().toString(36),
        post: false,
        saving: false,
        again: false,
        dirty: false,
        uploading: 0,
        image_error: '',
        next_key: ${report.moments.length},
        timer: 0,
        field: null,
        naming: { open: false, from: 0, text: '', active: 0, top: 0 },
        get body() {
            return JSON.stringify({
                title: this.title,
                prologue: this.prologue,
                moments: this.moments.filter((moment) => this.timed(moment)).map(({ at, time, text, auto }) => ({ at, time, text, auto })),
                went_well: this.went_well.filter((line) => line.trim()),
                next_time: this.next_time.filter((line) => line.trim()),
                closing: this.closing,
                battle_report: this.battle_report,
                image_ids: this.images.map((image) => image.id),
                editor: this.editor,
                loaded: this.loaded,
            })
        },
        timed(moment) { return /^([01]\\d|2[0-3]):[0-5]\\d$/.test(moment.time) },
        // Words without a time aren't saved: the row says so, and Post waits.
        untimed(moment) { return moment.text.trim() !== '' && !this.timed(moment) },
        get ready() { return this.prologue.trim() !== '' && this.uploading === 0 && !this.moments.some((moment) => this.untimed(moment)) },
        init() {
            this.$watch('body', () => {
                this.dirty = true
                clearTimeout(this.timer)
                if (!this.posted) this.timer = setTimeout(() => this.send(false), 1500)
            })
        },
        destroy() { clearTimeout(this.timer) },
        send(post) {
            clearTimeout(this.timer)
            if (post && !this.ready) return
            if (post) this.post = true
            // One save at a time; the next takes everything typed since.
            this.again = this.saving
            if (this.saving) return
            this.saving = true
            this.dirty = false
            this.$nextTick(() => htmx.trigger(this.$refs.form, 'save'))
        },
        sent(event) {
            this.saving = false
            const refused = event.detail.successful && this.$refs.status.querySelector('[role=alert]')
            if (event.detail.successful && !refused) {
                if (this.again) this.send(this.post)
                return
            }
            this.again = false
            this.dirty = true
            this.post = false
            if (refused) return
            // No answer: say so, and try a draft again.
            const alert = document.createElement('span')
            alert.setAttribute('role', 'alert')
            alert.textContent = this.words.not_saved
            this.$refs.status.replaceChildren(alert)
            if (!this.posted) this.timer = setTimeout(() => this.send(false), 15000)
        },
        add_moment() {
            if (this.moments.length >= ${MOMENTS_MAX}) return
            this.moments.push({ at: '', time: this.moments.at(-1)?.time ?? '', label: '', text: '', auto: false, key: this.next_key++ })
            this.$nextTick(() => {
                const times = this.$root.querySelectorAll('[data-moment-time]')
                times[times.length - 1]?.select()
            })
        },
        tidy_time(moment) {
            const digits = moment.time.replace(/\\D/g, '')
            if (digits.length === 3 || digits.length === 4) moment.time = digits.padStart(4, '0').replace(/(..)(..)/, '$1:$2')
        },
        grow(list) { if (list.at(-1)?.trim() && list.length < ${LINES_MAX}) list.push('') },
        next_line(event, list, index) {
            if (this.naming.open) return
            event.preventDefault()
            this.grow(list)
            // At once when the line is there, so fast typing lands in it.
            const lines = event.target.closest('ul')
            const focus = () => lines.querySelectorAll('textarea')[index + 1]?.focus()
            if (lines.querySelectorAll('textarea').length > index + 1) focus()
            else this.$nextTick(focus)
        },
        put(text, from, to, caret) {
            this.field.focus()
            this.field.setRangeText(text, from, to, 'end')
            if (caret !== undefined) this.field.setSelectionRange(caret, caret)
            this.field.dispatchEvent(new Event('input', { bubbles: true }))
        },
        use_field() {
            this.field = this.field?.isConnected ? this.field : this.$root.querySelector('[data-words]')
            return this.field
        },
        bold() {
            const { selectionStart: from, selectionEnd: to, value } = this.use_field()
            const chosen = value.slice(from, to)
            this.put('**' + chosen + '**', from, to, chosen ? undefined : from + 2)
        },
        heading() {
            const { selectionStart: from, value } = this.use_field()
            const line = value.lastIndexOf('\\n', from - 1) + 1
            if (!value.slice(line).startsWith('### ')) this.put('### ', line, line, from + 4)
        },
        mention() {
            const { selectionStart: from, selectionEnd: to, value } = this.use_field()
            this.put((from > 0 && !/\\s/.test(value[from - 1]) ? ' ' : '') + '@', from, to)
        },
        look_for_name(target) {
            if (!target.matches('[data-words]')) return
            this.field = target
            const typed = target.value.slice(0, target.selectionStart).match(/(?:^|[\\s(])@([^@\\n]{0,37})$/)
            this.naming.open = Boolean(typed)
            if (!typed) return
            this.naming.text = typed[1].toLowerCase()
            this.naming.from = target.selectionStart - typed[1].length
            this.naming.active = 0
            this.naming.top = target.getBoundingClientRect().bottom - this.$refs.words.getBoundingClientRect().top
            if (this.names.length === 0) this.naming.open = false
        },
        get names() {
            const { text } = this.naming
            const starts = this.pilots.filter((name) => name.toLowerCase().startsWith(text))
            return [...starts, ...this.pilots.filter((name) => !starts.includes(name) && name.toLowerCase().includes(text))].slice(0, 6)
        },
        name_key(event) {
            if (!this.naming.open) return
            const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
            if (step) this.naming.active = (this.naming.active + step + this.names.length) % this.names.length
            else if (event.key === 'Enter' || event.key === 'Tab') this.pick_name(this.names[this.naming.active])
            else if (event.key === 'Escape') this.naming.open = false
            else return
            event.preventDefault()
            event.stopPropagation()
        },
        pick_name(name) {
            const { value, selectionStart: to } = this.field
            this.put(name + (value[to] === ' ' ? '' : ' '), this.naming.from, to)
            this.naming.open = false
        },
        async add_images(input) {
            const files = [...input.files]
            input.value = ''
            this.image_error = ''
            for (const file of files) {
                if (this.images.length >= ${IMAGES_MAX}) { this.image_error = this.words.image_max; break }
                if (!file.type.startsWith('image/')) { this.image_error = this.words.image_type; continue }
                this.uploading++
                try {
                    this.images.push(await this.upload(file))
                } catch (error) {
                    this.image_error = error.message || this.words.image_failed
                } finally {
                    this.uploading--
                }
            }
        },
        async upload(file) {
            const failed = () => new Error(this.words.image_failed)
            const bitmap = await createImageBitmap(file).catch(() => { throw new Error(this.words.image_type) })
            const scale = Math.min(1, ${IMAGE_MAX_SIDE} / Math.max(bitmap.width, bitmap.height))
            const canvas = document.createElement('canvas')
            canvas.width = Math.round(bitmap.width * scale)
            canvas.height = Math.round(bitmap.height * scale)
            canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
            let jpeg = null
            for (const quality of [0.88, 0.75, 0.6]) {
                jpeg = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
                if (jpeg && jpeg.size <= ${IMAGE_MAX_BYTES}) break
            }
            if (!jpeg) throw failed()
            const answer = await fetch(${JSON.stringify(urls.image)}, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ size: jpeg.size }),
            }).catch(() => { throw failed() })
            const link = await answer.json().catch(() => ({}))
            if (!answer.ok) throw new Error(link.detail || this.words.image_failed)
            const sent = await fetch(link.url, { method: 'PUT', headers: { 'Content-Type': link.content_type }, body: jpeg }).catch(() => { throw failed() })
            if (!sent.ok) throw failed()
            return { id: link.id, url: URL.createObjectURL(jpeg) }
        },
    }`
}
