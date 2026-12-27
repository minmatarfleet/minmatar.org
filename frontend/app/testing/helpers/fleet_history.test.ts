import { describe, expect, it, vi, afterEach } from 'vitest'

import { history_totals, is_mining_list, row_result } from '@helpers/fleet_history'
import { get_fleet_results } from '@helpers/api.minmatar.org/fleets'

const fleet = (id: number, extra: Record<string, unknown> = {}) => ({ id, track_mining: false, host_group: null, ...extra }) as any
const miner = (id: number, extra: Record<string, unknown> = {}) => fleet(id, { track_mining: true, ...extra })
const result = (fleet_id: number, extra: Record<string, unknown> = {}) => ({
    fleet_id, isk_destroyed: 0, isk_lost: 0, ships_destroyed: 0, pods_destroyed: 0, ships_lost: 0, pods_lost: 0,
    characters: 0, mining: null, ...extra,
}) as any
const mined = { volume_m3: 4_000_000, isk_estimate: 800_000_000, ores: [ { type_id: 1230, name: 'Veldspar' } ] }

describe('row_result', () => {
    it('shows what a mining fleet mined, whatever it lost', () => {
        expect(row_result(miner(1), result(1, { mining: mined, isk_lost: 5 })))
            .toEqual({ kind: 'mining', volume_m3: 4_000_000, isk: 800_000_000, ores: mined.ores })
    })

    it('shows a dash for a mining fleet with no ore or no result, never a fight', () => {
        expect(row_result(miner(1), result(1, { isk_destroyed: 10 }))).toEqual({ kind: 'none' })
        expect(row_result(miner(1), null)).toEqual({ kind: 'none' })
    })

    it('shows the share destroyed of a fight', () => {
        expect(row_result(fleet(1), result(1, { isk_destroyed: 30, isk_lost: 10 })))
            .toEqual({ kind: 'fight', destroyed: 30, lost: 10, share: 75 })
        expect(row_result(fleet(1), result(1, { isk_lost: 10 })))
            .toEqual({ kind: 'fight', destroyed: 0, lost: 10, share: 0 })
    })

    it('shows a dash when nothing was destroyed or lost', () => {
        expect(row_result(fleet(1), result(1, { characters: 5 }))).toEqual({ kind: 'none' })
        expect(row_result(fleet(1), null)).toEqual({ kind: 'none' })
    })
})

describe('history_totals', () => {
    it('leaves a mining fleet\'s losses out of the ISK totals', () => {
        const results = { 1: result(1, { mining: mined, isk_lost: 500 }), 2: result(2, { isk_destroyed: 30, isk_lost: 10 }) }
        expect(history_totals([ miner(1), fleet(2), fleet(3) ], results))
            .toEqual({ fleets: 3, destroyed: 30, lost: 10, mined_m3: 4_000_000, mined_isk: 800_000_000 })
    })
})

describe('is_mining_list', () => {
    const in_group = (code: string, id: number, track_mining: boolean) =>
        fleet(id, { track_mining, host_group: { id: 7, code } })

    it('is the mining group\'s own list, even with a fleet that did not mine', () => {
        expect(is_mining_list(7, [ in_group('supply.mining', 1, true), in_group('supply.mining', 2, false) ])).toBe(true)
    })

    it('is not another group\'s list or the whole history', () => {
        expect(is_mining_list(7, [ in_group('combat.napocs', 1, true) ])).toBe(false)
        expect(is_mining_list(null, [ in_group('supply.mining', 1, true) ])).toBe(false)
    })
})

describe('get_fleet_results', () => {
    afterEach(() => vi.unstubAllGlobals())

    it('asks for more than 100 fleets in batches', async () => {
        const fetch_mock = vi.fn(async (url: string) => {
            const ids = new URL(url, 'http://x').searchParams.get('fleet_ids')!.split(',')
            return new Response(JSON.stringify(ids.map(id => result(Number(id)))), { headers: { 'content-type': 'application/json' } })
        })
        vi.stubGlobal('fetch', fetch_mock)

        const rows = await get_fleet_results('token', Array.from({ length: 250 }, (_, i) => i + 1))

        expect(fetch_mock).toHaveBeenCalledTimes(3)
        expect(rows.map(row => row.fleet_id)).toEqual(Array.from({ length: 250 }, (_, i) => i + 1))
    })
})
