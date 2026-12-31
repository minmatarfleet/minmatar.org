// Fleet history shows each fleet's result (#4017, docs/design/past-fleets).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'
import FleetHistoryList from '@components/blocks/FleetHistoryList.astro'

const fleet = (id: number, extra: Record<string, unknown> = {}) => ({
    id,
    objective: `Fleet ${id}`,
    type: 'strategic',
    start_time: '2026-12-26T20:00:00Z',
    fleet_commander_id: 2001,
    fleet_commander_name: 'The FC',
    tracking: { id: 1, start_time: '2026-12-26T20:00:00Z', end_time: '2026-12-27T00:00:00Z' },
    doctrine_id: null,
    track_mining: false,
    host_group: null,
    ...extra,
})
const group = { id: 7, code: 'supply.mining', name: 'Mining', tribe_id: 3, tribe_name: 'Supply' }
const result = (fleet_id: number, extra: Record<string, unknown> = {}) => ({
    fleet_id, isk_destroyed: 0, isk_lost: 0, ships_destroyed: 0, pods_destroyed: 0, ships_lost: 0, pods_lost: 0,
    characters: 20, mining: null, ...extra,
})
const mining_result = { volume_m3: 4_000_000, isk_estimate: 800_000_000, ores: [ { type_id: 1230, name: 'Veldspar' } ] }

async function render(tracked: any[], results: any[], props: Record<string, unknown> = {}) {
    const container = await AstroContainer.create()
    const history = {
        tracked, untracked: [ fleet(99, { tracking: undefined }) ], doctrines: {}, fc_metrics: [],
        results: Object.fromEntries(results.map(row => [ row.fleet_id, row ])),
    }
    return container.renderToString(FleetHistoryList, { props: { history, ...props } })
}

const mining_fleet = fleet(1, { track_mining: true, host_group: group, aar_link: 'https://example.com/aar', open_to_alliance: true })
const fight_fleet = fleet(2)

describe('FleetHistoryList', () => {
    test('shows what a mining fleet mined and what a fight destroyed and lost', async () => {
        const html = await render(
            [ mining_fleet, fight_fleet ],
            [ result(1, { mining: mining_result }), result(2, { isk_destroyed: 2_000_000_000, isk_lost: 1_000_000_000 }) ],
        )
        expect(html).toContain('4M m³')
        expect(html).toContain('800M\u00a0ISK')
        expect(html).toContain('alt="Veldspar"')
        expect(html).toContain('types/1230/icon')
        expect(html).toContain('ISK destroyed')
        expect(html).toContain('ISK lost')
        expect(html).toContain('width: 67%')
    })

    test('totals fleets, ISK destroyed and lost, and ore mined', async () => {
        const html = await render([ mining_fleet ], [ result(1, { mining: mining_result }) ])
        expect(html).toContain('Fleets, past 30 days')
        expect(html).toContain('m³ mined')
        expect(html).toContain('ISK destroyed')
        expect(html).not.toContain('ISK value')
        expect(html).not.toContain('efficien')
    })

    test('a mining group\'s list totals ore and its value, and does not repeat the group', async () => {
        const html = await render([ mining_fleet ], [ result(1, { mining: mining_result }) ], { host_group_id: 7 })
        expect(html).toContain('Fleets, 30 days')
        expect(html).toContain('ISK value')
        expect(html).not.toContain('ISK destroyed')
        expect(html).not.toContain('· Mining')
    })

    test('a campaign\'s list does not claim 30 days', async () => {
        const html = await render([ fight_fleet ], [], { past_30_days: false })
        expect(html).not.toContain('30 days')
    })

    test('names the group as text, with no tags', async () => {
        const html = await render([ mining_fleet ], [ result(1) ])
        expect(html).toContain('The FC · Mining')
        expect(html).not.toContain('AAR')
        expect(html).not.toContain('Open to the alliance')
        expect(html).not.toContain('Members only')
    })

    test('counts characters from the results, and dashes a fleet with nothing to show', async () => {
        const html = await render([ fight_fleet ], [ result(2) ])
        expect(html).toMatch(/fleet-history-row__characters[^>]*>\s*20\s*</)
        expect(html).toMatch(/fleet-history-row__none[^>]*>—</)
    })

    test('keeps the never-started fleets behind a link, and the long length behind a hover', async () => {
        const long = fleet(3, { tracking: { id: 1, start_time: '2026-12-26T10:00:00Z', end_time: '2026-12-26T23:00:00Z' } })
        const html = await render([ long ], [])
        expect(html).toContain('1 fleet never started')
        expect(html).toContain('title="Tracking ran 13h 00m. It was probably left on."')
    })
})
