import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import FreightStationPicker from '@components/blocks/freight/FreightStationPicker.astro'
import { amamake_destinations, jita_destinations, not_served_destinations } from '../../../fixtures/features/freight'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightStationPicker',
    component: FreightStationPicker,
    parameters: {
        docs: {
            description: {
                component: [
                    'One end of the freight checkout, after its system is picked: a listbox of the stations and structures a jump freighter can dock at, each with its render (a structure without a type gets a pin). The picked one is the hidden `from_location` / `to_location` field, so picking another re-quotes the form.',
                    'Our known locations and the busiest stations come first (the backend\'s order). A busy system lists five, plus the picked one, then "Choose from N more" shows the rest.',
                    'Kickout stations come last, disabled, with a Kickout tag whose tooltip says why we don\'t deliver there; two at most, then "+ N more kickout stations". A system outside the bank says we don\'t deliver there, at the field.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        side: { control: 'select', options: ['from', 'to'] },
        destinations: { control: 'object', description: '`FreightDestinations` from `GET /api/freight/destinations`.' },
        selected: { control: 'number', description: 'The picked location id; the first open place when unknown.' },
    },
    args: { side: 'to', destinations: amamake_destinations, selected: 1022167642188 },
}

export const Stations = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const trigger = canvas.getByRole('button', { name: /To station or structure/ })
        await expect(trigger).toHaveAccessibleName(/Amamake - Keepstar/)
        await expect(canvasElement.querySelector('input[name="to_location"]')).toHaveValue('1022167642188')

        await userEvent.click(trigger)
        const list = await screen.findByRole('listbox', { name: 'To station or structure' })
        await waitFor(() => expect(list).toBeVisible())
        // Four places to dock, then two kickout stations and the rest counted.
        await expect(within(list).getAllByRole('option')).toHaveLength(6)
        await expect(within(list).getAllByText('Kickout')).toHaveLength(2)
        await expect(within(list).getByText('+ 9 more kickout stations')).toBeInTheDocument()
        await expect(within(list).getByRole('option', { name: /Brutor Tribe Bureau/ })).toHaveAttribute('aria-disabled', 'true')
        await expect(within(list).getByRole('option', { name: /Keepstar/ })).toHaveAttribute('aria-selected', 'true')
    },
}

export const PickAnother = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const trigger = canvas.getByRole('button', { name: /To station or structure/ })
        const changes: string[] = []
        canvasElement.addEventListener('change', (event) => changes.push((event.target as HTMLInputElement).value))

        // Arrow keys open the list on the picked station, then move through it.
        trigger.focus()
        await userEvent.keyboard('{ArrowDown}')
        const list = await screen.findByRole('listbox', { name: 'To station or structure' })
        await waitFor(() => expect(within(list).getByRole('option', { name: /Keepstar/ })).toHaveFocus())
        await userEvent.keyboard('{ArrowDown}')
        await waitFor(() => expect(within(list).getByRole('option', { name: /Paragon Fulfillment Center/ })).toHaveFocus())
        await userEvent.keyboard('{Enter}')
        await waitFor(() => expect(trigger).toHaveAttribute('aria-expanded', 'false'))
        await waitFor(() => expect(trigger).toHaveAccessibleName(/Amamake III - Paragon Fulfillment Center/))
        await expect(canvasElement.querySelector('input[name="to_location"]')).toHaveValue('1043000000001')
        await expect(changes).toEqual(['1043000000001'])

        // A kickout station can't be picked.
        await userEvent.click(trigger)
        await userEvent.click(await within(list).findByRole('option', { name: /Brutor Tribe Bureau/ }))
        await expect(canvasElement.querySelector('input[name="to_location"]')).toHaveValue('1043000000001')
    },
}

export const BusySystem = {
    args: { side: 'from', destinations: jita_destinations, selected: 60003760 },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const trigger = canvas.getByRole('button', { name: /From station or structure/ })
        await userEvent.click(trigger)
        const list = await screen.findByRole('listbox', { name: 'From station or structure' })
        await waitFor(() => expect(list).toBeVisible())
        // Five places, then the rest (and the kickout station) behind the button.
        await expect(within(list).getAllByRole('option')).toHaveLength(5)
        // The button sits after the listbox, which owns only options.
        await expect(within(list).queryByRole('button')).toBeNull()
        const more = screen.getByRole('button', { name: 'Choose from 4 more' })
        await userEvent.click(more)
        await waitFor(() => expect(within(list).getAllByRole('option')).toHaveLength(10))
        await waitFor(() => expect(more).not.toBeVisible())
        await waitFor(() => expect(within(list).getByRole('option', { name: /Moon 5 - Caldari Navy Assembly Plant/ })).toHaveFocus())
    },
}

export const NotServed = {
    args: { destinations: not_served_destinations, selected: null },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('We don’t deliver there.')
        await expect(canvas.getByText('Ask the Freighters tribe to add it.')).toBeVisible()
        await expect(canvasElement.querySelector('input[name="to_location"]')).toHaveValue('')
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}
