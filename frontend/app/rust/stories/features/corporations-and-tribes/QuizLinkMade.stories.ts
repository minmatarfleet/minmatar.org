import { expect, within } from 'storybook/test'
import QuizLinkMade from '@components/blocks/quiz_links/QuizLinkMade.astro'
import { named_link } from '../../../fixtures/features/quiz_links'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Corporations and tribes/QuizLinkMade',
    component: QuizLinkMade,
    parameters: {
        docs: { description: { component: 'A new quiz link, ready to copy. One made for a pilot comes with a message that says we see what they do with it.' } },
    },
    args: { link: named_link({ name: 'r/evejobs, Dec 24' }) },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'r/evejobs, Dec 24' })).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Copy link' })).toBeInTheDocument()
    },
}

export const OnePilot = {
    args: { link: named_link({ name: 'Sten Orlo', place: 'pilot' }) },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect((canvas.getByLabelText('Message to send') as HTMLTextAreaElement).value).toContain('The link shows us what you did with it.')
        await expect(canvas.getByRole('button', { name: 'Copy message' })).toBeInTheDocument()
    },
}
