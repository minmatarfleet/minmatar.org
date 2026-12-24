import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetShareLogs from '@components/blocks/FleetShareLogs.astro'
import { log_characters, log_file } from '../../../fixtures/features/fleet_media'

export default {
    title: 'Features/Fleets/FleetShareLogs',
    component: FleetShareLogs,
    parameters: {
        docs: { description: { component: 'The dialog that shares combat logs from a fleet. Who and when are read from each file in the browser. A phone gets a link by Discord instead, to open on the PC.' } },
    },
    argTypes: {
        fleet_id: { control: 'number', description: 'The fleet they are from.' },
        characters: { control: 'object', description: 'The viewer\'s characters, for the portrait beside each log.' },
    },
    args: { fleet_id: 3809, characters: log_characters },
}

type Play = { canvasElement: HTMLElement }

export const Empty = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Drop your logs here, or choose files')).toBeInTheDocument()
        await expect(within(canvasElement).queryByRole('button', { name: /^Share/ })).toBeNull()
    },
}

export const TwoLogs = {
    play: async ({ canvasElement }: Play) => {
        const input = canvasElement.querySelector<HTMLInputElement>('input[type=file]')!
        await userEvent.upload(input, [log_file('Arda Vell', '18:52', '21:14'), log_file('Tovi Karsk', '18:55', '21:14')])
        await waitFor(() => expect(within(canvasElement).getByText('18:52 to 21:14')).toBeInTheDocument())
        await waitFor(() => expect(canvasElement).toHaveTextContent('Share 2 logs'))
    },
}
