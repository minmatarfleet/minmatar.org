import { expect, within } from 'storybook/test'
import StoryEra from '@components/blocks/story/StoryEra.astro'
import { get_chronicle_eras_with_chapters } from '@/data/rat-chronicle'

type Play = { canvasElement: HTMLElement }

const eras = get_chronicle_eras_with_chapters()
const era_args = (id: string) => eras.find((group) => group.era.id === id)

export default {
    title: 'Features/Content/StoryEra',
    component: StoryEra,
    parameters: {
        docs: {
            description: {
                component: 'One era on the front page of Our story: its name, years and one line, then a cover with its number and title for each chapter, over that system\'s sky. On phones the covers are one row that slides sideways and the line goes. The covers are 5 by 7, made by hand in `public/images/rat-chronicle/covers/`.',
            },
        },
    },
    argTypes: {
        join: { control: 'boolean', description: '"Be in the next chapter" in the space after the covers: the last era, for visitors who aren\'t signed in.' },
    },
    args: era_args('auga'),
}

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'The Auga Era' })).toBeVisible()
        await expect(canvas.getAllByRole('link')).toHaveLength(3)
        await expect(canvas.getByRole('link', { name: '2 The Siege of Auga' })).toHaveAttribute('href', '/alliance/story/the-siege-of-auga/')
    },
}

export const TwoChapters = {
    args: era_args('vard'),
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(2)
    },
}

export const JoinUs = {
    args: { ...era_args('amamake'), join: true },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Be in the next chapter' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Find a corporation' })).toHaveAttribute('href', '/alliance/corporations/')
    },
}
