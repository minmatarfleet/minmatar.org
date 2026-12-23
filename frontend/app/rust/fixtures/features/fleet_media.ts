import type { FleetMedia, FleetMediaItem } from '@helpers/api.minmatar.org/fleets'

/** What pilots shared from a finished fleet (docs/fleets/share-the-fight.md). Everything here is invented. */
const PILOTS = [
    { character_id: 2112625428, character_name: 'Arda Vell', ship_name: 'Apocalypse Navy Issue' },
    { character_id: 634915984, character_name: 'Rurik Holt', ship_name: 'Guardian' },
    { character_id: 1056389759, character_name: 'Anja Strell', ship_name: 'Tempest Fleet Issue' },
    { character_id: 92532650, character_name: 'Ilka Danesh of the Very Long Watch', ship_name: 'Devoter' },
    // Not tracked in the fleet.
    { character_id: 1887119586, character_name: 'Tovi Karsk', ship_name: '' },
]
const PICTURES = ['/images/fleets-cover-900.jpg', '/images/srp-cover-990.jpg', '/images/combatlog-cover-990.jpg']

const item = (id: number, fields: Partial<FleetMediaItem>): FleetMediaItem => ({
    id, video_id: '', title: '', url: '', pilot: PILOTS[(id - 1) % PILOTS.length], mine: false, can_remove: false, asked: false, ...fields,
})
const videos = (count: number) => Array.from({ length: count }, (_, index) => item(index + 1, { video_id: 'k3Fq8Zt1xLw', title: `Huola ihub, part ${index + 1}` }))
const screenshots = (count: number) => Array.from({ length: count }, (_, index) => item(101 + index, { url: PICTURES[index % PICTURES.length] }))

export const nothing_shared: FleetMedia = {
    fleet_id: 3809, can_share: true, asks_me: true,
    shared_video: false, shared_log: false, shared_screenshots: false,
    videos: [], screenshots: [], combat_logs: 0, pilots: 214, can_add_screenshots: true,
}
export const plenty_shared: FleetMedia = {
    ...nothing_shared, shared_video: true, videos: videos(6), screenshots: screenshots(24), combat_logs: 31,
}
export const one_of_each: FleetMedia = {
    ...nothing_shared, videos: videos(1), screenshots: screenshots(1), combat_logs: 1, pilots: 0,
}

/** The viewer's characters, for the portraits in the combat log form. */
export const log_characters = [{ character_id: PILOTS[0].character_id, character_name: PILOTS[0].character_name }]

/** An EVE combat log from this pilot, between these times. */
export const log_file = (name: string, from: string, to: string) => new File([
    `------------\n  Gamelog\n  Listener: ${name}\n  Session Started: 2026.12.22 ${from}:00\n------------\n[ 2026.12.22 ${from}:00 ] (combat) hit\n[ 2026.12.22 ${to}:00 ] (combat) hit\n`,
], `${name}.txt`, { type: 'text/plain' })
