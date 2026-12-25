import { expect, within } from 'storybook/test'
import FreightRouteLanes from '@components/blocks/freight/FreightRouteLanes.astro'
import { amamake_evati_route, amamake_jita_route, freight_settings_lanes, jita_amamake_route } from '../../../fixtures/features/freight-settings'
import { freight_lanes, freight_lanes_in_view } from '@helpers/market_settings'

type Ctx = { canvasElement: HTMLElement }

const live = freight_lanes_in_view(freight_settings_lanes, 'live')

export default {
    title: 'Features/Freight/FreightRouteLanes',
    component: FreightRouteLanes,
    parameters: {
        docs: {
            description: {
                component: [
                    'Freight settings, Standard routes: one row per lane (A ⇄ B when both directions are shown, else A → B) with ISK per m³, the price back and the share of collateral. On a phone the two prices share a cell: "300 / 350", or one when they match. A yellow tag says "Freeform cheaper above N m³" or "Fee never applies".',
                    'A row opens the route editor in the page\'s modal (`/partials/freight_routes_component?part=editor`), where the alliance price, the days and Live are. In the Live view, switched-off routes collapse under "N routes switched off".',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        lanes: { control: 'object', description: '`FreightLane[]` from `freight_lanes_in_view()`.' },
        off_routes: { control: 'object', description: 'Switched-off routes, listed under the table (Live view).' },
    },
    args: { lanes: live, off_routes: [amamake_evati_route] },
}

export const LiveView = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('columnheader').map((cell) => cell.textContent?.trim())).toEqual(['Route', 'ISK per m³', 'Back', 'Of collateral'])
        // Both ways of a route are one row, and it opens the editor.
        const route = canvas.getByRole('button', { name: 'Jita and back Amamake' })
        await expect(route.getAttribute('x-on:click')).toContain('part=editor')
        await expect(canvas.getByText('Freeform cheaper above 232,000 m³')).toBeInTheDocument()
        await expect(canvas.getByText('Routes switched off: 1')).toBeInTheDocument()
        await expect(canvas.getByRole('switch', { name: 'Amamake → Evati is live' })).not.toBeChecked()
    },
}

export const AllRoutes = {
    args: { lanes: freight_lanes_in_view(freight_settings_lanes, 'all'), off_routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const row = canvas.getByRole('button', { name: 'Amamake to Evati' }).closest('tr')!
        await expect(within(row).getByText('Off')).toBeInTheDocument()
        await expect(row.querySelector('.freight-lane__out')?.textContent).toMatch(/\d/)
        await expect(canvas.queryByText(/Routes switched off/)).toBeNull()
    },
}

export const TwoTheSameWay = {
    args: { lanes: freight_lanes([jita_amamake_route, { ...jita_amamake_route, route_id: 99, isk_per_m3: 777 }, { ...amamake_jita_route, active: false }], 1_000_000), off_routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const second = canvas.getByRole('button', { name: 'Jita to Amamake' })
        await expect(second.getAttribute('x-on:click')).toContain('id=99')
        await expect(within(second.closest('tr')!).getAllByText('777').length).toBeGreaterThan(0)
        // The way back is switched off: its price says so.
        const first = canvas.getByRole('button', { name: 'Jita and back Amamake' }).closest('tr')!
        await expect(first.querySelectorAll('td')[2].textContent).toMatch(/\d.* \(Off\)/)
    },
}

export const NeedALook = {
    args: { lanes: freight_lanes_in_view(freight_settings_lanes, 'look'), off_routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row').length).toBeGreaterThanOrEqual(2)
        await expect(canvas.getByText('Freeform cheaper above 232,000 m³')).toBeInTheDocument()
    },
}

export const Phone = {
    args: { lanes: freight_lanes([jita_amamake_route, { ...amamake_jita_route, isk_per_m3: 350 }], 1_000_000), off_routes: [] },
    globals: { viewport: { value: 'mobile1' } },
    play: async ({ canvasElement }: Ctx) => {
        // The price out and back share the cell the phone keeps.
        const row = within(canvasElement).getByRole('button', { name: 'Jita and back Amamake' }).closest('tr')!
        await expect(row.querySelector('.freight-lane__both')?.textContent).toBe('400 / 350')
    },
}
