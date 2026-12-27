import { expect, within } from 'storybook/test'
import PlanHeader from '@components/blocks/build_planner/PlanHeader.astro'
import { plan_buy, plan_sell } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/PlanHeader',
    component: PlanHeader,
    parameters: {
        docs: {
            description: {
                component: 'The top of a saved plan: under its name, what it earns and costs, and when everything is ready. At the last step it says how long selling takes instead.',
            },
        },
    },
    argTypes: {
        plan: { control: 'object', description: 'What `get_saved_plan()` returned.' },
        oob: { control: 'boolean', description: 'Swapped out of band, next to a changed step.' },
    },
    args: { plan: plan_buy },
}

export const Building = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('8 days')).toBeVisible()
    },
}

export const Selling = {
    args: { plan: plan_sell },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('3 weeks')).toBeVisible()
    },
}
