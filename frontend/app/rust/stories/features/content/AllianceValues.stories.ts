import { expect, within } from 'storybook/test'
import AllianceValues from '@components/blocks/AllianceValues.astro'

export default {
    title: 'Features/Content/AllianceValues',
    component: AllianceValues,
    parameters: {
        docs: {
            description: {
                component: 'The body of Our values, on its page and in the ContentViewer: a card per value with a drawing of Sneak, what we don\'t tolerate, and the closing line. The columns follow the width it is given: three across on the page, two in the viewer, rows on phones. The words are `alliance.values.*` in `ui.ts`, the drawings are listed in `data/alliance_values.ts`.',
            },
        },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.value-card').length).toBe(7)
        await expect(canvas.getByRole('heading', { name: 'We keep it cool' })).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'cool' })).toHaveAttribute('href', 'https://www.youtube.com/watch?v=0-iRW1SjKTc')
        await expect(canvas.getAllByRole('listitem').length).toBe(3)
    },
}

// As wide as a phone, wherever it is shown: one card a row, the drawing beside the text.
export const PhoneWidth = {
    args: { style: 'max-width: 358px' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const root = canvasElement.querySelector('.alliance-values')
        await expect(root).toHaveAttribute('style', 'max-width: 358px')
        await expect(within(canvasElement).getByRole('heading', { name: 'We like the game' })).toBeInTheDocument()
    },
}
