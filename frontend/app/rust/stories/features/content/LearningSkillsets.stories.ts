import { expect, waitFor, within, userEvent } from 'storybook/test'
import LearningSkillsets from '@components/blocks/LearningSkillsets.astro'
import { skillsets_typical, pilot } from '../../../fixtures/features/content'

export default {
    title: 'Features/Content/LearningSkillsets',
    component: LearningSkillsets,
    parameters: {
        docs: {
            description: {
                component: [
                    'The Skillsets section of the learning centre: filter chips by category and a grid of skillset cards with the pilot\'s progress. A signed-out visitor gets a log-in button.',
                    'It is the `#skillsets` section of `/learning/skillplans/`. Filtering is Alpine-only and works over the cards already rendered. The scenarios show a pilot with progress, a pilot with no skillsets and a signed-out visitor.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        label: { control: 'text', description: 'The list\'s accessible name.' },
        empty_text: { control: 'text', description: 'Shown when there is nothing to list and no login button.' },
        skillsets: { control: 'object', description: 'The pilot\'s skillsets with progress and missing skills.' },
        character: { control: 'object', description: 'The pilot whose progress is shown; null when signed out.' },
        login_href: { control: 'text', description: 'ESI login link for a signed-out visitor.' },
        login_label: { control: 'text' },
    },
    args: {
        label: 'Skill plans',
        empty_text: 'No skill plans',
        skillsets: skillsets_typical,
        character: pilot,
        login_href: null,
        login_label: 'Sign in to view skill plans',
    },
}

export const WithProgress = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('region', { name: 'Skill plans' })).toBeVisible()
        await expect(canvas.getByText('Magic 14')).toBeVisible()
        await expect(canvasElement.querySelectorAll('.skillsets-catalog__item').length).toBe(6)
        await expect(canvas.getByText('Completed')).toBeVisible()
        await expect(canvas.getByText('Revelation/RNI')).toBeVisible()
    },
}

// Browser only: Alpine's x-bind on aria-pressed does not settle under happy-dom, so the filter is exercised in Chromium.
export const FilterByCategory = {
    tags: ['browser'],
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const visible = () => Array.from(canvasElement.querySelectorAll<HTMLElement>('.skillsets-catalog__item')).filter(el => el.style.display !== 'none')
        await waitFor(() => expect(canvas.getByRole('button', { name: /All categories/ })).toHaveAttribute('aria-pressed', 'true'))
        await expect(visible().length).toBe(6)
        // Filters are Alpine-only: they hide cards already on the page.
        await userEvent.click(canvas.getByRole('button', { name: /Capitals/ }))
        await waitFor(() => expect(visible().length).toBe(2))
        await expect(canvas.getByRole('button', { name: /Capitals/ })).toHaveAttribute('aria-pressed', 'true')
        await userEvent.click(canvas.getByRole('button', { name: /New Players/ }))
        await waitFor(() => expect(visible().length).toBe(2))
    },
}

export const NoSkillsets = {
    args: { skillsets: [] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText('No skill plans')).toBeVisible()
    },
}

export const SignedOut = {
    args: { skillsets: [], character: null, login_href: '/auth/sso/?scopes=skills' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const login = within(canvasElement).getByRole('link', { name: 'Sign in to view skill plans' })
        await expect(login).toHaveAttribute('href', '/auth/sso/?scopes=skills')
    },
}
