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

/** Pressing the code copies it and says so. */
export const PressingTheCode = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        // The browser the stories are tested in has no clipboard: record the copy.
        const copied: string[] = []
        const { clipboard } = navigator
        Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (text: string) => { copied.push(text) } } })
        try {
            await userEvent.click(canvas.getByRole('button', { name: 'Copy code MINMATAR' }))
            await waitFor(() => expect(canvas.getByText('Copied!')).toBeVisible())
            await expect(copied).toEqual(['MINMATAR'])
        } finally {
            Object.defineProperty(navigator, 'clipboard', { configurable: true, value: clipboard })
        }
    },
}
