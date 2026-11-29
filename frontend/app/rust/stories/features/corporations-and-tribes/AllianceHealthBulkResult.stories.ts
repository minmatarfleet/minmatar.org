import { expect, within } from 'storybook/test'
import AllianceHealthBulkResult from '@components/blocks/AllianceHealthBulkResult.astro'
import { bulk_result_all_updated, bulk_result_mixed } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/AllianceHealthBulkResult',
    component: AllianceHealthBulkResult,
    parameters: {
        docs: {
            description: {
                component: [
                    'What a bulk status change on the Alliance Health Trials or Leave tab did (#3000): how many pilots changed, then one line for each pasted name or selected pilot that didn\'t, with why (not found, not yours to change, skipped, listed twice, failed).',
                    'The bulk partial renders it into the bulk bar, and its hidden out-of-band elements remove the updated pilots\' cards from the list.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        result: { control: 'object', description: 'The bulk endpoint\'s reply.' },
        error: { control: 'text', description: 'Why nothing changed (the API\'s detail).' },
        section: { control: 'inline-radio', options: ['trials', 'leave'], description: 'Which list\'s cards to remove.' },
    },
    args: { result: bulk_result_mixed, section: 'trials' },
}

export const Mixed = {
    name: 'Some lines not changed',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('2 updated')).toBeVisible()
        await expect(canvas.getByText(/4 not changed/)).toBeVisible()
        await expect(canvas.getAllByRole('listitem')).toHaveLength(4)
        await expect(canvas.getByText(/no DiscordUser/)).toBeVisible()
        await expect(canvas.getByText('Nobody Here')).toBeVisible()
        await expect(canvas.getByText(/listed twice/)).toBeVisible()
        await expect(canvasElement.querySelector('#alliance-health-trials-101[hx-swap-oob]')).not.toBeNull()
    },
}

export const AllUpdated = {
    args: { result: bulk_result_all_updated, section: 'leave' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('3 updated')).toBeVisible()
        await expect(canvas.queryByRole('list')).toBeNull()
        await expect(canvasElement.querySelectorAll('[hx-swap-oob]')).toHaveLength(3)
    },
}

export const Refused = {
    name: 'Refused (no reason)',
    args: { result: null, error: 'Say why, for the status history' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Nothing changed: Say why, for the status history')
        await expect(canvasElement.querySelector('[hx-swap-oob]')).toBeNull()
    },
}
