import { expect, within } from 'storybook/test'
import BuybackList from '@components/blocks/market_settings/BuybackList.astro'

type Ctx = { canvasElement: HTMLElement }

const remove = (name: string, vals: Record<string, number>) =>
    ({ label: 'Remove', name: `Remove: ${name}`, vals: { action: 'remove', ...vals } })
const station = (name: string, location_id: number) => ({
    name,
    actions: [
        { label: 'Make main', name: `Make main: ${name}`, vals: { action: 'main', location_id } },
        remove(name, { location_id }),
    ],
})

export default {
    title: 'Features/Market/BuybackList',
    component: BuybackList,
    parameters: {
        docs: {
            description: {
                component: 'What opens under Stations and Coordinators on the buyback settings screen: one row for each, with its buttons, and a picker that adds one. Every button and pick saves right away. On a phone a row\'s two buttons go under its name.',
            },
        },
    },
    argTypes: {
        id: { control: 'text', description: 'The id of the section it opens in.' },
        url: { control: 'text', description: 'The partial every button and pick posts to.' },
        hint: { control: 'text', description: 'What being on the list means.' },
        rows: { control: 'object', description: 'Names, each with a tag or its buttons.' },
        empty: { control: 'text', description: 'What an empty list says.' },
        picker: { control: 'object', description: 'What can be added: the EntityPicker\'s kind, field name and words.' },
        summary: { control: 'text', description: 'The section\'s value after a save.' },
        portraits: { control: 'boolean', description: 'Shows each pilot\'s portrait.' },
        saved: { control: 'boolean', description: 'Says "Saved" after a save.' },
        error: { control: 'text', description: 'Why a save was refused.' },
    },
    args: {
        id: 'bb-stations',
        url: '/partials/buyback_settings_component/?part=stations',
        hint: 'Pilots contract at any of these, and pick up purchases at Main.',
        rows: [
            { name: 'Amo - Minmatar Ore Reprocessing', tag: 'Main', actions: [] },
            station('Auner VIII - Moon 10 - Thukker Mix Factory', 60014131),
            station('Gukarla - Hydra Freeport', 1055209321122),
        ],
        empty: 'No stations: buyback is closed',
        picker: { kind: 'location', name: 'location_id', label: 'Add a station', placeholder: 'Search by name' },
        summary: 'Amo + 2',
    },
}

export const Stations = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('listitem')).toHaveLength(3)
        await expect(canvas.queryByRole('button', { name: /: Amo/ })).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Make main: Gukarla - Hydra Freeport' })).toBeVisible()
    },
}

export const Coordinators = {
    args: {
        id: 'bb-coordinators',
        url: '/partials/buyback_settings_component/?part=coordinators',
        hint: 'Discord pings them about each stock sale. They complete or cancel it.',
        portraits: true,
        rows: [{ name: 'Tovi Karsk', character_id: 634915984, actions: [remove('Tovi Karsk', { user_id: 1 })] }],
        empty: 'No coordinators: nobody is pinged',
        picker: { kind: 'character', name: 'character_id', label: 'Add a coordinator', placeholder: 'Type a pilot’s name…' },
        summary: '1',
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Remove: Tovi Karsk' })).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: 'Add a coordinator' })).toBeVisible()
    },
}

export const Empty = {
    args: { rows: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No stations: buyback is closed')).toBeVisible()
    },
}

export const Refused = {
    args: { error: 'That pilot hasn\'t signed in to the site.' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('hasn\'t signed in')
    },
}
