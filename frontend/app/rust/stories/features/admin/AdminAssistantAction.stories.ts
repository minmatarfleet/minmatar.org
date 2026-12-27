import { expect, within } from 'storybook/test'
import AdminAssistantAction from '@components/blocks/admin/AdminAssistantAction.astro'
import { admin_assistant_actions, admin_assistant_stopped } from '../../../fixtures/features/admin'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Admin/AdminAssistantAction',
    component: AdminAssistantAction,
    parameters: {
        docs: {
            description: {
                component: 'One thing assistants can change, with its switch and who approves. It sits in AdminAssistants, which has its layout.',
            },
        },
    },
    argTypes: {
        action: { control: false, description: 'The action, as the API gives it.' },
        error: { control: 'text', description: 'Why the last turn did not work.' },
    },
    args: { action: admin_assistant_actions[1] },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Freighters chiefs')).toBeInTheDocument()
    },
}

/** Stopped after three undone changes: the pilot who asked approves each one. */
export const Stopped = {
    args: { action: admin_assistant_stopped },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('The pilot who asked')).toBeInTheDocument()
        await expect(within(canvasElement).queryByText('Superusers')).toBeNull()
    },
}

export const Failed = {
    args: { action: admin_assistant_actions[2], error: 'That didn’t work. Try again.' },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('Try again')
        await expect(within(canvasElement).queryByText('Mining chiefs')).toBeNull()
    },
}
