import { expect, within } from 'storybook/test'
import AllianceHealthBulkResult from '@components/blocks/AllianceHealthBulkResult.astro'
import { bulk_result_all_queued, bulk_result_mixed } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/AllianceHealthBulkResult',
    component: AllianceHealthBulkResult,
    parameters: {
        docs: {
            description: {
                component: [
                    'What a bulk status change on the Alliance Health Trials or Leave tab did (#3000): how many pilots are queued to change, then one line for each pasted name or selected pilot that isn\'t, with why (not found, not yours to change, skipped, listed twice, no Discord linked).',
                    'The changes run after the answer, so the cards stay and Refresh list reloads the page.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        result: { control: 'object', description: 'The bulk endpoint\'s reply.' },
        error: { control: 'text', description: 'Why nothing changed (the API\'s refusal).' },
        uncertain: { control: 'boolean', description: 'The request failed on the way.' },
    },
    args: { result: bulk_result_mixed },
}

export const Mixed = {
    name: 'Some lines not queued',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('2 queued')).toBeVisible()
        await expect(canvas.getByText(/4 not changed/)).toBeVisible()
        await expect(canvas.getAllByRole('listitem')).toHaveLength(4)
        await expect(canvas.getByText(/No Discord linked/)).toBeVisible()
        await expect(canvas.getByText('Nobody Here')).toBeVisible()
        await expect(canvas.getByText(/listed twice/)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Refresh list' })).toBeVisible()
        await expect(canvasElement.querySelector('[hx-swap-oob]')).toBeNull()
    },
}

export const AllQueued = {
    args: { result: bulk_result_all_queued },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('3 queued')).toBeVisible()
        await expect(canvas.getByText('They change within a few minutes.')).toBeVisible()
        await expect(canvas.queryByRole('list')).toBeNull()
    },
}

export const Refused = {
    name: 'Refused (no reason)',
    args: { result: null, error: 'Say why, for the status history' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Nothing changed: Say why, for the status history')
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}

export const Uncertain = {
    name: 'Request failed on the way',
    args: { result: null, uncertain: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Some pilots may have changed. Refresh to check.')
        await expect(canvas.getByRole('button', { name: 'Refresh list' })).toBeVisible()
    },
}
