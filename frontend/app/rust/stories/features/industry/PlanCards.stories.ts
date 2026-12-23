import { expect, within } from 'storybook/test'
import PlanCards from '@components/blocks/build_planner/PlanCards.astro'
import { plan_ready, saved_plans } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/PlanCards',
    component: PlanCards,
    parameters: {
        docs: {
            description: {
                component: 'The pilot\'s unfinished plans on the build planner\'s first screen (`/industry/planner/`), in place of `BuildIdeas`: how far each is and what is next.',
            },
        },
    },
    argTypes: {
        plans: { control: 'object', description: 'What `get_saved_plans()` returned, at least one.' },
    },
    args: { plans: saved_plans },
}

export const Plans = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Your plans' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /20 Sabre.*267M.*Buy 32 items in Jita/ })).toHaveAttribute('href', '/industry/planner/plans/7/')
        await expect(canvas.getByRole('link', { name: /20 Hurricane.*Sell in Amamake/ })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /5 Scimitar.*Ready/ })).toBeVisible()
    },
}

/** One plan, whose jobs are ready. */
export const JobsReady = {
    args: { plans: [plan_ready] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: /Your jobs are ready/ })).toBeVisible()
    },
}
