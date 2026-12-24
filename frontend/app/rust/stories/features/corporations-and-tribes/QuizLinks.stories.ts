import { expect, userEvent, waitFor, within } from 'storybook/test'
import QuizLinks from '@components/blocks/quiz_links/QuizLinks.astro'
import { quiz_links } from '../../../fixtures/features/quiz_links'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Corporations and tribes/QuizLinks',
    component: QuizLinks,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'Corporation applications › Links: named links to the quiz, and what came of each. A line opens into its address and the corporations it matched people with.' } },
    },
    args: { links: quiz_links },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const line = canvas.getByRole('button', { name: 'r/evejobs, Dec 23' })
        await userEvent.click(line)
        await waitFor(() => expect(line).toHaveAttribute('aria-expanded', 'true'))
        await expect(await canvas.findByRole('heading', { name: '45 finished the quiz and matched with' })).toBeVisible()
        await expect(canvas.getByText('Soltech Armada')).toBeVisible()
        await expect(canvas.getByDisplayValue('my.minmatar.org/go/k7m2xq/quiz')).toBeVisible()
    },
}

export const Renaming = {
    args: { open: 'p8vn3d', rename: { name: 'Fanfest', error: 'Couldn’t rename it. Try again.' } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByDisplayValue('Fanfest')).toBeVisible()
        await expect(canvas.getByRole('alert')).toHaveTextContent('Try again')
    },
}

export const Empty = {
    args: { links: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No links yet')).toBeInTheDocument()
    },
}
