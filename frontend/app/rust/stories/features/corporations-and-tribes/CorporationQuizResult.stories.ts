import { expect, within } from 'storybook/test'
import CorporationQuizResult from '@components/blocks/CorporationQuizResult.astro'
import { quiz_academy, quiz_experienced, quiz_fits, quiz_mining, quiz_no_stats } from '../../../fixtures/features/corporation-quiz'

export default {
    title: 'Features/Corporations and tribes/CorporationQuizResult',
    component: CorporationQuizResult,
    parameters: {
        docs: {
            description: {
                component: [
                    'The corporation the quiz ends on (`/alliance/corporations/quiz/result/`): its slide\'s art, a line for each answer, Apply, and up to two others with their reason.',
                    'A line that doesn\'t fit is shown with a dash, never hidden. An answer that fits anyone ("A bit of everything", "Either is fine") has no line, and "Experienced" has one only when the corporation asks for something.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        match: { control: 'object' },
        answers: { control: 'object' },
        via: { control: 'text', description: "The recruitment link's code, if any." },
    },
    args: quiz_fits,
}

type Play = { canvasElement: HTMLElement }

export const BestMatch = {
    args: { ...quiz_fits, via: 'k3x9qa' },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Your best match')).toBeVisible()
        await expect(canvas.getAllByText('Fits:')).toHaveLength(3)
        await expect(canvas.getAllByText("Doesn't fit:")).toHaveLength(1)
        await expect(canvas.getByRole('link', { name: 'Apply' }))
            .toHaveAttribute('href', '/alliance/corporations/soltech-armada/apply/?via=k3x9qa')
        await expect(canvas.getByRole('link', { name: /The Dark Tribe/ })).toHaveTextContent('Once you have some kills')
    },
}

export const Academy = {
    args: quiz_academy,
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText("Doesn't fit:")).toBeNull()
        await expect(canvas.getByRole('link', { name: /Rattini Tribe/ })).toHaveTextContent('Once you have 50M skill points')
    },
}

/** "Experienced" gets a line when the corporation asks for something. */
export const AsksForSkillPoints = {
    args: quiz_experienced,
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Experienced')).toBeVisible()
        await expect(canvas.getByText('Alts and capitals')).toBeVisible()
        await expect(canvas.getByText('56 capital pilots')).toBeVisible()
        await expect(canvas.getByText('Asks for 50M skill points')).toBeVisible()
    },
}

export const ClosestMatch = {
    args: quiz_mining,
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Your closest match')).toBeVisible()
    },
}

/** A corporation whose stats aren't in yet, with no art of its own and nobody beside it. */
export const NoStats = {
    args: quiz_no_stats,
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByText(/%/)).toBeNull()
    },
}
