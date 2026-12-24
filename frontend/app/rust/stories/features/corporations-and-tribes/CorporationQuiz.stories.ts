import { expect, userEvent, waitFor, within } from 'storybook/test'
import CorporationQuiz from '@components/blocks/CorporationQuiz.astro'

export default {
    title: 'Features/Corporations and tribes/CorporationQuiz',
    component: CorporationQuiz,
    parameters: {
        docs: {
            description: {
                component: [
                    'The corporation quiz\'s questions (`/alliance/corporations/quiz/`): a tap answers one and opens the next, and the last opens the result (CorporationQuizResult) with the answers in its address. Only experienced pilots are asked about alts and capitals.',
                    'The address\'s hash says which question shows, so the browser\'s Back works, and the answers stay in the tab. `via` is the code of the recruitment link the pilot came through; it goes on to the result and the application.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        via: { control: 'text', description: "The recruitment link's code, if any." },
    },
    args: { via: '' },
}

const QUESTIONS = ['What do you want to do?', 'When do you play?', 'How experienced are you?', 'What size of corporation?']
const CHARACTERS = 'Any alts or capitals?'

async function answer(canvasElement: HTMLElement, answers: RegExp[]) {
    const canvas = within(canvasElement)
    // The address and the answers outlive a story: start at the first question.
    location.hash = ''
    for (const [index, name] of answers.entries()) {
        await userEvent.click(await canvas.findByRole('button', { name }))
        const next = QUESTIONS[index + 1]
        await waitFor(() => expect(canvas.getByRole('heading', { name: next })).toBeVisible())
    }
}

export const Activity = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        location.hash = ''
        await waitFor(() => expect(canvas.getByRole('heading', { name: QUESTIONS[0] })).toBeVisible())
        await expect(canvas.getByRole('link', { name: 'Our corporations' })).toBeVisible()
    },
}

export const When = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await answer(canvasElement, [/^Small gangs/])
    },
}

export const Experience = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await answer(canvasElement, [/^Small gangs/, /^Evenings/])
    },
}

/** Only for experienced pilots, who then have five questions. */
export const Characters = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await answer(canvasElement, [/^Small gangs/, /^Evenings/])
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: /^Experienced/ }))
        await waitFor(() => expect(canvas.getByRole('heading', { name: CHARACTERS })).toBeVisible())
        await expect(canvas.getByText('Question 4 of 5')).toBeInTheDocument()
        await userEvent.click(canvas.getByRole('button', { name: /^A few alts/ }))
        await waitFor(() => expect(canvas.getByRole('heading', { name: QUESTIONS[3] })).toBeVisible())
        await userEvent.click(canvas.getByRole('button', { name: 'Back' }))
        await waitFor(() => expect(canvas.getByRole('heading', { name: CHARACTERS })).toBeVisible())
    },
}

export const Size = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await answer(canvasElement, [/^Small gangs/, /^Evenings/, /^New to PvP/])
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Question 4 of 4')).toBeInTheDocument()
        await userEvent.click(canvas.getByRole('button', { name: 'Back' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: /^New to PvP/ })).toHaveAttribute('aria-pressed', 'true'))
        await userEvent.click(canvas.getByRole('button', { name: /^New to PvP/ }))
        await waitFor(() => expect(canvas.getByRole('heading', { name: QUESTIONS[3] })).toBeVisible())
    },
}
