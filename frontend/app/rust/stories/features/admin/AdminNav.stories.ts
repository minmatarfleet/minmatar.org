import { expect, userEvent, waitFor, within } from 'storybook/test'
import AdminNav from '@components/blocks/admin/AdminNav.astro'
import { admin_areas, own_corporation } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminNav',
    component: AdminNav,
    parameters: {
        docs: {
            description: {
                component: 'The list on the left of Admin (`/admin/`): the areas a person can manage, with the screens of the open one. On a phone it is the whole page. Built by `admin_nav` in `helpers/admin.ts`.',
            },
        },
    },
    argTypes: {
        areas: { control: false, description: 'The areas and their screens, from `admin_nav`.' },
    },
    args: { areas: admin_areas },
}

export const Areas = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Freight' })).toHaveAttribute('aria-current', 'page')
        await expect(canvas.getByRole('link', { name: 'Tribes' })).toHaveAttribute('href', '#tribes')
        const content = canvas.getByText('Content').closest('details') as HTMLDetailsElement
        await expect(content.open).toBe(false)
        await userEvent.click(canvas.getByText('Content'))
        await waitFor(() => expect(content.open).toBe(true))
    },
}

export const OwnCorporation = {
    args: { areas: own_corporation },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Requirements' })).toBeVisible()
        await expect(canvasElement.querySelector('details')?.open).toBe(true)
    },
}
