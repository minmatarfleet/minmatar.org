import { expect, within } from 'storybook/test'
import FittingCheck from '@components/blocks/FittingCheck.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_fits, fit_check_over, fit_check_signed_out, fit_check_skills } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingCheck',
    component: FittingCheck,
    parameters: { docs: { description: { component: 'Whether a fit fits with one of the viewer’s characters: the CPU and power grid with only the overage in numbers, what to train, and the swaps that make it fit now. Signed out it is every skill at V. From `GET /api/fittings/{id}/check`; picking another character asks again.' } } },
    argTypes: {
        fitting_id: { control: 'number', description: 'The fitting.' },
        check: { control: 'object', description: 'The answer (`FittingCheck`).' },
        signed_in: { control: 'boolean', description: 'Signed out it offers signing in.' },
        page_url: { control: 'text', description: 'Where signing in comes back to.' },
    },
    args: { fitting_id: 1, check: fit_check_over, signed_in: true, page_url: 'https://my.minmatar.org/ships/fittings/normal/1/' },
}

export const Over = {
    name: 'Over on CPU, two swaps away',
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByRole('heading', { name: 'It doesn’t fit' })).toBeVisible()
        await expect(view.getByText('16.5 over')).toBeVisible()
        await expect(view.queryAllByText(/over$/)).toHaveLength(1)
        await expect(view.getByText('5 days')).toBeVisible()
        await expect(view.getByText('Swap 2 modules and it fits')).toBeVisible()
        await expect(view.getByText('−10 CPU')).toBeVisible()
        await expect(view.getByText('Copy with swaps')).toBeVisible()
    },
}

export const Fits = {
    args: { check: fit_check_fits },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByRole('heading', { name: 'It fits' })).toBeVisible()
        await expect(view.queryByText('Show missing skills')).toBeNull()
        await expect(view.queryByText('Copy with swaps')).toBeNull()
    },
}

export const SkillsMissing = {
    name: 'Fits, but the skills are missing',
    args: { check: fit_check_skills },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByRole('heading', { name: 'Skills missing' })).toBeVisible()
        await expect(view.getByText('Under a day')).toBeVisible()
    },
}

export const SignedOut = {
    args: { check: fit_check_signed_out, signed_in: false },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('Every skill at V')).toBeVisible()
        await expect(view.getByRole('link', { name: 'Sign in to use your skills' })).toBeVisible()
    },
}
