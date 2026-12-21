import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import FleetSettings from '@components/blocks/FleetSettings.astro'
import type { FleetUI, Tracking } from '@dtypes/layout_components'
import { days_ago, invited_fleet, private_fleet_manager } from '../../../rust/fixtures/features/fleets'

const upcoming: FleetUI = { ...invited_fleet, my_invite_answer: null, can_manage: true, can_copy: true }
const finished_tracking = { id: 1, start_time: days_ago(2), end_time: days_ago(1), is_registered: true } as Tracking
const finished_private: FleetUI = { ...private_fleet_manager, tracking: finished_tracking, status: 'complete', can_copy: true }

const cancelled_private: FleetUI = { ...private_fleet_manager, status: 'cancelled' }

const render = async (fleet: FleetUI, section: string) => {
    const container = await AstroContainer.create()
    return await container.renderToString(FleetSettings, { props: { fleet, section } })
}

const danger_group = (html: string) => {
    const at = html.indexOf('settings-group--danger')
    return at === -1 ? '' : html.slice(at)
}

describe('FleetSettings', () => {
    test('General: hide names, edit and copy as rows, cancel alone in the danger group', async () => {
        const html = await render(upcoming, 'general')
        expect(html).toMatch(/<h2[^>]*>This fleet<\/h2>/)
        expect(html).toContain('id="fleet-settings-hide-names"')
        expect(html).toContain('/fleets/upcoming/edit/')
        expect(html.match(/class="[^"]*setting-row[ "]/g)?.length).toBeGreaterThanOrEqual(3)
        const danger = danger_group(html)
        expect(danger).toContain('Cancel fleet')
        expect(danger).not.toContain('fleet-settings-hide-names')
    })

    test('Run it again: only the copy, nothing to edit or cancel', async () => {
        const html = await render(finished_private, 'run_again')
        expect(html).toContain('Copy this fleet')
        expect(html).not.toContain('fleet-settings-hide-names')
        expect(html).not.toContain('Cancel fleet')
    })

    test('Privacy: declassifying a finished private fleet is a danger action', async () => {
        const html = await render(finished_private, 'privacy')
        expect(html).toMatch(/<h2[^>]*>Still private<\/h2>/)
        expect(danger_group(html)).toContain('Declassify fleet')
        expect(html).not.toContain('Copy this fleet')
    })

    test('Privacy: a cancelled private fleet can still be declassified', async () => {
        const html = await render(cancelled_private, 'privacy')
        expect(danger_group(html)).toContain('Declassify fleet')
        expect(html).toContain('show_destructive_confirm')
    })
})
