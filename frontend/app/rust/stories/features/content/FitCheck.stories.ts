import { expect, within } from 'storybook/test'
import FitCheck from '@components/blocks/FitCheck.astro'
import { fit_check_ok, fit_check_short } from '../../../fixtures/features/content'

export default {
    title: 'Features/Content/FitCheck',
    component: FitCheck,
    parameters: {
        docs: {
            description: {
                component: 'The fitting engine\'s answer for a proposed fit: whether it goes together with every skill at V, the CPU, power grid and calibration it uses, and what it has too many of. What runs short is red. Shown on a change request in the doctrine review stream.',
            },
        },
    },
    argTypes: {
        fit_check: { control: 'object', description: 'The check from the change request detail.' },
    },
    args: { fit_check: fit_check_ok },
}

export const Fits = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fits at all skills V')).toBeVisible()
        await expect(canvas.getByText('CPU 512.5 / 531.3')).toBeVisible()
        await expect(canvasElement.querySelector('.is-short')).toBeNull()
    },
}

export const RunsShort = {
    args: { fit_check: fit_check_short },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Doesn’t fit at all skills V')).toBeVisible()
        await expect(canvas.getByText('CPU 548.2 / 531.3')).toHaveClass('is-short')
        await expect(canvas.getByText('Power grid 1,650 / 1,687.5')).not.toHaveClass('is-short')
        await expect(canvas.getByText('Too many high-slot modules')).toBeVisible()
        await expect(canvas.getByText('Too many drones')).toBeVisible()
    },
}
