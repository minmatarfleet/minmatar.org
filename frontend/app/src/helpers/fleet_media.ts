/**
 * Share the fight on the fleet page (docs/fleets/share-the-fight.md): the
 * dialogs' links, what their Alpine scopes do, and the words for a refusal.
 */
import type { FleetMedia } from '@helpers/api.minmatar.org/fleets'
import { get_player_icon } from '@helpers/eve_image'
import { upload_method } from '@helpers/image_upload'
import { query_string } from '@helpers/string'

export type ShareView = 'video' | 'log' | 'screenshots'
export const SHARE_VIEWS: ShareView[] = ['video', 'log', 'screenshots']

export const RECORDING_GUIDE = '/learning/guides/record-a-fight/'
export const LOGS_FOLDER = 'Documents\\EVE\\logs\\Gamelogs'
export const SCREENSHOTS_FOLDER = 'Documents\\EVE\\capture\\Screenshots'

/** Logs in one press: the API analyzes each, at most 20 a minute. */
export const LOGS_MAX = 10
/** Every log of one press together, zipped and in base64. */
const LOGS_MAX_BYTES = 7 * 1024 * 1024
/** The API's limit on a pilot's screenshots of one fleet. */
export const SCREENSHOTS_MAX = 30

/** Sent when some logs were saved before one was refused: how many, from the first. */
export const LOGS_SENT = 'fleet-logs-sent'

type TranslatePath = (path: string) => string
type Translate = (key: any) => string

export const how_url = (translatePath: TranslatePath): string =>
    translatePath('/partials/fleet_screenshot_how_component/')

export const share_url = (translatePath: TranslatePath, fleet_id: number, view: ShareView): string =>
    `${translatePath('/partials/fleet_share_component/')}?${query_string({ fleet_id, view })}`

export const media_item_url = (translatePath: TranslatePath, fleet_id: number, media_id: number): string =>
    `${translatePath('/partials/fleet_media_item_component/')}?${query_string({ fleet_id, media_id })}`

export const as_share_view = (value: string | null): ShareView | null =>
    SHARE_VIEWS.find((view) => view === value) ?? null

export interface FightTile {
    name:       string;
    line:       string;
    image:      string;
    /** A play icon over the picture. */
    video?:     boolean;
    /** The viewer shared one: a tick instead of the arrow. */
    done?:      boolean;
    href?:      string;
    /** Opens this partial in the site-wide modal instead. */
    modal?:     string;
}

const IMAGES: Record<ShareView, string> = {
    video: '/images/srp-cover-990.jpg',
    log: '/images/combatlog-cover-990.jpg',
    screenshots: '/images/fleets-cover-900.jpg',
}

/** Before and during the fleet: what to capture, and how. */
export const capture_tiles = (t: Translate, translatePath: TranslatePath): FightTile[] => [
    { name: t('fleets.media.video'), line: t('fleets.media.video_how'), image: IMAGES.video, video: true, href: translatePath(RECORDING_GUIDE) },
    { name: t('fleets.media.screenshots'), line: t('fleets.media.screenshots_how'), image: IMAGES.screenshots, modal: how_url(translatePath) },
]

/** After the fleet: what the viewer still can share. Empty when there is nothing left to ask. */
export function share_tiles(t: Translate, translatePath: TranslatePath, media: FleetMedia): FightTile[] {
    if (!media.can_share || !media.asks_me) return []
    const tile = (view: ShareView, done: boolean): FightTile => ({
        name: t(`fleets.media.${view}`),
        line: done ? t('fleets.media.shared') : t(`fleets.media.${view}_line`),
        image: IMAGES[view],
        video: view === 'video',
        done,
        modal: share_url(translatePath, media.fleet_id, view),
    })
    const tiles = [
        tile('video', media.shared_video),
        tile('log', media.shared_log),
        ...(media.can_add_screenshots ? [tile('screenshots', media.shared_screenshots)] : []),
    ]
    return tiles.every(({ done }) => done) ? [] : tiles
}

/** Whether there is anything for the Media tab. */
export const has_media = (media: FleetMedia | null): media is FleetMedia =>
    Boolean(media && (media.videos.length > 0 || media.screenshots.length > 0 || media.combat_logs > 0))

export const counted = (t: Translate, key: 'videos' | 'screenshots' | 'logs', count: number): string =>
    count === 1 ? t(`fleets.media.${key}_count_one`) : t(`fleets.media.${key}_count`).replace('{count}', String(count))

/** "31 of 214 combat logs"; just the count when we don't know how many flew. */
export const logs_title = (t: Translate, { combat_logs, pilots }: Pick<FleetMedia, 'combat_logs' | 'pilots'>): string =>
    pilots >= combat_logs && pilots > 0 ?
        t('fleets.media.logs_of_pilots').replace('{count}', String(combat_logs)).replace('{pilots}', String(pilots)) :
        counted(t, 'logs', combat_logs)

/** The API's own words when it refused (400), else to try again. */
export const media_error = (t: Translate, error: unknown): string =>
    error instanceof Error && error.cause === 400 ? error.message : t('fleets.media.failed')

/**
 * The combat log form's Alpine scope: reads who and when from each file in
 * the browser, and zips it for the post. A string, like the page's other
 * scopes: a factory in a script would not exist yet on a soft navigation.
 */
export function logs_scope(characters: { character_id: number, character_name: string }[], words: Record<'not_a_log' | 'max' | 'too_big' | 'range' | 'submit' | 'submit_one', string>): string {
    const pictures = Object.fromEntries(characters.map(({ character_id, character_name }) => [character_name, get_player_icon(character_id, 64)]))
    return `{
        logs: [],
        next_key: 0,
        reading: 0,
        error: '',
        words: ${JSON.stringify(words)},
        pictures: ${JSON.stringify(pictures)},
        get label() { return this.logs.length === 1 ? this.words.submit_one : this.words.submit.replace('{count}', this.logs.length) },
        async add(files) {
            this.error = ''
            for (const file of [...files]) {
                if (this.logs.length >= ${LOGS_MAX}) { this.error = this.words.max.replace('{count}', ${LOGS_MAX}); break }
                if (this.logs.some((log) => log.file === file.name && log.size === file.size)) continue
                this.reading++
                try {
                    const text = await file.text()
                    const times = [...text.matchAll(/\\[ \\d{4}\\.\\d\\d\\.\\d\\d (\\d\\d:\\d\\d):\\d\\d \\]/g)].map((match) => match[1])
                    if (times.length === 0) { this.error = this.words.not_a_log.replace('{file}', file.name); continue }
                    // The header's first "Listener: Name", whatever the client's language.
                    const name = text.slice(0, 1000).match(/^[^:\\[\\n]+:[ \\t]*(\\S.*?)\\s*$/m)?.[1] ?? file.name
                    const data = await this.zip(file)
                    if (this.logs.reduce((sum, log) => sum + log.data.length, data.length) > ${LOGS_MAX_BYTES}) { this.error = this.words.too_big; break }
                    this.logs.push({
                        key: this.next_key++,
                        file: file.name,
                        size: file.size,
                        name,
                        picture: this.pictures[name] ?? '/images/no_pilot.jpg',
                        range: this.words.range.replace('{from}', times[0]).replace('{to}', times[times.length - 1]),
                        data,
                    })
                } finally {
                    this.reading--
                }
            }
        },
        async zip(file) {
            const zipped = new Uint8Array(await new Response(file.stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer())
            let binary = ''
            for (let start = 0; start < zipped.length; start += 32768)
                binary += String.fromCharCode(...zipped.subarray(start, start + 32768))
            return btoa(binary)
        },
    }`
}

/** The screenshots form's Alpine scope: each file uploads as it is added. */
export function screenshots_scope(upload_endpoint: string, words: Record<'image_failed' | 'image_type' | 'max' | 'submit' | 'submit_one', string>): string {
    return `{
        shots: [],
        uploading: 0,
        error: '',
        words: ${JSON.stringify(words)},
        get label() { return this.shots.length === 1 ? this.words.submit_one : this.words.submit.replace('{count}', this.shots.length) },
        async add(files) {
            this.error = ''
            for (const file of [...files]) {
                if (this.shots.length >= ${SCREENSHOTS_MAX}) { this.error = this.words.max.replace('{count}', ${SCREENSHOTS_MAX}); break }
                this.uploading++
                try {
                    this.shots.push(await this.upload(file))
                } catch (error) {
                    this.error = error.message || this.words.image_failed
                } finally {
                    this.uploading--
                }
            }
        },
        ${upload_method(upload_endpoint)}
    }`
}
