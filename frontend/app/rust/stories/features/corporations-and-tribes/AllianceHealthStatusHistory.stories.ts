import { expect, within } from 'storybook/test'
import AllianceHealthStatusHistory from '@components/blocks/AllianceHealthStatusHistory.astro'
import { status_history_entries } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/AllianceHealthStatusHistory',
    component: AllianceHealthStatusHistory,
    parameters: {
        docs: {
            description: {
                component: 'A pilot\'s community status changes on an Alliance Health card (#3000), newest first: the date, from and to, who changed it and why. It loads when the card\'s Status history is opened, for pilots the viewer may change.',
            },
        },
    },
    argTypes: {
        entries: { control: 'object', description: 'Status changes, newest first.' },
        empty_label: { control: 'text', description: 'Shown when there are none.' },
    },
    args: { entries: status_history_entries, empty_label: 'No status changes yet' },
}

export const WithChanges = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('listitem')).toHaveLength(2)
        await expect(canvas.getByText('Trial → Active')).toBeVisible()
        await expect(canvas.getByText(/by Boss/)).toBeVisible()
        await expect(canvas.getByText(/Earned it on the trial review/)).toBeVisible()
        await expect(canvas.getByText('— → Trial')).toBeVisible()
    },
}

export const Empty = {
    args: { entries: [] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No status changes yet')).toBeVisible()
        await expect(canvas.queryByRole('list')).toBeNull()
    },
}
