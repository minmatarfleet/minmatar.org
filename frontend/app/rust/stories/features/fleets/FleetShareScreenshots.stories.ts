import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetShareScreenshots from '@components/blocks/FleetShareScreenshots.astro'

export default {
    title: 'Features/Fleets/FleetShareScreenshots',
    component: FleetShareScreenshots,
    parameters: {
        docs: { description: { component: 'The dialog that shares screenshots from a fleet. Each is scaled in the browser and uploads as it is added.' } },
    },
    argTypes: { fleet_id: { control: 'number', description: 'The fleet they are from.' } },
    args: { fleet_id: 3809 },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Drop your screenshots here, or choose files')).toBeVisible()
        await expect(within(canvasElement).queryByRole('button', { name: /^Share/ })).toBeNull()
    },
}

export const NotAPicture = {
    play: async ({ canvasElement }: Play) => {
        const input = canvasElement.querySelector<HTMLInputElement>('input[type=file]')!
        await userEvent.upload(input, new File(['nope'], 'broken.png', { type: 'image/png' }))
        await waitFor(() => expect(canvasElement).toHaveTextContent(/That file isn't a picture\.|A screenshot didn't upload/))
        await expect(within(canvasElement).queryByRole('button', { name: /^Share/ })).toBeNull()
    },
}
