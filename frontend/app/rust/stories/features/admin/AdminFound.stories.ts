import { expect, within } from 'storybook/test'
import AdminFound from '@components/blocks/admin/AdminFound.astro'
import { admin_found } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminFound',
    component: AdminFound,
    parameters: {
        docs: {
            description: {
                component: 'What "Find a setting" found: settings with their value now, under the screen they are on. On a phone the unit is left out.',
            },
        },
    },
    argTypes: {
        groups: { control: false, description: 'Screens and their settings, from `found_groups()`.' },
        query: { control: 'text', description: 'What was typed; its words are marked.' },
    },
    args: { groups: admin_found, query: 'jita' },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Jita ⇄ Rens/ })).toHaveTextContent('300 / 350')
        await expect(canvas.getByRole('link', { name: /In demand/ })).toHaveTextContent('80%')
        await expect(canvasElement.querySelectorAll('mark')).toHaveLength(3)
    },
}

export const Nothing = {
    args: { groups: [], query: 'jitta' },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Nothing found for “jitta”')).toBeInTheDocument()
    },
}
