import { expect, within } from 'storybook/test'
import AdminAssistants from '@components/blocks/admin/AdminAssistants.astro'
import { admin_assistant_actions, admin_assistant_stopped } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminAssistants',
    component: AdminAssistants,
    parameters: {
        docs: {
            description: {
                component: 'What a pilot\'s assistant can change, by area, with a switch for whether it needs approval first.',
            },
        },
    },
    argTypes: {
        actions: { control: false, description: 'Every action, as the API lists them.' },
    },
    args: { actions: admin_assistant_actions },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('checkbox', { name: 'Route prices and limits needs approval' })).toBeChecked()
        await expect(canvas.getByRole('checkbox', { name: 'Buyback shares needs approval' })).not.toBeChecked()
        await expect(canvas.getByText('Freighters chiefs')).toBeInTheDocument()
        await expect(canvas.queryByText('Mining chiefs')).toBeNull()
        await expect(canvas.getByText('1 of 2')).toBeInTheDocument()
    },
}

export const OneArea = {
    args: { actions: admin_assistant_actions.slice(0, 1) },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Superusers')).toBeInTheDocument()
        await expect(within(canvasElement).queryByText('Market')).toBeNull()
    },
}

/** An action without a switch of its own gets a row once it was stopped. */
export const Stopped = {
    args: { actions: [...admin_assistant_actions, admin_assistant_stopped] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('checkbox', { name: 'Change market tracking: contracts needs approval' })).toBeChecked()
        await expect(canvas.getByText('The pilot who asked')).toBeInTheDocument()
        await expect(canvas.getByText('2 of 3')).toBeInTheDocument()
    },
}
