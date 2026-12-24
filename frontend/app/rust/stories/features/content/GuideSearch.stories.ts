import { expect, within } from 'storybook/test'
import GuideSearch from '@components/blocks/guides/GuideSearch.astro'

type Play = { canvasElement: HTMLElement }

export default {
    title: 'Features/Content/GuideSearch',
    component: GuideSearch,
    parameters: {
        docs: {
            description: {
                component: [
                    'Search over every guide. A result is the part of a guide that matched and opens the guide there. With no match it names what was typed and shows the most read guides, and a pilot who can open Mentors gets a button to ask one.',
                    'It wraps the Learning Center\'s front page, which its results replace while something is typed. htmx loads `/partials/guide_search_component/`, which also puts the search in the address. In Storybook there is no partial, so each scenario starts with its search.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        query: { control: 'text', description: 'The search the page opened with (`?q=`).' },
    },
    args: { query: '' },
}

export const Empty = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('searchbox', { name: 'Search guides' })).toBeVisible()
        await expect(canvasElement.querySelector('.guide-results')).toBeNull()
    },
}

export const Results = {
    args: { query: 'thrasher' },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: /Thrasher Fleet Issue/ })).toBeVisible()
    },
}

export const NothingFound = {
    args: { query: 'zorblax' },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No guide on “zorblax” yet')).toBeVisible()
        await expect(canvas.getByRole('heading', { name: 'Most read' })).toBeVisible()
        await expect(canvas.queryByRole('link', { name: 'Ask a mentor' })).toBeNull()
    },
}
