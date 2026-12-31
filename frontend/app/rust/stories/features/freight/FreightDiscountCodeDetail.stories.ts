import { expect, within } from 'storybook/test'
import FreightDiscountCodeDetail from '@components/blocks/freight/FreightDiscountCodeDetail.astro'
import { expired_code, winter_code_detail } from '../../../fixtures/features/freight-discounts'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightDiscountCodeDetail',
    component: FreightDiscountCodeDetail,
    parameters: {
        docs: {
            description: {
                component: 'One discount code in Freight settings: switch it, move its last day, its contracts and who changed it.',
            },
        },
    },
    argTypes: {
        detail: { control: 'object', description: '`FreightDiscountCodeDetail`.' },
        url: { control: 'text', description: 'The settings partial for the section.' },
        error: { control: 'text', description: 'Why the last change failed.' },
        today: { control: 'text', description: 'Earliest last day.' },
    },
    args: {
        detail: winter_code_detail,
        url: '/partials/freight_settings_component/?part=discounts',
        today: '2026-12-06',
    },
}

export const Used = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'WINTER20' })).toBeVisible()
        await expect(canvas.getByText('Pilot E')).toBeVisible()
        await expect(canvas.getByText(`Chief A changed the last day from ${eve_day_short('en', '2026-12-15')} to ${eve_day_short('en', '2026-12-31')}`)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Switch off' })).toBeVisible()
    },
}

export const NotUsedYet = {
    args: { detail: { ...winter_code_detail, contracts: [], delivered_discount: 0 } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No contracts have used this code')).toBeVisible()
    },
}

export const Expired = {
    args: { detail: { ...winter_code_detail, code: expired_code } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('button', { name: /^Switch/ })).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Save last day' })).toBeVisible()
    },
}
