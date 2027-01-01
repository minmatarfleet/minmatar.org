// A cancelled fleet shows once on Fleet Schedule (#4230). Like
// FleetScheduleFilters.test.ts, these run the block's Alpine state against a
// fake page; the clicks are in testing/e2e/specs/fleet_schedule.e2e.mjs.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import FleetSchedule from '@components/blocks/FleetSchedule.astro'
import { add_seen, cancelled_mark } from '@helpers/cancelled_fleets'
import type { FleetSchedule as FleetScheduleData } from '@helpers/fetching/fleet_schedule'

type Fleet = FleetScheduleData['fleets'][number]

const KEY = 'fleets.cancelled_seen'
const HOME = 'Home - Station'
const FORWARD = 'Forward - Outpost'
const PLACES = [{ name: HOME, label: 'Home' }, { name: FORWARD, label: 'Forward' }]
const DREADS = { id: 1, code: 'dreads', name: 'Dreads', tribe_id: 3, tribe_name: 'Capitals' }
const MINING = { id: 6, code: 'mining', name: 'Mining', tribe_id: 4, tribe_name: 'Supply' }
const CANCELLED = { status: 'cancelled', cancelled_at: '2027-01-01T10:00:00Z' }

const fleet = (id:number, extra:Record<string, unknown> = {}) => ({
    id,
    type: 'non_strategic',
    status: 'pending',
    cancelled_at: null,
    start_time: new Date(Date.now() + (id + 24) * 3_600_000).toISOString(),
    location: HOME,
    fleet_commander_id: 1,
    fleet_commander_name: 'FC',
    objective: `Fleet ${id}`,
    doctrine_id: null,
    ...extra,
}) as unknown as Fleet

async function render(rest:Fleet[], { next = fleet(1) as Fleet | null, my_group_ids = [] as number[], locations = [] as typeof PLACES } = {}) {
    const container = await AstroContainer.create()
    const schedule = {
        fleets: [...(next ? [next] : []), ...rest], live: [], next, rest,
        doctrines: {}, next_signups: 0, fc_metrics: [], my_group_ids, locations,
    } as FleetScheduleData
    const html = await container.renderToString(FleetSchedule, { props: { schedule } })
    return new DOMParser().parseFromString(html, 'text/html')
}

let address = ''
let stored:Record<string, string> = {}
const new_visit = () => ({ hidden: null as string[] | null, shown: false })
const seen = () => JSON.parse(stored[KEY] ?? '[]')
/** What the browser does when a row comes on screen, or a cancelled fleet's page opens. */
const see = (cancelled:Fleet) => new Function(`return ${add_seen(JSON.stringify(cancelled_mark(cancelled)))}`)()

/** The block's state; the same `visit` again is the page's refresh. */
function open(page:Document, visit = new_visit(), search = '') {
    address = `http://localhost/fleets/upcoming/${search}`
    const source = page.querySelector('[x-data*="picked"]')!.getAttribute('x-data')
    const state = new Function('cancelled_visit', `return (${source})`)(visit)
    state.$nextTick = () => {}
    state.init()
    return state
}
const ids = (state:any, rest:Fleet[]) => rest.filter((_, index) => state.passes(state.rows[index])).map(({ id }) => id)

beforeEach(() => {
    stored = {}
    vi.stubGlobal('localStorage', {
        getItem: (key:string) => stored[key] ?? null,
        setItem: (key:string, value:string) => { stored[key] = value },
    })
    vi.stubGlobal('window', {
        get location() { return new URL(address) },
        history: { state: null, replaceState: (_state:unknown, _title:string, url:URL) => { address = String(url) } },
    })
})
afterEach(() => vi.unstubAllGlobals())

describe('a cancelled fleet', () => {
    const rest = [fleet(2), fleet(3, CANCELLED), fleet(4, CANCELLED)]

    test('shows until it was seen, stays through the refresh, and is gone on the next visit', async () => {
        const page = await render(rest)
        const visit = new_visit()
        const first = open(page, visit)
        expect(ids(first, rest)).toEqual([2, 3, 4])
        expect(first.cancelled_count).toBe(0)

        see(rest[1])
        expect(ids(first, rest)).toEqual([2, 3, 4])
        expect(ids(open(page, visit), rest)).toEqual([2, 3, 4])

        const second = open(page)
        expect(ids(second, rest)).toEqual([2, 4])
        expect(second.count('all')).toBe(2)
        expect(second.cancelled_label).toBe('Show 1 cancelled fleet')
    })

    test('comes back with the button, through the refresh, until the next visit', async () => {
        const page = await render(rest)
        see(rest[1])
        see(rest[2])
        const visit = new_visit()
        const state = open(page, visit)
        expect(state.cancelled_label).toBe('Show 2 cancelled fleets')
        state.toggle_cancelled()
        expect(ids(state, rest)).toEqual([2, 3, 4])
        expect(state.cancelled_label).toBe('Hide cancelled fleets')
        expect(ids(open(page, visit), rest)).toEqual([2, 3, 4])
        state.toggle_cancelled()
        expect(ids(state, rest)).toEqual([2])
        expect(ids(open(page), rest)).toEqual([2])
    })

    test('that arrives with a refresh shows, whatever was hidden before', async () => {
        see(rest[1])
        const visit = new_visit()
        open(await render(rest.slice(0, 2)), visit)
        expect(ids(open(await render(rest), visit), rest)).toEqual([2, 4])
    })

    test('shows once more when it was restored and cancelled again', async () => {
        see(rest[1])
        const again = [rest[0], fleet(3, { ...CANCELLED, cancelled_at: '2027-01-02T10:00:00Z' })]
        expect(ids(open(await render(again)), again)).toEqual([2, 3])
    })

    test('is forgotten once it has left the list', async () => {
        see(rest[1])
        see(rest[2])
        open(await render(rest.slice(0, 2)))
        expect(seen()).toEqual([cancelled_mark(rest[1])])
    })

    test.each(['not json', '{"a":1}', 'null'])('shows when the browser kept %s', async (value) => {
        stored[KEY] = value
        expect(ids(open(await render(rest)), rest)).toEqual([2, 3, 4])
        see(rest[1])
        expect(seen()).toEqual([cancelled_mark(rest[1])])
    })

    test('shows when the browser keeps nothing', async () => {
        vi.stubGlobal('localStorage', {
            getItem: () => { throw new Error('denied') },
            setItem: () => { throw new Error('denied') },
        })
        const state = open(await render(rest))
        see(rest[1])
        expect(ids(state, rest)).toEqual([2, 3, 4])
    })

    test('only a cancelled row is watched', async () => {
        const page = await render(rest)
        const watched = [...page.querySelectorAll('[role="listitem"]')].map(row => [...row.attributes].some(({ name }) => name.startsWith('x-intersect')))
        expect(watched).toEqual([false, true, true])
    })
})

describe('the filters, with a hidden fleet', () => {
    test('leave out its kind and its place, and the row when one of each is left', async () => {
        const rest = [fleet(2), fleet(3, { type: 'strategic', location: FORWARD, ...CANCELLED })]
        const page = await render(rest, { locations: PLACES })
        see(rest[1])
        const state = open(page)
        expect([state.buttons, state.places]).toEqual([[], []])
        state.toggle_cancelled()
        expect(state.buttons).toEqual(['strategic', 'non_strategic'])
        expect(state.places).toEqual([HOME, FORWARD])
    })

    test('drop a pick that it alone kept, from the list and the address', async () => {
        const rest = [fleet(2), fleet(3, { type: 'training' }), fleet(4, { type: 'strategic', location: FORWARD, ...CANCELLED })]
        const page = await render(rest, { locations: PLACES })
        see(rest[2])
        const state = open(page, new_visit(), '?kind=strategic')
        expect(state.picked).toEqual([])
        expect(new URL(address).search).toBe('')

        state.toggle_cancelled()
        state.toggle('strategic')
        state.place = FORWARD
        state.place_changed()
        expect(ids(state, rest)).toEqual([4])
        state.toggle_cancelled()
        expect([state.picked, state.place, new URL(address).search]).toEqual([[], '', ''])
        expect(ids(state, rest)).toEqual([2, 3])
    })

    test('the button counts what it brings back under the picked filter', async () => {
        const rest = [fleet(2), fleet(3, { type: 'training' }), fleet(4, CANCELLED), fleet(5, CANCELLED)]
        const page = await render(rest)
        see(rest[2])
        see(rest[3])
        const state = open(page)
        expect(state.cancelled_count).toBe(2)
        state.toggle('training')
        expect(state.cancelled_count).toBe(0)
    })

    test('keep Your groups as Tribe fleets when the other groups\' fleets are hidden', async () => {
        const rest = [fleet(2), fleet(3, { host_group: DREADS }), fleet(4, { host_group: MINING, ...CANCELLED })]
        const page = await render(rest, { my_group_ids: [DREADS.id] })
        see(rest[2])
        const state = open(page, new_visit(), '?kind=mine')
        expect(state.buttons).toEqual(['non_strategic', 'tribe'])
        expect(state.picked).toEqual(['tribe'])
        expect(ids(state, rest)).toEqual([3])
    })
})

describe('with only cancelled fleets', () => {
    test('the empty screen takes the place of the list once they are hidden', async () => {
        const rest = [fleet(2, CANCELLED)]
        const page = await render(rest, { next: null })
        expect(page.body.textContent).toContain('No fleets scheduled')
        expect(open(page).listed).toHaveLength(1)
        see(rest[0])
        const state = open(page)
        expect(state.listed).toHaveLength(0)
        expect(state.cancelled_label).toBe('Show 1 cancelled fleet')
    })

    test('a fleet up next keeps the empty screen away', async () => {
        const page = await render([fleet(2, CANCELLED)])
        expect(page.body.textContent).not.toContain('No fleets scheduled')
    })
})
