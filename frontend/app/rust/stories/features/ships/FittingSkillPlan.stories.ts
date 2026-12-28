import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingSkillPlan from '@components/blocks/FittingSkillPlan.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_fits, fit_check_over, fit_check_signed_out, fit_plan_pilot, fit_plan_signed_out, skill_plan_empty } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingSkillPlan',
    component: FittingSkillPlan,
    parameters: { docs: { description: { component: 'The Skill plan tab of an opened fit: whose skills, what is left to train until Ready to fly or Fully trained, and the modules to swap until then. Signed out it is the whole plan in skill points, grouped by why each skill is there. From `GET /api/fittings/{id}/skill-plan` and `/check`; picking another character sends it again.' } } },
    argTypes: {
        fitting_id: { control: 'number', description: 'The fitting.' },
        plan: { control: 'object', description: 'The plan (`FittingSkillPlan`); `pilot` is null signed out. Null for a fit not rated yet.' },
        check: { control: 'object', description: 'The characters to pick from, and the swaps (`FittingCheck`).' },
        signed_in: { control: 'boolean', description: 'Signed out it offers signing in.' },
        page_url: { control: 'text', description: 'Where signing in comes back to.' },
        oob: { control: 'boolean', description: 'Sent out of band by the check partial.' },
    },
    args: { fitting_id: 1, plan: fit_plan_pilot, check: fit_check_over, signed_in: true, page_url: 'https://my.minmatar.org/ships/fittings/normal/1/' },
}

export const Pilot = {
    name: 'What a pilot has left, and the swaps',
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getAllByText('IV → V')[0]).toBeVisible()
        await expect(view.getByText('4 days')).toBeVisible()
        await expect(view.queryByRole('heading', { name: 'Core skills' })).toBeNull()
        await expect(view.getByRole('heading', { name: 'Swap 2 modules to fit' })).toBeVisible()
        await expect(view.getByText('for Damage Control II')).toBeVisible()
        await userEvent.selectOptions(view.getByRole('combobox', { name: 'Train until' }), 'Fully trained')
        await waitFor(() => expect(view.getByText('101 days')).toBeVisible())
        await waitFor(() => expect(view.getByText('4 days')).not.toBeVisible())
    },
}

export const SignedOut = {
    args: { plan: fit_plan_signed_out, check: fit_check_signed_out, signed_in: false },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('With every skill at V')).toBeVisible()
        await expect(view.getByRole('link', { name: 'Sign in to use yours' })).toBeVisible()
        await expect(view.getByText('2,246,400 SP')).toBeVisible()
        await expect(view.getAllByRole('heading', { name: 'Magic 14' })[0]).toBeVisible()
        await expect(view.queryByText(/day/)).toBeNull()
    },
}

export const NothingLeft = {
    name: 'A pilot with every skill',
    args: { check: fit_check_fits, plan: { ...fit_plan_pilot, pilot: { ...fit_plan_pilot.pilot, minimum: skill_plan_empty, optimal: skill_plan_empty } } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByText('Nothing left to train')[0]).toBeVisible()
        await expect(within(canvasElement).queryByText('Copy skill plan')).toBeNull()
    },
}

export const NotRated = {
    name: 'No plan yet',
    args: { plan: null, check: fit_check_fits },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('No skill plan yet')).toBeVisible()
    },
}
