import { expect, within } from 'storybook/test'
import RatChronicle from '@components/blocks/RatChronicle.astro'

type Play = { canvasElement: HTMLElement }

export default {
    title: 'Features/Content/RatChronicle',
    component: RatChronicle,
    parameters: {
        docs: {
            description: {
                component: 'One chapter of Our story, under its title: when, the verse, the story, its posters as pictures, the people in it, then the next chapter. The chapter\'s page and the content viewer both draw it; here it is as the viewer shows it. With `paged` (the page, inside its `story_parts` scope) the parts are listed beside the text, and phones show one part at a time.',
            },
        },
    },
    argTypes: {
        chapter_id: { control: 'text', description: 'A chapter in `@/data/rat-chronicle`.' },
    },
    args: { chapter_id: 'the-waifu-wars' },
}

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/June to August YC127/)).toBeVisible()
        await expect(canvas.getByRole('heading', { name: 'One Big Voltron' })).toBeVisible()
        await expect(canvas.getByRole('img', { name: 'Waifu Wars E01: Invasion at Aldodan' })).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'Read chapter 8' })).toHaveAttribute('href', '/alliance/story/letting-them-go/')
    },
}

// The first chapter's picture comes after its first paragraph.
export const PictureInTheText = {
    args: { chapter_id: 'rat-genesis' },
    play: async ({ canvasElement }: Play) => {
        const picture = within(canvasElement).getByRole('img', { name: /Illuminated manuscript/ })
        await expect(picture.closest('figure')?.previousElementSibling?.textContent).toContain('As the war engines')
    },
}

export const LastChapter = {
    args: { chapter_id: 'dronelands' },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('link', { name: /Read chapter/ })).toBeNull()
        await expect(canvas.getByRole('heading', { name: 'Be in the next chapter' })).toBeVisible()
    },
}
