import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingSkillPlan from '@components/blocks/FittingSkillPlan.astro'
import type { PlayArgs } from './_helpers'
import { fit_plan_pilot, fit_plan_signed_out, skill_plan_empty } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingSkillPlan',
    component: FittingSkillPlan,
    parameters: { docs: { description: { component: 'A fit’s Minimum and Optimal skill plans, on an opened fit’s Skill plan tab. Signed out it is the whole plan in skill points. Signed in it is what the pilot has left to train and how long that takes; the switch brings back the skills they have. From `GET /api/fittings/{id}/skill-plan`; picking another character sends it again.' } } },
    argTypes: {
        plan: { control: 'object', description: 'The plan (`FittingSkillPlan`); `pilot` is null signed out.' },
        oob: { control: 'boolean', description: 'Sent out of band by the check partial.' },
    },
    args: { plan: fit_plan_pilot },
}

export const Pilot = {
    name: 'What a pilot has left',
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('210,745 SP, 4 days')).toBeVisible()
        await expect(view.getByText('2,246,400 SP')).not.toBeVisible()
        await userEvent.click(view.getByRole('checkbox', { name: 'Hide skills Bear has' }))
        await waitFor(() => expect(view.getByText('2,246,400 SP')).toBeVisible())
        await waitFor(() => expect(view.getByText('210,745 SP, 4 days')).not.toBeVisible())
    },
}

export const SignedOut = {
    args: { plan: fit_plan_signed_out },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('2,246,400 SP')).toBeVisible()
        await expect(view.queryByRole('checkbox')).toBeNull()
        await expect(view.queryByText(/day/)).toBeNull()
    },
}

export const NothingLeft = {
    name: 'A pilot with every skill',
    args: { plan: { ...fit_plan_pilot, pilot: { ...fit_plan_pilot.pilot, minimum: skill_plan_empty, optimal: skill_plan_empty } } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByText('Nothing left to train')[0]).toBeVisible()
    },
}
