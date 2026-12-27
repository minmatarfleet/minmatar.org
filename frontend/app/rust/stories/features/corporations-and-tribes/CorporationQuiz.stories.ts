import { expect, userEvent, waitFor, within } from 'storybook/test'
import CorporationQuiz from '@components/blocks/CorporationQuiz.astro'

export default {
    title: 'Features/Corporations and tribes/CorporationQuiz',
    component: CorporationQuiz,
    parameters: {
        docs: {
            description: {
                component: [
                    'The corporation quiz\'s questions (`/alliance/corporations/quiz/`): a tap answers one and opens the next, and the last opens the result (CorporationQuizResult) with the answers in its address. "When do you play?" takes every time that fits, on weekdays and weekends, in the pilot\'s own time and EVE time, then Next. Only experienced pilots are asked about alts and capitals.',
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
        if (index === 1) {
            const box = await canvas.findByRole('checkbox', { name })
            // The answers outlive a story: a second click would take this one back.
            if (!(box as HTMLInputElement).checked) await userEvent.click(box)
            await userEvent.click(await canvas.findByRole('button', { name: 'Next' }))
        } else await userEvent.click(await canvas.findByRole('button', { name }))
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
        const canvas = within(canvasElement)
        const boxes = canvas.getAllByRole<HTMLInputElement>('checkbox')
        await expect(boxes).toHaveLength(8)
        for (const box of boxes) if (box.checked) await userEvent.click(box)
        const next = canvas.getByRole('button', { name: 'Next' })
        await waitFor(() => expect(next).toBeDisabled())
        for (const name of ['Evenings, Weekdays', 'Evenings, Weekends', 'Mornings, Weekends'])
            await userEvent.click(canvas.getByRole('checkbox', { name }))
        await waitFor(() => expect(next).toBeEnabled())
        await expect(canvas.getByRole('checkbox', { name: 'Mornings, Weekends' })).toHaveAccessibleDescription(/(6 AM to noon|06:00 to 12:00).* EVE$/)
    },
}

export const Experience = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await answer(canvasElement, [/^Small gangs/, /^Evenings, Weekdays/])
    },
}

/** Only for experienced pilots, who then have five questions. */
export const Characters = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await answer(canvasElement, [/^Small gangs/, /^Evenings, Weekdays/])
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
        await answer(canvasElement, [/^Small gangs/, /^Evenings, Weekdays/, /^New to PvP/])
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Question 4 of 4')).toBeInTheDocument()
        await userEvent.click(canvas.getByRole('button', { name: 'Back' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: /^New to PvP/ })).toHaveAttribute('aria-pressed', 'true'))
        await userEvent.click(canvas.getByRole('button', { name: /^New to PvP/ }))
        await waitFor(() => expect(canvas.getByRole('heading', { name: QUESTIONS[3] })).toBeVisible())
    },
}
