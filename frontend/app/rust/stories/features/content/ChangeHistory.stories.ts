import { expect, within } from 'storybook/test'
import ChangeHistory from '@components/blocks/ChangeHistory.astro'
import { history_current, history_direct, history_outside, history_baseline } from '../../../fixtures/features/content'

export default {
    title: 'Features/Content/ChangeHistory',
    component: ChangeHistory,
    parameters: {
        docs: {
            description: {
                component: 'Every change to a fitting or doctrine, newest first: when (EVE time), who, how, why and what changed. A version that differs from today\'s can be restored; opening it shows what would change first. Shown in the tools panel of the fitting and doctrine edit pages.',
            },
        },
    },
    argTypes: {
        versions: { control: 'object', description: 'One page of versions from the history endpoint, newest first.' },
        older: { control: 'boolean', description: 'The page starts at an older version: shows the way back to the newest.' },
        partial_url: { control: 'text', description: 'The tools partial that renders the panel and takes the restore.' },
        target: { control: 'text', description: 'Selector the answer to a restore replaces.' },
    },
    args: {
        versions: [history_current, history_direct, history_outside, history_baseline],
        partial_url: '/partials/fitting_tools_component/?fitting_id=3',
        target: '#fitting-tools',
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('[data-version]').length).toBe(4)
        await expect(canvas.getByText('Approved change request · Proposed by Hek Roamer')).toBeVisible()
        await expect(canvas.getByText('Changed outside the site')).toBeVisible()
        // The current version has nothing to restore.
        await expect(canvas.getAllByText('Restore this version').length).toBe(3)
        await expect(canvas.queryByText('Older changes')).toBeNull()
    },
}

export const MorePages = {
    args: { versions: [history_current, history_direct] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Older changes' })).toHaveAttribute('hx-get', '/partials/fitting_tools_component/?fitting_id=3&before=3')
        await expect(canvas.queryByText('Newest changes')).toBeNull()
    },
}

export const OldestPage = {
    args: { versions: [history_outside, history_baseline], older: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Newest changes' })).toBeVisible()
        await expect(canvas.queryByText('Older changes')).toBeNull()
    },
}

export const Empty = {
    args: { versions: [] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText('No changes yet.')).toBeVisible()
    },
}
