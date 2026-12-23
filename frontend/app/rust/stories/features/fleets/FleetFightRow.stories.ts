import { expect, within } from 'storybook/test'
import FleetFightRow from '@components/blocks/FleetFightRow.astro'
import { rounds } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetFightRow',
    component: FleetFightRow,
    parameters: {
        docs: {
            description: {
                component: 'One fight of a finished fleet: where and when, who it was against, and what each side lost. `stacked` is the narrow layout of the battle report dialog.',
            },
        },
    },
    argTypes: {
        round: { control: 'object', description: 'The fight (FleetFightRound).' },
        href: { control: 'text', description: 'Its battle report; leave it out for no link.' },
        stacked: { control: 'boolean', description: 'The narrow layout, for a dialog.' },
    },
    args: { round: rounds[0], href: '/fleets/history/501/report?start=2026-12-22T19:22:00Z' },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Siseide')).toBeVisible()
        await expect(within(canvasElement).getByRole('link', { name: /Battle report/ })).toHaveAttribute('href')
    },
}

export const NothingLost = {
    args: { round: rounds[2] },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('20:48, 1 min')).toBeVisible()
        await expect(within(canvasElement).getByText('0 ships')).toBeVisible()
    },
}

export const Stacked = {
    args: { href: undefined, stacked: true },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('link')).toBeNull()
    },
}
