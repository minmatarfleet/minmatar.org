import { expect } from 'storybook/test'
import CorporationMemberBulkActions from '@components/blocks/CorporationMemberBulkActions.astro'

export default {
    title: 'Features/Corporations and tribes/CorporationMemberBulkActions',
    component: CorporationMemberBulkActions,
    parameters: {
        docs: {
            description: {
                component: "The status buttons in the corp Members tab's bulk bar. Only the ones the viewer may use show; each opens a confirm.",
            },
        },
    },
    args: {
        post_url: '/partials/corporation_members_bulk_status_component/?corporation_id=1',
        target: '#corporation-members-bulk-result',
        can_promote: true,
        can_leave: true,
        can_restore: true,
    },
    // The members table owns `picked` and `names`; the buttons read them.
    decorators: [
        (Story: () => string) =>
            `<div x-data="{ picked: [1, 2], names: { 1: 'Ada', 2: 'Bo' } }">${Story()}</div>`,
    ],
}

const labels = (canvasElement: HTMLElement) =>
    Array.from(canvasElement.querySelectorAll('button')).map((button) => button.textContent?.trim())

export const CEO = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(labels(canvasElement)).toEqual(expect.arrayContaining(['Promote to member', 'Put on leave', 'Take off leave']))
    },
}

export const Director = {
    args: { can_leave: false },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(labels(canvasElement)).not.toContain('Put on leave')
    },
}
