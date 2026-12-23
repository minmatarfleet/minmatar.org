import { expect, waitFor, userEvent, within } from 'storybook/test'
import SrpSupportBar from '@components/blocks/SrpSupportBar.astro'

export default {
    title: 'Features/Fleets/SrpSupportBar',
    component: SrpSupportBar,
    parameters: {
        docs: {
            description: {
                component: 'The bar at the bottom of the Ship Reimbursement tabs: the Markee Dragon code (press to copy) and one button that opens the shop. It sticks to the bottom of the screen inside a parent as tall as the screen (SrpPage).',
            },
        },
    },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Copy code MINMATAR' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /Buy PLEX or game time/ })).toHaveAttribute('href', '/markee/')
    },
}

/** The code is a button: pressing it copies it, and it stays on the page. */
export const PressingTheCode = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const code = canvas.getByRole('button', { name: 'Copy code MINMATAR' })
        await userEvent.click(code)
        await waitFor(() => expect(code).toBeVisible())
        await expect(code).toHaveTextContent('MINMATAR')
    },
}
