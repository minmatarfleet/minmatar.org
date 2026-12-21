import { expect, within } from 'storybook/test'
import ChangeRequestStream from '@components/blocks/ChangeRequestStream.astro'
import {
    change_by_assistant, change_pending_reviewer, change_pending_submitter, fit_check_ok,
} from '../../../fixtures/features/content'

export default {
    title: 'Features/Content/ChangeRequestStream',
    component: ChangeRequestStream,
    parameters: {
        docs: {
            description: {
                component: 'The doctrine review stream at `/ships/doctrines/review/`: pending requests on the left, the open one on the right with its diff, fit check and decision (ChangeRequestCard). A row or a decision re-renders it through `doctrine_change_queue_component`.',
            },
        },
    },
    argTypes: {
        rows: { control: 'object', description: 'The pending requests, newest first.' },
        open: { control: 'object', description: 'The request on the right, with its fit check; null when the queue is empty.' },
    },
    args: {
        rows: [change_by_assistant, change_pending_reviewer, change_pending_submitter],
        open: { ...change_by_assistant, fit_check: fit_check_ok },
    },
}

export const Queue = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const queue = within(canvas.getByRole('navigation', { name: 'Pending change requests' }))
        await expect(queue.getAllByRole('link').length).toBe(3)
        const open = queue.getByRole('link', { current: true })
        await expect(open).toHaveTextContent('Hurricane Fleet Issue')
        await expect(open).toHaveTextContent('Fitting edit')
        await expect(open).toHaveAttribute('href', '/ships/doctrines/review/?kind=fitting&id=36')
        await expect(canvas.getByRole('button', { name: 'Approve' })).toBeVisible()
    },
}

export const Empty = {
    args: { rows: [], open: null },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText('No pending change requests.')).toBeVisible()
        await expect(canvasElement.querySelector('nav')).toBeNull()
    },
}
