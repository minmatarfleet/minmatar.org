// Fleet pages crawl findings of 2026-12-05 (#3422).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'
import FleetSchedule from '@components/blocks/FleetSchedule.astro'
import FleetScheduleRow from '@components/blocks/FleetScheduleRow.astro'
import FleetCommandersList from '@components/blocks/FleetCommandersList.astro'
import NpsiFeedRow from '@components/blocks/manage_intel/NpsiFeedRow.astro'
import NpsiFeedForm from '@components/blocks/manage_intel/NpsiFeedForm.astro'
import type { FleetSchedule as FleetScheduleData } from '@helpers/fetching/fleet_schedule'
import type { NpsiSourceListing, NpsiSourceRow } from '@helpers/api.minmatar.org/npsi_sources'
import type { FleetCommander } from '@dtypes/api.minmatar.org'

const in_hours = (h:number) => new Date(Date.now() + h * 3_600_000).toISOString()

const fleet = (id:number, status = 'pending') => ({
    id,
    type: 'strategic',
    status,
    start_time: in_hours(id + 24),
    location: 'Home - Station',
    fleet_commander_id: 1,
    fleet_commander_name: 'FC',
    objective: 'Roam',
    doctrine_id: null,
}) as unknown as FleetScheduleData['fleets'][number]

describe('/fleets/upcoming/', () => {
    test('each filter chip shows its count apart from the label', async () => {
        const tribe_fleet = { ...fleet(3), host_group: { id: 5, code: 'g', name: 'G', tribe_id: 3, tribe_name: 'T' } }
        const fleets = [fleet(1), fleet(2, 'cancelled'), tribe_fleet]
        const schedule = {
            fleets,
            live: [],
            next: fleets[0],
            rest: fleets.slice(1),
            doctrines: {},
            next_signups: 0,
            fc_metrics: [],
            my_group_ids: [],
            locations: [],
        } as unknown as FleetScheduleData
        const container = await AstroContainer.create()
        const html = await container.renderToString(FleetSchedule, { props: { schedule } })
        expect(html).not.toMatch(/Strategic\s*1/)
        expect(html).toMatch(/Strategic\s*<span class="\[ filter-chip__count \]"[^>]*>1<\/span>/)
        expect(html).toMatch(/All\s*<span class="\[ filter-chip__count \]"[^>]*>2<\/span>/)
        expect(html).toMatch(/Tribe fleets\s*<span class="\[ filter-chip__count \]"[^>]*>1<\/span>/)
    })

    test('a cancelled fleet carries a Cancelled tag and is struck through', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(FleetScheduleRow, { props: { fleet: fleet(3, 'cancelled') } })
        expect(html).toContain('fleet-schedule-row--cancelled')
        expect(html).toMatch(/class="tag tag--outline[^"]*"[^>]*>Cancelled<\/span>/)

        const active = await container.renderToString(FleetScheduleRow, { props: { fleet: fleet(4) } })
        expect(active).not.toContain('Cancelled')
    })
})

const source = (overrides:Partial<NpsiSourceRow> = {}):NpsiSourceRow => ({
    id: 7,
    name: 'Spectre Fleet',
    feed_url: 'https://example.com/feed.json',
    enabled: true,
    event_count: 0,
    upcoming_count: 0,
    default_audience_id: null,
    default_audience_name: 'Fleet pings',
    fc_character_id: null,
    fc_character_name: 'FC',
    last_polled_at: '2026-11-19T20:43:00Z',
    last_success_at: '2026-11-18T20:43:00Z',
    last_error: '404 Client Error: Not Found for url: https://example.com/feed.json',
    last_error_kind: 'http',
    ...overrides,
}) as NpsiSourceRow

const list:NpsiSourceListing = { sources: [], audiences: [], feed_timeout_seconds: 15 }

describe('/fleets/npsi-sources/', () => {
    test('an off feed with a last error reads Off, not failing', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(NpsiFeedRow, { props: { source: source({ enabled: false }), list, colspan: 7 } })
        expect(html).toContain('Off · Failed')
        expect(html).not.toContain('manage-warn')
    })

    test('an on feed with a last error is failing', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(NpsiFeedRow, { props: { source: source(), list, colspan: 7 } })
        expect(html).toContain('manage-warn')
        expect(html).not.toContain('Off · ')
    })

    test('an HTTP failure names the status the feed answered', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(NpsiFeedForm, { props: { source: source(), list } })
        expect(html).toContain('The feed answered with error 404 instead of events.')
    })
})

describe('the commanders list', () => {
    test('the last fleet reads as a phrase, not "last Today"', async () => {
        const commander = {
            primary_character_id: 1,
            primary_character_name: 'A Very Long Fleet Commander Name',
            fleets_total: 3,
            last_led: new Date().toISOString(),
        } as unknown as FleetCommander
        const container = await AstroContainer.create()
        const html = await container.renderToString(FleetCommandersList, { props: { commanders: [commander] } })
        expect(html).toContain('last fleet today')
        expect(html).not.toContain('last Today')
        expect(html).toContain('title="A Very Long Fleet Commander Name"')
    })
})
