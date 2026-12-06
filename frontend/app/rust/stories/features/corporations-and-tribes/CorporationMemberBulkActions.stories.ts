import { expect, userEvent, waitFor, within } from 'storybook/test'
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

const after_request = (canvasElement: HTMLElement, successful: boolean) => {
    const confirm = document.querySelector<HTMLElement>('[hx-post]')
    confirm?.dispatchEvent(new CustomEvent('htmx:after-request', { bubbles: true, detail: { successful } }))
    return (window as any).Alpine.$data(canvasElement.querySelector('[x-data]')).picked as number[]
}

export const ClearsThePickAfterAChange = {
    name: 'A successful change clears the pick; a failed one keeps it',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // The confirm only exists once its dialog is open.
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Promote to member' }))
        await waitFor(() => expect(document.querySelector('[hx-post]')).not.toBeNull())
        await expect(after_request(canvasElement, false)).toEqual([1, 2])
        await expect(after_request(canvasElement, true)).toEqual([])
    },
}
