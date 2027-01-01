import type { CapitalPilotList } from '@dtypes/api.minmatar.org'

/** A tracked group's capital pilots (StandingCapitals). Everyone and everything here is invented. */
const NAMES = ['Cassel Brightmoor', 'Halian Amarrin', 'Imre Odrin', 'Jorik Kestre', 'Jorik Thane', 'Kasur Ardoi', 'Sera Kestre', 'Sera Thane', 'Oren Dalour', 'Oren Castell', 'Yven Brightmoor', 'Brann Orsen', 'Mira Dalour', 'Tash Kirran', 'Ulla Vane', 'Vero Lint', 'Wick Amsel', 'Zane Orrin']
const HULLS = [[485], [485, 547], [485, 1538], [547, 659], [485, 659, 30], [485, 4594]]

const now = new Date()
const month = `${now.toISOString().slice(0, 7)}-01`
const days_ago = (days: number): string => new Date(now.getTime() - days * 86_400_000).toISOString()

type Pilot = CapitalPilotList['pilots'][number]
const pilot = (index: number, name: string, fields: Partial<Pilot> = {}): Pilot => ({
    character_id: 95000100 + index,
    name,
    corporation_name: index % 3 ? 'Northlight Yards' : 'Argent Vigil',
    alliance_id: 110,
    alliance_name: 'Glass Lantern',
    hulls: HULLS[index % HULLS.length],
    status: 'active',
    last_active_month: month,
    last_capital_at: days_ago(20 + index),
    time_zone: index % 4 ? 'EU' : 'US',
    ...fields,
})
const scout = { character_id: 634915984, character_name: 'Rurik Holt' }

export const tracked: CapitalPilotList = {
    alliance_id: 110,
    name: 'Glass Lantern',
    partial: false,
    synced_on: month,
    pilots: [...NAMES.map((name, index) => pilot(index, name)), pilot(30, 'Old Hand', { status: 'inactive', last_active_month: '2025-02-01' })],
    moved_on: [pilot(31, 'Gone Elsewhere', { alliance_id: 111, alliance_name: 'Somewhere Else' })],
    scouted: [
        { count: 14, system_name: 'Siseide', at: days_ago(1), fleet_id: 3871, fleet_name: 'Hold the Fortizar', scout },
        { count: 11, system_name: 'Auga', at: days_ago(4), fleet_id: 3811, fleet_name: 'Clear the Siseide plex', scout: null },
    ],
}
export const still_loading: CapitalPilotList = { ...tracked, partial: true, pilots: tracked.pilots.slice(0, 3), moved_on: [], scouted: [] }
