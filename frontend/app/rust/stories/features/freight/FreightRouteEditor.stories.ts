import { expect, within } from 'storybook/test'
import FreightRouteEditor from '@components/blocks/freight/FreightRouteEditor.astro'
import {
    freight_pricing_settings,
    freight_settings_lanes,
    huola_assah_route,
    jita_amamake_route,
    jita_huola_route,
} from '../../../fixtures/features/freight-settings'
import { freight_find_route } from '@helpers/market_settings'

type Ctx = { canvasElement: HTMLElement }

const lane_of = (route_id: number) => freight_find_route(freight_settings_lanes, route_id)!.lane

export default {
    title: 'Features/Freight/FreightRouteEditor',
    component: FreightRouteEditor,
    parameters: {
        docs: {
            description: {
                component: [
                    'The standard route editor, opened in the page\'s modal from a Standard routes row. "Both directions" edits the two routes of a lane at once, offered only while their prices match; picking one direction reloads the editor for it.',
                    'Price (Per m³ + collateral or Flat fee; Standard, Alliance logistics, Minimum fee, Collateral fee), Contract times with what Express does to them, the Live and Shadow contracts switches, and the checkout preview: the 200,000 m³ / 2B sample on this route beside a freeform full load, re-priced by the server as the boxes change.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        lane: { control: 'object', description: '`FreightLane` the route belongs to.' },
        route: { control: 'object', description: '`FreightManageRoute` being edited.' },
        direction: { control: 'text', description: '`both` or the route id.' },
    },
    args: {
        lane: lane_of(jita_amamake_route.route_id),
        route: jita_amamake_route,
        direction: 'both',
        pricing: freight_pricing_settings,
    },
}

export const BothDirections = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: 'Both directions' })).toBeChecked()
        await expect(canvas.getByText(/one edit sets both/)).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Save both directions' })).toBeInTheDocument()
        await expect(canvas.getByLabelText('Alliance logistics')).toHaveValue('250')
        await expect(canvas.getByText('Express replaces both with 1 day for 150M (Add-ons).')).toBeInTheDocument()
        await expect(canvas.getByRole('switch', { name: 'Live' })).toBeChecked()
        await expect(canvas.getByText('Cheaper than freeform for every load size.')).toBeInTheDocument()
    },
}

export const FreeformCheaper = {
    args: { lane: lane_of(jita_huola_route.route_id), route: jita_huola_route },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pilots pay this route’s price up to 232,000 m³, then freeform.')).toBeInTheDocument()
        await expect(canvas.getByText('Freeform full load')).toBeInTheDocument()
    },
}

export const PricedEachWay = {
    args: { lane: lane_of(huola_assah_route.route_id), route: huola_assah_route, direction: huola_assah_route.route_id },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('radio', { name: 'Both directions' })).toBeNull()
        await expect(canvas.getByRole('radio', { name: /Huola · Bombeldo's Factory → Assah/ })).toBeChecked()
        await expect(canvas.getByText(/each is edited on its own/)).toBeInTheDocument()
        await expect(canvas.getByRole('switch', { name: 'Shadow contracts' })).toBeChecked()
        await expect(canvas.getByRole('button', { name: 'Save' })).toBeInTheDocument()
    },
}

export const SaveError = {
    args: { error: 'That did not work. Nothing changed.' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('That did not work. Nothing changed.')
    },
}
