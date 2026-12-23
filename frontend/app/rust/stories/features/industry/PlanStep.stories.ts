import { expect, userEvent, waitFor, within } from 'storybook/test'
import PlanStep from '@components/blocks/build_planner/PlanStep.astro'
import {
    plan_all_stock, plan_buy, plan_helper, plan_invent, plan_react, plan_ready, plan_refine, plan_sell, plan_ship, plan_stock, plan_waiting,
} from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/PlanStep',
    component: PlanStep,
    parameters: {
        docs: {
            description: {
                component: 'A saved plan\'s steps and what to do in one of them (`/industry/planner/plans/<id>/`). The buttons post to `build_plan_step_component`, which swaps all of it; on a phone they sit in the bar at the bottom.',
            },
        },
    },
    argTypes: {
        plan: { control: 'object', description: 'What `get_saved_plan()` returned: the plan, and in `current` the step to show.' },
    },
    args: { plan: plan_buy },
}

const heading = (canvasElement: HTMLElement, name: string | RegExp) => within(canvasElement).getByRole('heading', { name })

export const Buy = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(heading(canvasElement, 'Buy 32 items in Jita')).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Copy Multibuy' })).toBeVisible()
        await expect(within(canvasElement).getByRole('link', { name: 'Buy' })).toHaveAttribute('aria-current', 'step')
    },
}

/** Part of it was in the pilot's hangar, so it isn't on the list. */
export const BuySomeFromStock = {
    args: { plan: plan_stock },
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: '2 from your stock' }))
        await waitFor(() => expect(within(document.body).getByText('4,200,000')).toBeVisible())
    },
}

/** All of it was. */
export const NothingToBuy = {
    args: { plan: plan_all_stock },
    play: async ({ canvasElement }: Ctx) => {
        await expect(heading(canvasElement, 'Nothing to buy')).toBeVisible()
        await expect(within(canvasElement).queryByRole('button', { name: 'Copy Multibuy' })).toBeNull()
    },
}

export const Ship = {
    args: { plan: plan_ship },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Buy, done' })).toBeVisible()
        await expect(within(canvasElement).getByText('442,909,084', { selector: 'b' })).toBeVisible()
    },
}

/** The pilot refines: their characters by yield. Picking one is remembered. */
export const Refine = {
    args: { plan: plan_refine },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('radio')[0]).toBeChecked()
        await expect(canvas.getByRole('link', { name: 'Get help' })).toHaveAttribute('href', expect.stringContaining('tab=refining'))
    },
}

/** Another member refines it: the ore to send, what comes back, and what that leaves short. */
export const SomeoneRefines = {
    args: { plan: plan_helper },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(heading(canvasElement, /^Send your ore to /)).toBeVisible()
        await expect(canvas.getByText('This yield leaves you short. Also buy 12,400 Mexallon.')).toBeVisible()
    },
}

export const Invent = {
    args: { plan: plan_invent },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Copy Thrasher Blueprint')).toBeVisible()
        await expect(within(canvasElement).getByText('Invent Sabre Blueprint')).toBeVisible()
    },
}

/** Each character's own jobs. */
export const React = {
    args: { plan: plan_react },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fernite Carbide')).toBeVisible()
        await userEvent.click(canvas.getAllByRole('radio')[1])
        await waitFor(() => expect(canvas.getByText('Fullerides')).toBeVisible())
    },
}

export const Waiting = {
    args: { plan: plan_waiting },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(heading(canvasElement, /^Ready /)).toBeVisible()
        await expect(canvas.getByRole('checkbox', { name: 'Ping me on Discord' })).toBeChecked()
        await expect(canvas.getByRole('button', { name: 'Not started yet' })).toBeVisible()
    },
}

/** EVE showed the jobs, so there is nothing to take back. */
export const Ready = {
    args: { plan: plan_ready },
    play: async ({ canvasElement }: Ctx) => {
        await expect(heading(canvasElement, 'Your jobs are ready')).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Next step' })).toBeVisible()
    },
}

export const Sell = {
    args: { plan: plan_sell },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('48,090,000', { selector: 'b' })).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Finish' })).toBeVisible()
    },
}

/** Looking at a step the plan isn't at. */
export const AnotherStep = {
    args: { plan: { ...plan_ship, stage: 4 } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'I’m at this step' })).toBeVisible()
        await expect(within(canvasElement).queryByRole('button', { name: 'I’ve shipped it' })).toBeNull()
    },
}
