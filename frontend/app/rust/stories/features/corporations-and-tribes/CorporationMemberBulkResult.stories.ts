import { expect } from 'storybook/test'
import CorporationMemberBulkResult from '@components/blocks/CorporationMemberBulkResult.astro'
import { bulk_status_refused } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/CorporationMemberBulkResult',
    component: CorporationMemberBulkResult,
    parameters: {
        docs: {
            description: {
                component: "What a bulk status change on the Members tab leaves to read or do: why a member isn't changing, and the button that refreshes the list. How many are changing is said in a toast.",
            },
        },
    },
    args: { queued: 3 },
}

export const AllQueued = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.textContent).toContain('Refresh the list')
    },
}

export const SomeRefused = {
    args: { queued: 1, refused: bulk_status_refused },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.textContent?.replace(/\s+/g, ' ')).toContain('Bravo: Already on leave')
    },
}

export const Failed = {
    args: { queued: null, error: 'Error changing community status' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.textContent).toContain('Refresh before trying again')
    },
}
