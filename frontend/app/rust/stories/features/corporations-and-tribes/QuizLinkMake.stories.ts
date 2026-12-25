import { expect, userEvent, waitFor, within } from 'storybook/test'
import QuizLinkMake from '@components/blocks/quiz_links/QuizLinkMake.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Corporations and tribes/QuizLinkMake',
    component: QuizLinkMake,
    parameters: {
        docs: { description: { component: 'The dialog that makes a quiz link: where it goes, and its name, filled in from the place and today.' } },
    },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const page = within(canvasElement.ownerDocument.body)
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Make a link' }))
        const name = await page.findByRole('textbox', { name: 'Name' })
        await waitFor(() => expect((name as HTMLInputElement).value).toMatch(/^r\/evejobs, /))
        await userEvent.click(page.getByRole('radio', { name: 'r/eve' }))
        await waitFor(() => expect((name as HTMLInputElement).value).toMatch(/^r\/eve, /))
    },
}

/** A pilot has no name to guess. */
export const OnePilot = {
    play: async ({ canvasElement }: Ctx) => {
        const page = within(canvasElement.ownerDocument.body)
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Make a link' }))
        await userEvent.click(await page.findByRole('radio', { name: 'One pilot' }))
        await waitFor(() => expect(page.getByRole('textbox', { name: 'Pilot’s name' })).toHaveValue(''))
    },
}
