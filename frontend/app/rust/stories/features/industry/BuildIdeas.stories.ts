import { expect, within } from 'storybook/test'
import BuildIdeas from '@components/blocks/build_planner/BuildIdeas.astro'
import { build_ideas } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/BuildIdeas',
    component: BuildIdeas,
    parameters: {
        docs: {
            description: {
                component: 'Ships worth building on the build planner\'s first screen (`/industry/planner/`). Celery works them out every hour; the page leaves the block out when there are none.',
            },
        },
    },
    argTypes: {
        ideas: { control: 'object', description: 'What `get_build_ideas()` returned, at least one.' },
        location: { control: 'text', description: 'The location the pilot came to build at.' },
    },
    args: { ideas: build_ideas },
}

export const Ideas = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Selling in Amamake' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /Hurricane.*12M\sISK each.*39 sold in 4 weeks/ })).toBeVisible()
    },
}

/** Opened from a structure's page: the links keep its location. */
export const FromAStructure = {
    args: { ideas: build_ideas.slice(0, 1), location: 'huola' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: /Hurricane/ })).toHaveAttribute('href', expect.stringContaining('location=huola'))
    },
}
