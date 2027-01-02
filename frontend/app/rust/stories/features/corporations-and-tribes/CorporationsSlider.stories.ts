import { expect, userEvent, waitFor, within } from 'storybook/test'
import CorporationsSlider from '@components/blocks/CorporationsSlider.astro'
import { corporations_busy, corporations_typical } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/CorporationsSlider',
    component: CorporationsSlider,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: "The slides of Our corporations (`/alliance/corporations/`), with CorporationLogoRow and the quiz button under them. Members of the alliance also get Bring your corporation (`can_bring`).",
            },
        },
    },
    argTypes: {
        corporations: { control: 'object' },
        can_bring: { control: 'boolean', description: 'Offers Bring your corporation.' },
    },
    args: { corporations: corporations_typical },
}

const shown = (root: HTMLElement) =>
    [...root.querySelectorAll<HTMLElement>('.corporation-logo-row li')].filter((logo) => !logo.hidden)
const names = (root: HTMLElement) => shown(root).map((logo) => logo.querySelector('img')?.alt)
const opened = (root: HTMLElement) => root.querySelector('.corporation-logo.is-selected img')?.getAttribute('alt')

export const Visitor = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).queryByRole('link', { name: 'Bring your corporation' })).toBeNull()
    },
}

export const Member = {
    args: { can_bring: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Bring your corporation' })).toBeInTheDocument()
    },
}

/** Twenty logos: five on show, and the arrows and the logos turn the row. */
export const ManyCorporations = {
    args: { corporations: corporations_busy },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const start = names(canvasElement)
        await expect(start).toHaveLength(5)
        await expect(start[2]).toBe(opened(canvasElement))

        await userEvent.click(canvas.getByRole('button', { name: 'Next slide' }))
        await waitFor(() => expect(names(canvasElement).slice(0, 4)).toEqual(start.slice(1)))
        await waitFor(() => expect(opened(canvasElement)).toBe(start[3]))
        await expect(shown(canvasElement)).toHaveLength(5)

        // The first logo, two back: it lands in the middle and keeps the focus.
        const first = shown(canvasElement)[0].querySelector('button') as HTMLButtonElement
        await userEvent.click(first)
        await waitFor(() => expect(names(canvasElement)[2]).toBe(start[1]))
        await waitFor(() => expect(opened(canvasElement)).toBe(start[1]))
        await expect(shown(canvasElement)).toHaveLength(5)
        await expect(document.activeElement).toBe(first)
    },
}
