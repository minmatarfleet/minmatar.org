import { expect, within } from 'storybook/test'
import FreightRouteLanes from '@components/blocks/freight/FreightRouteLanes.astro'
import { amamake_evati_route, freight_settings_lanes } from '../../../fixtures/features/freight-settings'
import { freight_lanes_in_view } from '@helpers/market_settings'

type Ctx = { canvasElement: HTMLElement }

const live = freight_lanes_in_view(freight_settings_lanes, 'live')

export default {
    title: 'Features/Freight/FreightRouteLanes',
    component: FreightRouteLanes,
    parameters: {
        docs: {
            description: {
                component: [
                    'Freight settings, Standard routes: one group per lane (A ⇄ B when both directions exist, else one way) with its chips ("Same both ways", "Shadow contracts", the warning "Freeform cheaper above N m³" when a freeform full load beats the per-m³ price before a freighter is full), then a row per direction with the Standard and Alliance logistics prices ("Same" when empty), the collateral fee, accept · done days and the Live switch.',
                    'A row opens the route editor in the page\'s modal (`/partials/freight_routes_component?part=editor`). In the Live view, switched-off routes collapse under "N routes switched off".',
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
        await expect(canvas.getAllByText('Same both ways').length).toBeGreaterThanOrEqual(2)
        await expect(canvas.getByText('Freeform cheaper above 232,000 m³')).toBeInTheDocument()
        await expect(canvas.getByText('Priced each way')).toBeInTheDocument()
        await expect(canvas.getByText('One way')).toBeInTheDocument()
        await expect(canvas.getAllByText('Shadow contracts')).toHaveLength(1)
        await expect(canvas.getByText('Routes switched off: 1')).toBeInTheDocument()
        const live = canvas.getByRole('switch', { name: 'Jita → Amamake is live' })
        await expect(live).toBeChecked()
        await expect(live.getAttribute('hx-post')).toContain('part=switch')
        await expect(canvas.getByRole('button', { name: 'Open Jita → Amamake' })).toBeInTheDocument()
    },
}

export const AllRoutes = {
    args: { lanes: freight_lanes_in_view(freight_settings_lanes, 'all'), off_routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('40M flat')).toBeInTheDocument()
        await expect(canvas.getByRole('switch', { name: 'Amamake → Evati is live' })).not.toBeChecked()
        await expect(canvas.queryByText(/Routes switched off/)).toBeNull()
        // No alliance logistics price: the cell says the standard price applies.
        await expect(canvas.getAllByText('Same').length).toBeGreaterThanOrEqual(3)
    },
}

export const NeedALook = {
    args: { lanes: freight_lanes_in_view(freight_settings_lanes, 'look'), off_routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('rowgroup').length).toBeGreaterThanOrEqual(1)
        await expect(canvas.getByText('Freeform cheaper above 232,000 m³')).toBeInTheDocument()
        await expect(canvas.queryByText('One way')).toBeNull()
    },
}
