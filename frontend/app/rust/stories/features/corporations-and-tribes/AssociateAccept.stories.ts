import { expect, userEvent, waitFor, within } from 'storybook/test'
import AssociateAccept from '@components/blocks/associates/AssociateAccept.astro'
import { waiting_request } from '../../../fixtures/features/associates'

export default {
    title: 'Features/Corporations and tribes/AssociateAccept',
    component: AssociateAccept,
    parameters: {
        docs: { description: { component: 'The dialog behind the "Accept {corporation} in EVE" task, and the one that tells its CEO what to fix.' } },
    },
    argTypes: {
        request: { control: 'object', description: 'The corporation\'s request (AssociateRequest).' },
        view: { control: 'inline-radio', options: ['accept', 'fix'] },
    },
    args: { request: waiting_request, view: 'accept' },
}

type Play = { canvasElement: HTMLElement }

export const Accept = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Right-click Boreal Foundry, then View and Accept.')).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Accepted in EVE' })).toBeVisible()
    },
}

export const NotReady = {
    args: { view: 'fix' },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: 'No application in EVE' })).toBeChecked()
        await userEvent.click(canvas.getByRole('radio', { name: 'Something else' }))
        await waitFor(() => expect(canvas.getByLabelText('What to fix')).toBeVisible())
    },
}

export const AlreadyDone = {
    args: { request: { ...waiting_request, status: 'accepted' } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Someone already dealt with this one.')).toBeVisible()
    },
}
