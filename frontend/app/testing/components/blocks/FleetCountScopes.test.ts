// Every pilot and kill count on the fleet pages names its scope (#3407):
// "pilots" are one per account, "characters" count every character, and kill
// cards count hulls with their pods so they add up to the Kills tab's killmails.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'
import FleetFacts from '@components/blocks/FleetFacts.astro'
import FleetHistoryRow from '@components/blocks/FleetHistoryRow.astro'
import FleetNumbers from '@components/blocks/FleetNumbers.astro'

async function render(component: any, props: Record<string, unknown>) {
    const container = await AstroContainer.create()
    return container.renderToString(component, { props })
}

const fleet = {
    id: 2525,
    objective: 'Hold Amamake',
    description: '',
    type: 'strategic',
    status: 'complete',
    audience: 'Alliance',
    location: 'Amamake - Freeport',
    start_time: '2026-12-01T18:00:00Z',
    fleet_commander_id: 2001,
    fleet_commander_name: 'The FC',
    fleet_commander_alt_id: null,
    fleet_commander_alt_name: null,
    tracking: { id: 1, start_time: '2026-12-01T18:00:00Z', end_time: '2026-12-01T20:30:00Z', is_registered: true },
    doctrine_id: null,
    doctrine: null,
}

describe('fleet header', () => {
    // Owner decision 2026-12-07: the header counts characters, so a pilot on
    // two accounts counts twice, and says so.
    test('counts characters, not pilots, even when the pilots are known', async () => {
        const html = await render(FleetFacts, { fleet, history: true, members_count: 165, characters_count: 237 })
        expect(html).toContain('237 characters')
        expect(html).not.toContain('165 pilots')
        expect(html).not.toContain('One per account')
    })

    test('says characters when the pilots are unknown', async () => {
        const html = await render(FleetFacts, { fleet, history: true, characters_count: 237 })
        expect(html).toContain('237 characters')
        expect(html).not.toContain('237 pilots')
    })
})

describe('Numbers card', () => {
    test('compares characters with hostile characters', async () => {
        const html = await render(FleetNumbers, { our_pilots: 237, hostile_pilots: 374 })
        expect(html).toContain('title="Characters in our fleet vs hostile characters on its killmails"')
    })
})

describe('fleet history row', () => {
    const result = { fleet_id: 2525, isk_destroyed: 9_000_000_000, isk_lost: 4_000_000_000, ships_destroyed: 26, ships_lost: 99 }

    test('counts ships, not killmails, and says so', async () => {
        const html = await render(FleetHistoryRow, { fleet: { ...fleet, members_count: 237 }, result })
        expect(html).toContain('26 ships killed, 99 lost')
        expect(html).toContain('>237<')
    })

    test('a fleet that only lost ships says ships', async () => {
        const html = await render(FleetHistoryRow, { fleet, result: { ...result, isk_destroyed: 0, isk_lost: 0, ships_destroyed: 0, ships_lost: 3 } })
        expect(html).toContain('3 ships lost · no tracked kills')
    })
})
