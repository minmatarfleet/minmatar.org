import { expect, waitFor, userEvent, within } from 'storybook/test'
import SrpSupportBar from '@components/blocks/SrpSupportBar.astro'

export default {
    title: 'Features/Fleets/SrpSupportBar',
    component: SrpSupportBar,
    parameters: {
        docs: {
            description: {
                component: 'What the bottom bar (PageBar) shows on the Ship Reimbursement tabs: the Markee Dragon code (press to copy) and one button that opens the shop. SrpPage puts it there with `Viewport`\'s `bar_switcher` slot.',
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
        // What the page's Toast adds (helpers/toast.ts).
        const copied: string[][] = []
        ;(window as any).copy_text = async (...args: string[]) => { copied.push(args) }
        await userEvent.click(canvas.getByRole('button', { name: 'Copy code MINMATAR' }))
        await waitFor(() => expect(copied).toEqual([['MINMATAR', 'MINMATAR copied']]))
    },
}
