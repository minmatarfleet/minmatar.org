import { expect, userEvent, waitFor, within } from 'storybook/test'
import AdminChanges from '@components/blocks/admin/AdminChanges.astro'
import { admin_changes } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminChanges',
    component: AdminChanges,
    parameters: {
        docs: {
            description: {
                component: 'What was changed on the settings a person manages, by day, with Undo. On a phone a row opens for who, when and Undo.',
            },
        },
    },
    argTypes: {
        changes: { control: false, description: 'Changes as the API lists them, newest first.' },
        next_before: { control: 'number', description: 'Where "Show more" starts; none on the last page.' },
        after_day: { control: 'text', description: 'The day the page before ended on, whose heading isn\'t repeated.' },
    },
    args: {
        changes: admin_changes,
        next_before: 6,
    },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('SRP, Guardian, amount')).toBeInTheDocument()
        await expect(canvas.getByText('200M → 220M')).toBeInTheDocument()
        await expect(canvas.getByText('Undone')).toBeInTheDocument()
        await expect(canvas.getAllByRole('heading', { level: 3 })).toHaveLength(2)
        await expect(canvas.getByText('Show more')).toBeInTheDocument()
    },
}

export const Phone = {
    globals: { viewport: { value: 'mobile1' } },
    args: { next_before: null },
    play: async ({ canvasElement }: PlayArgs) => {
        const toggle = canvasElement.querySelector<HTMLElement>('.admin-change__toggle')!
        if (getComputedStyle(toggle).display === 'none') return
        await userEvent.click(toggle)
        await waitFor(() => expect(within(canvasElement).getByRole('button', { name: 'Undo SRP, Guardian, amount' })).toBeVisible())
    },
}

export const Empty = {
    args: { changes: [], next_before: null },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Nothing changed yet')).toBeInTheDocument()
    },
}
