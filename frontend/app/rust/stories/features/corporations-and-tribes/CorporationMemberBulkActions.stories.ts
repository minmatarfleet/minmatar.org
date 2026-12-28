import { expect, userEvent, waitFor, within } from 'storybook/test'
import CorporationMemberBulkActions from '@components/blocks/CorporationMemberBulkActions.astro'

type Ctx = { canvasElement: HTMLElement }

/** The part of the list's state (corporation_members_table_component) the bar reads. */
const list_state = `{
    picked: [1, 2],
    people: { 1: { name: 'Ada', portrait: 1, status: 'trial' }, 2: { name: 'Bo', portrait: 2, status: 'active' } },
    copied: false,
    confirm: { action: '', ids: [], skipped: 0 },
    copy_names() { this.copied = true },
    fits(action, ids) {
        const from = { promote: ['trial'], leave: ['active', 'trial'], restore: ['on_leave'] }[action]
        return ids.filter((id) => from.includes(this.people[id].status))
    },
    ask(action, ids) {
        const fitting = this.fits(action, ids)
        this.confirm = { action, ids: fitting, skipped: ids.length - fitting.length }
        this.$nextTick(() => document.getElementById('members-confirm').click())
    },
}`.replaceAll('"', '&quot;')

export default {
    title: 'Features/Corporations and tribes/CorporationMemberBulkActions',
    component: CorporationMemberBulkActions,
    parameters: {
        docs: {
            description: {
                component: "The corp Members tab's bar for ticked pilots, drawn in the page's bottom bar. Only the status buttons the viewer may use show, dimmed when they fit nobody ticked; each opens a confirm that names who changes.",
            },
        },
    },
    args: {
        post_url: '/partials/corporation_members_bulk_status_component/?corporation_id=1',
        export_url: '/api/corporations/members.csv?corporation_id=1',
        target: '#corporation-members-bulk-result',
        confirm_id: 'members-confirm',
        can_promote: true,
        can_leave: true,
        can_restore: true,
    },
    // PageBar owns #page-bar-work, and the members list the state.
    decorators: [
        (Story: () => string) => `<div id="page-bar-work"></div><div x-data="${list_state}">${Story()}</div>`,
    ],
}

export const CEO = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(await canvas.findByRole('button', { name: 'Promote' })).toBeEnabled()
        await expect(canvas.getByRole('button', { name: 'Put on leave' })).toBeEnabled()
        // Nobody ticked is on leave.
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Take off leave' })).toBeDisabled())
        await expect(canvasElement).toHaveTextContent('2 selected')
    },
}

export const Director = {
    args: { can_leave: false },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await canvas.findByRole('button', { name: 'Promote' })
        await expect(canvas.queryByRole('button', { name: 'Put on leave' })).toBeNull()
    },
}

export const Clear = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(await canvas.findByRole('button', { name: 'Clear' }))
        await waitFor(() => expect(canvas.queryByRole('button', { name: 'Clear' })).toBeNull())
    },
}

const after_request = (canvasElement: HTMLElement, successful: boolean) => {
    const send = document.querySelector<HTMLElement>('[hx-post*="action=promote"]')
    send?.dispatchEvent(new CustomEvent('htmx:after-request', { bubbles: true, detail: { successful } }))
    return (window as any).Alpine.$data(canvasElement.querySelector('[x-data]')).picked as number[]
}

export const Confirm = {
    name: 'The confirm names who changes; a sent change clears the ticks, a failed one keeps them',
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(await within(canvasElement).findByRole('button', { name: 'Promote' }))
        await waitFor(() => expect(document.body).toHaveTextContent('Promote 1 pilot?'))
        const dialog = document.querySelector('.member-confirm') as HTMLElement
        await expect(dialog).toHaveTextContent('Ada')
        await expect(dialog).not.toHaveTextContent('Bo')
        await expect(dialog).toHaveTextContent('1 other pilot you ticked won’t change.')
        await expect(after_request(canvasElement, false)).toEqual([1, 2])
        await expect(after_request(canvasElement, true)).toEqual([])
    },
}
