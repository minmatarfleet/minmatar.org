import { expect, within } from 'storybook/test'
import FleetAar from '@components/blocks/FleetAar.astro'
import { draft, posted } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetAar',
    component: FleetAar,
    parameters: {
        docs: {
            description: {
                component: 'A posted after action report on the finished fleet’s Overview. Empty sections are left out, and pilots named with @ stand out.',
            },
        },
    },
    argTypes: {
        report: { control: 'object', description: 'The report (FleetAar).' },
        fc: { control: 'object', description: 'The FC: character id and name.' },
        fleet_title: { control: 'text', description: 'The page\'s title; the report\'s own shows only when it differs.' },
        discord_url: { control: 'text', description: 'Its thread in #aars.' },
    },
    args: { report: posted, fc: { id: 2003, name: 'Halla Brenn' }, fleet_title: 'Defend the Amamake ihub', discord_url: 'https://discord.com/channels/1/2' },
}

type Play = { canvasElement: HTMLElement }

export const Posted = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Prologue' })).toBeVisible()
        await expect(within(canvasElement).getByText('Ilka Danesh')).toHaveClass('aar-mention')
        await expect(within(canvasElement).getByRole('link', { name: 'Discord thread' })).toBeVisible()
        await expect(within(canvasElement).queryByRole('link', { name: 'Edit' })).toBeNull()
    },
}

export const OwnTitle = {
    args: { report: { ...posted, title: 'Three rounds for the ihub' } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Three rounds for the ihub')).toBeVisible()
    },
}

export const OnlyAPrologue = {
    args: { report: { ...draft, prologue: 'Nobody came.', moments: [], posted_at: posted.posted_at, can_edit: false }, discord_url: null },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getAllByRole('heading')).toHaveLength(1)
    },
}

export const NotPosted = {
    args: { report: { ...posted, can_edit: true, discord: 'failed' }, discord_url: null },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('status')).toHaveTextContent("The bot couldn't post this in #aars.")
        await expect(within(canvasElement).getByRole('link', { name: 'Edit' })).toBeVisible()
    },
}
