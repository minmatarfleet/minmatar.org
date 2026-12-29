// The one row of filters on the Fleet Schedule (#4075). The picks are Alpine
// state in the page: these tests run that state against a fake address; the
// clicks themselves are in testing/e2e/specs/fleet_schedule.e2e.mjs.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, describe, expect, test, vi } from 'vitest'
import FleetSchedule from '@components/blocks/FleetSchedule.astro'
import type { FleetSchedule as FleetScheduleData } from '@helpers/fetching/fleet_schedule'

const HOME = 'Home - Station'
const FORWARD = "Forward - Outpost 'n Bar"
const PLACES = [{ name: HOME, label: 'Home' }, { name: FORWARD, label: 'Forward' }]
const DREADS = { id: 1, code: 'dreads', name: 'Dreads', tribe_id: 3, tribe_name: 'Capitals' }
const MINING = { id: 6, code: 'mining', name: 'Mining', tribe_id: 4, tribe_name: 'Supply' }

const fleet = (id:number, extra:Record<string, unknown> = {}) => ({
    id,
    type: 'non_strategic',
    status: 'pending',
    start_time: new Date(Date.now() + (id + 24) * 3_600_000).toISOString(),
    location: HOME,
    fleet_commander_id: 1,
    fleet_commander_name: 'FC',
    objective: `Fleet ${id}`,
    doctrine_id: null,
    ...extra,
}) as unknown as FleetScheduleData['fleets'][number]

const NEXT = fleet(1, { type: 'npsi' })
const MIXED = [
    fleet(2, { type: 'strategic' }),
    fleet(3, { type: 'training', location: FORWARD }),
    fleet(4, { host_group: DREADS }),
    fleet(5, { host_group: MINING, type: 'training' }),
]

async function render(rest:FleetScheduleData['fleets'], { my_group_ids = [] as number[], locations = [] as typeof PLACES } = {}) {
    const container = await AstroContainer.create()
    const schedule = {
        fleets: [NEXT, ...rest],
        live: [],
        next: NEXT,
        rest,
        doctrines: {},
        next_signups: 0,
        fc_metrics: [],
        my_group_ids,
        locations,
    } as FleetScheduleData
    const html = await container.renderToString(FleetSchedule, { props: { schedule } })
    return new DOMParser().parseFromString(html, 'text/html')
}

const labels = (page:Document) =>
    [...page.querySelectorAll('.fleet-schedule__kind')].map(chip => chip.textContent!.trim().replace(/\s*(\d+)$/, ' $1'))

let address = ''

/** The row's state after opening the page at `search`. */
function open_at(page:Document, search:string) {
    address = `http://localhost/fleets/upcoming/${search}`
    vi.stubGlobal('window', {
        get location() { return new URL(address) },
        history: { state: null, replaceState: (_state:unknown, _title:string, url:URL) => { address = String(url) } },
    })
    const source = page.querySelector('[x-data*="picked"]')!.getAttribute('x-data')
    const state = new Function(`return (${source})`)()
    state.$nextTick = () => {}
    state.init()
    return state
}

const query = () => new URL(address).search
const showing = (state:any) => state.rows.filter((row:unknown) => state.passes(row)).length

afterEach(() => vi.unstubAllGlobals())

describe('the row', () => {
    test('has the kinds in the list, with counts that leave out the fleet up next', async () => {
        const page = await render(MIXED, { my_group_ids: [DREADS.id] })
        expect(labels(page)).toEqual(['All 4', 'Strategic 1', 'Training 1', 'Tribe fleets 2', 'Your groups 1'])
        expect(page.querySelectorAll('.chip-group')).toHaveLength(1)
    })

    test('is gone with one kind of fleet in one place, and with no fleets', async () => {
        for (const rest of [[], [fleet(2), fleet(3)]]) {
            const page = await render(rest)
            expect(page.querySelector('.fleet-schedule__filters')).toBeNull()
        }
    })

    test('has a menu of places only when there is more than one', async () => {
        const one = await render(MIXED)
        expect(one.querySelector('select')).toBeNull()

        const page = await render([fleet(2), fleet(3, { location: FORWARD })], { locations: PLACES })
        expect(labels(page)).toEqual([])
        expect([...page.querySelectorAll('option')].map(option => option.textContent)).toEqual(['All locations', 'Home', 'Forward'])
    })
})

describe('the picks', () => {
    test('add up, and are kept in the address without touching the rest of it', async () => {
        const state = open_at(await render(MIXED), '?ref=7')
        expect(query()).toBe('?ref=7')
        state.toggle('strategic')
        expect(showing(state)).toBe(1)
        state.toggle('tribe')
        expect(showing(state)).toBe(3)
        expect(query()).toBe('?ref=7&kind=strategic&kind=tribe')
        state.toggle('strategic')
        expect(state.picked).toEqual(['tribe'])
        state.clear()
        expect(showing(state)).toBe(4)
        expect(query()).toBe('?ref=7')
    })

    test('survive a refresh and a shared link', async () => {
        const page = await render(MIXED, { locations: PLACES })
        const state = open_at(page, '')
        state.toggle('training')
        state.place = FORWARD
        state.place_changed()
        const again = open_at(page, query())
        expect(again.picked).toEqual(['training'])
        expect(again.place).toBe(FORWARD)
        expect(showing(again)).toBe(1)
    })

    test.each([
        ['?host=alliance', ['strategic', 'training'], '?kind=strategic&kind=training'],
        ['?host=tribe', ['tribe'], '?kind=tribe'],
        ['?host=mine', ['mine'], '?kind=mine'],
        ['?host=all', [], ''],
        ['?host=constructor', [], ''],
        ['?kind=nonsense&place=Nowhere', [], ''],
    ])('%s opens with %j picked', async (search, picked, kept) => {
        const state = open_at(await render(MIXED, { my_group_ids: [MINING.id] }), search)
        expect(state.picked).toEqual(picked)
        expect(query()).toBe(kept)
    })

    test('go back to All when a refresh removes the last fleet of the picked kind', async () => {
        const state = open_at(await render(MIXED.slice(1)), '?kind=strategic')
        expect(state.picked).toEqual([])
        expect(showing(state)).toBe(3)
        expect(query()).toBe('')
    })

    test('keep Your groups as Tribe fleets once every tribe fleet is one of theirs', async () => {
        const state = open_at(await render(MIXED.slice(0, 3), { my_group_ids: [DREADS.id] }), '?kind=mine')
        expect(state.picked).toEqual(['tribe'])
        expect(showing(state)).toBe(1)
    })

    test('never leave the list empty: the place and the kind clear each other', async () => {
        const state = open_at(await render(MIXED, { locations: PLACES }), '')
        state.place = FORWARD
        state.place_changed()
        expect(['all', 'strategic', 'training', 'tribe'].map(kind => state.count(kind))).toEqual([1, 0, 1, 0])
        state.toggle('strategic')
        expect(state.place).toBe('')
        expect(showing(state)).toBe(1)
        state.place = FORWARD
        state.place_changed()
        expect(state.picked).toEqual([])
        expect(showing(state)).toBe(1)

        const linked = open_at(await render(MIXED, { locations: PLACES }), `?kind=strategic&place=${encodeURIComponent(FORWARD)}`)
        expect(showing(linked)).toBe(4)
        expect(query()).toBe('')
    })
})
