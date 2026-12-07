import { expect, userEvent, within } from 'storybook/test'
import FreightDiscountCodes from '@components/blocks/freight/FreightDiscountCodes.astro'
import { expired_code, route_code, winter_code } from '../../../fixtures/features/freight-discounts'
import { freight_settings_routes } from '../../../fixtures/features/freight-settings'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightDiscountCodes',
    component: FreightDiscountCodes,
    parameters: {
        docs: {
            description: {
                component: 'Freight settings, Discount codes (`/market/freight/routes/?section=discounts`, `freight.manage`): the new-code form and every code with its usage.',
            },
        },
    },
    argTypes: {
        codes: { control: 'object', description: '`FreightDiscountCode[]`, newest first.' },
        routes: { control: 'object', description: 'Live standard routes a code can be limited to.' },
        url: { control: 'text', description: 'The settings partial for this section.' },
        values: { control: 'object', description: 'What was typed, kept after a refused code.' },
        error: { control: 'text', description: 'Why the last change failed.' },
        created: { control: 'text', description: 'The code just made.' },
        today: { control: 'text', description: 'Earliest last day.' },
    },
    args: {
        codes: [winter_code, route_code, expired_code],
        routes: freight_settings_routes,
        url: '/partials/freight_settings_component/?part=discounts',
        today: '2026-12-06',
    },
}

export const Codes = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'WINTER20' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Switch off WINTER20' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Switch on HUOLA25' })).toBeVisible()
        // An expired code can't be switched: move its last day instead.
        await expect(canvas.queryByRole('button', { name: /^Switch .* AUTUMN15$/ })).toBeNull()
    },
}

export const Empty = {
    args: { codes: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No discount codes yet')).toBeVisible()
    },
}

export const PickingRoutes = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByText('Only these routes'))
        await expect(canvas.getByRole('radio', { name: 'Only these routes' })).toBeChecked()
    },
}

export const Refused = {
    args: {
        values: { code: 'WINTER20', percent: '20', last_day: '2026-12-31', scope: 'all', route_ids: [] },
        error: 'WINTER20 is already used. Codes are never reused.',
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Codes are never reused')
        await expect(canvas.getByLabelText('Code')).toHaveValue('WINTER20')
    },
}
