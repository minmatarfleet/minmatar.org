// Fleet form, fleet header and invite dialog fixes from the December 2026
// form crawl (#3450).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'
import FleetForm from '@components/blocks/FleetForm.astro'
import FleetMasthead from '@components/blocks/FleetMasthead.astro'
import FleetInviteDialog from '@components/blocks/FleetInviteDialog.astro'

async function render(component: any, props: Record<string, unknown>) {
    const container = await AstroContainer.create()
    return container.renderToString(component, { props })
}

const form_props = {
    audiences: [],
    locations: [],
    doctrines: [],
    fleet_commander: { character_id: 2001, character_name: 'The FC' },
    eve_date: '2026-12-24',
    eve_time: '19:00',
    disable_motd: false,
    lang: 'en',
}

describe('fleet form', () => {
    test('a failed save re-renders the objective and description the FC posted', async () => {
        const html = await render(FleetForm, {
            ...form_props,
            fleet: { id: 9, objective: 'Saved objective', description: 'Saved briefing', type: 'training', location: '', audience: '' },
            posted: {
                objective: 'Posted objective',
                description: 'Posted briefing',
                fleet_type: 'training',
                doctrine_id: null,
                location_id: null,
                audience_id: null,
                campaign_id: null,
                eve_date: '2026-12-24',
                eve_time: '19:00',
                disable_motd: false,
                hide_volunteers: true,
                track_mining: false,
            },
        })
        expect(html).toContain('value="Posted objective"')
        expect(html).toContain('Posted briefing')
        expect(html).not.toContain('Saved briefing')
    })

    test('the objective is capped at the API limit', async () => {
        const html = await render(FleetForm, form_props)
        expect(html).toMatch(/id="objective"[^>]*maxlength="200"|maxlength="200"[^>]*id="objective"/)
    })

    test('submitting launches no confetti before the server accepts the save', async () => {
        const html = await render(FleetForm, form_props)
        expect(html).not.toContain('launch_confetti')
    })
})

describe('fleet header', () => {
    const fleet = {
        id: 2525,
        objective: 'Hold Amamake',
        description: '',
        type: 'strategic',
        status: 'pending',
        audience: 'Alliance',
        location: 'Amamake - Freeport',
        start_time: '2026-12-01T18:00:00Z',
        fleet_commander_id: 2001,
        fleet_commander_name: 'The FC',
        tracking: null,
        doctrine: null,
    }

    test('a pending fleet past its form-up says it is late instead of counting up', async () => {
        const html = await render(FleetMasthead, { fleet })
        expect(html).toContain('Late · form-up was 18:00')
        expect(html).not.toContain('Starts in')
    })

    test('an upcoming fleet still counts down', async () => {
        const html = await render(FleetMasthead, { fleet: { ...fleet, start_time: new Date(Date.now() + 3_600_000).toISOString() } })
        expect(html).toContain('Starts in')
    })
})

describe('invite dialog', () => {
    test('the DM preview uses the buttons pilots get', async () => {
        const html = await render(FleetInviteDialog, {
            fleet_id: 1,
            invite_only: false,
            first_week: 0,
            more_fleets: 0,
            first_week_in_timezone: 0,
            more_fleets_in_timezone: 0,
            fleet_timezones: [],
            timezones_nearest: false,
            can_choose_timezones: false,
        })
        expect(html).toContain('I&#39;m available')
        expect(html).toContain('I&#39;m not available')
        expect(html).not.toContain('Sitting out')
    })
})
