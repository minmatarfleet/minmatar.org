// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_fleets_v3: vi.fn(),
    get_fleets_metrics: vi.fn(),
    get_fleet_commander_metrics: vi.fn(),
    get_fleet_ship_volunteers: vi.fn(),
    get_fleet_results: vi.fn(),
    get_doctrine_by_id: vi.fn(),
    get_characters_summary_sorted: vi.fn(),
    get_tribe_group: vi.fn(),
}))

vi.mock('@helpers/api.minmatar.org/fleets', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fleets')>()),
    get_fleets_v3: api.get_fleets_v3,
    get_fleets_metrics: api.get_fleets_metrics,
    get_fleet_commander_metrics: api.get_fleet_commander_metrics,
    get_fleet_ship_volunteers: api.get_fleet_ship_volunteers,
    get_fleet_results: api.get_fleet_results,
}))
vi.mock('@helpers/fetching/doctrines', () => ({
    fetch_doctrine_by_id: async (id: number) => {
        const doctrine = await api.get_doctrine_by_id(id)
        return { id: doctrine.id, name: doctrine.name, primary_fittings: [] }
    },
}))
vi.mock('@helpers/fetching/characters', () => ({
    get_characters_summary_sorted: api.get_characters_summary_sorted,
}))
vi.mock('@helpers/api.minmatar.org/tribes', () => ({
    get_tribe_group: api.get_tribe_group,
}))

import { fetch_fleet_history, fetch_fleet_schedule } from '@helpers/fetching/fleet_schedule'
import { fetch_fleets_auth } from '@helpers/fetching/fleets'

const in_hours = (h: number) => new Date(Date.now() + h * 3_600_000).toISOString()

function fleet(id: number, extra: Record<string, unknown> = {}) {
    return {
        id,
        fleet_commander: 1,
        fleet_commander_character_id: 100 + id,
        fleet_commander_name: `FC ${id}`,
        start_time: in_hours(id),
        status: 'pending',
        doctrine_id: id * 10,
        ...extra,
    }
}

/** A promise the test resolves by hand, to see what starts before it settles. */
function deferred<T>() {
    let resolve!: (value: T) => void
    let reject!: (reason: unknown) => void
    const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
    return { promise, resolve, reject }
}

beforeEach(() => {
    for (const fn of Object.values(api)) fn.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    api.get_fleets_v3.mockResolvedValue([fleet(1), fleet(2, { host_group: { id: 5, tribe_id: 3, name: 'G' } })])
    api.get_fleets_metrics.mockResolvedValue([])
    api.get_fleet_commander_metrics.mockResolvedValue([])
    api.get_fleet_ship_volunteers.mockResolvedValue([])
    api.get_fleet_results.mockResolvedValue([])
    api.get_doctrine_by_id.mockImplementation(async (id: number) => ({ id, name: `D${id}` }))
    api.get_characters_summary_sorted.mockResolvedValue({ characters: [] })
    api.get_tribe_group.mockResolvedValue({ is_member: true })
})

test('the fleets and the FC metrics are requested together, then the metrics of just those fleets', async () => {
    const fc = deferred<unknown[]>()
    const fleets = deferred<unknown[]>()
    const metrics = deferred<unknown[]>()
    api.get_fleet_commander_metrics.mockReturnValue(fc.promise)
    api.get_fleets_v3.mockReturnValue(fleets.promise)
    api.get_fleets_metrics.mockReturnValue(metrics.promise)

    const schedule = fetch_fleet_schedule('token')
    await new Promise((r) => setTimeout(r, 0))

    expect(api.get_fleet_commander_metrics).toHaveBeenCalledTimes(1)
    expect(api.get_fleets_v3).toHaveBeenCalledTimes(1)
    expect(api.get_fleets_metrics).not.toHaveBeenCalled()

    fleets.resolve([fleet(1), fleet(2)])
    await new Promise((r) => setTimeout(r, 0))
    expect(api.get_fleets_metrics.mock.calls).toEqual([['token', [1, 2]]])

    fc.resolve([])
    metrics.resolve([{ fleet_id: 2, characters: 7 }])
    expect((await schedule).fleets.map((f) => [f.id, f.members_count])).toEqual([[1, undefined], [2, 7]])
})

test('no fleets, no metrics request', async () => {
    api.get_fleets_v3.mockResolvedValue([])

    expect(await fetch_fleets_auth('token')).toEqual([])
    expect(api.get_fleets_metrics).not.toHaveBeenCalled()
})

test('a history too long to name by id asks for every fleet and shows only its own', async () => {
    api.get_fleets_v3.mockResolvedValue(Array.from({ length: 101 }, (_, i) => fleet(i + 1)))
    api.get_fleets_metrics.mockResolvedValue([{ fleet_id: 101, characters: 3 }, { fleet_id: 999, characters: 5 }])

    const fleets = await fetch_fleets_auth('token')

    expect(api.get_fleets_metrics.mock.calls).toEqual([['token', undefined]])
    expect(fleets).toHaveLength(101)
    expect(fleets.at(-1)?.members_count).toBe(3)
})

test('the doctrines and the next fleet signups are requested together, each once', async () => {
    const doctrine = deferred<{ id: number; name: string }>()
    api.get_doctrine_by_id.mockReturnValue(doctrine.promise)

    const schedule = fetch_fleet_schedule('token')
    await new Promise((r) => setTimeout(r, 0))
    expect(api.get_fleet_ship_volunteers).toHaveBeenCalledTimes(1)
    expect(api.get_characters_summary_sorted).toHaveBeenCalledTimes(1)

    doctrine.resolve({ id: 10, name: 'D10' })
    const result = await schedule
    expect(result.next?.id).toBe(1)
    expect(api.get_fleet_commander_metrics).toHaveBeenCalledTimes(1)
    expect(api.get_fleets_v3).toHaveBeenCalledTimes(1)
    expect(api.get_fleets_metrics).toHaveBeenCalledTimes(1)
})

test('the pilot\'s groups come with every load, asked only for the tribe fleets in the list', async () => {
    api.get_fleets_v3.mockResolvedValue([
        fleet(1, { host_group: { id: 4, tribe_id: 3, name: 'Up next' } }),
        fleet(2, { host_group: { id: 5, tribe_id: 3, name: 'Mine' } }),
        fleet(3, { host_group: { id: 6, tribe_id: 3, name: 'Not mine' } }),
        fleet(4, { host_group: { id: 7, tribe_id: 3, name: 'Fails' } }),
        fleet(5),
    ])
    api.get_tribe_group.mockImplementation(async (_tribe: number, id: number) => {
        if (id === 7) throw new Error('boom')
        return { is_member: id === 5 }
    })

    const result = await fetch_fleet_schedule('token')

    expect(result.my_group_ids).toEqual([5])
    expect(api.get_tribe_group.mock.calls.map(([, id]) => id)).toEqual([5, 6, 7])
})

test('the places are those of the list, without the fleet up next', async () => {
    api.get_fleets_v3.mockResolvedValue([
        fleet(1, { location: 'Home - Station' }),
        fleet(2, { location: 'Forward - Outpost' }),
        fleet(3, { location: 'Forward - Outpost' }),
    ])

    expect((await fetch_fleet_schedule('token')).locations).toEqual([])
})

test('a failed signups lookup still leaves the schedule with 0 signups', async () => {
    api.get_fleet_ship_volunteers.mockRejectedValue(new Error('boom'))

    const result = await fetch_fleet_schedule('token')

    expect(result.next_signups).toBe(0)
    expect(Object.keys(result.doctrines)).toEqual(['10', '20'])
})

test('when the FC metrics and the fleets both fail, the FC metrics error is thrown, as before', async () => {
    api.get_fleet_commander_metrics.mockRejectedValue(new Error('fc metrics failed'))
    api.get_fleets_v3.mockRejectedValue(new Error('fleets failed'))

    await expect(fetch_fleet_schedule('token')).rejects.toThrow('fc metrics failed')
    await expect(fetch_fleet_history('token')).rejects.toThrow('fc metrics failed')
})

test('when only the fleets fail, that error is thrown', async () => {
    api.get_fleets_v3.mockRejectedValue(new Error('fleets failed'))

    await expect(fetch_fleet_schedule('token')).rejects.toThrow('fleets failed')
})

test('fetch_fleets_auth throws the fleets error before the metrics error, as before', async () => {
    api.get_fleets_v3.mockRejectedValue(new Error('fleets failed'))
    api.get_fleets_metrics.mockRejectedValue(new Error('metrics failed'))

    await expect(fetch_fleets_auth('token', true)).rejects.toThrow('fleets failed')
})

test('fetch_fleets_auth without FC metrics fetches them itself, once', async () => {
    api.get_fleets_v3.mockResolvedValue([fleet(1, { start_time: in_hours(-1) })])

    await fetch_fleets_auth('token', false)

    expect(api.get_fleet_commander_metrics).toHaveBeenCalledTimes(1)
    expect(api.get_fleets_metrics).toHaveBeenCalledTimes(1)
})

test('simplified fetch_fleets_auth asks for no metrics', async () => {
    await fetch_fleets_auth('token', true, true)

    expect(api.get_fleet_commander_metrics).not.toHaveBeenCalled()
    expect(api.get_fleets_metrics).not.toHaveBeenCalled()
})
