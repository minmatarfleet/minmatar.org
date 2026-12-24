import { expect, userEvent, waitFor, within } from 'storybook/test'
import StandingGroup from '@components/blocks/affiliations/StandingGroup.astro'
import * as fixtures from '../../../fixtures/features/affiliations'

export default {
    title: 'Features/Intel and combat/StandingGroup',
    component: StandingGroup,
    parameters: {
        docs: {
            description: {
                component: 'One group\'s page under `/intel/affiliations/`: where we stand, where they stage, their structures, notes and who they fly with. The API only sends what the pilot may see. Fleet Commanders and Diplomats add and change things in dialogs; every save redraws the block.',
            },
        },
    },
    argTypes: {
        group: { control: 'object', description: 'What this pilot may see of the group (IntelStandingGroupPage).' },
        url: { control: 'text', description: 'Partial that takes every change.' },
        open_at: { control: 'text', description: 'The kind of record whose empty form opens at once, after "Save and add another".' },
    },
    args: { group: fixtures.enemy, url: '/partials/affiliation_group_component/?kind=alliance&eve_id=110' },
}

type Play = { canvasElement: HTMLElement }

/** The open tab is kept in the address, so another story may have left it elsewhere. */
const overview = async (canvas: ReturnType<typeof within>) => userEvent.click(canvas.getByRole('tab', { name: 'Overview' }))

export const EnemyForAnFc = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Glass Lantern' })).toBeVisible()
        await overview(canvas)
        await waitFor(() => expect(canvas.getByText('40 Abaddon, 12 Damnation')).toBeVisible())
        await expect(canvas.getByText('Likely pet')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Add' })).toBeVisible()
        await userEvent.click(canvas.getByRole('tab', { name: 'Structures' }))
        await waitFor(() => expect(canvas.getByText('Armor timer, Dec 26 18:45')).toBeVisible())
        await userEvent.click(canvas.getByRole('tab', { name: 'Notes' }))
        await waitFor(() => expect(canvas.getByText('They will not take a fight without their dreads.')).toBeVisible())
    },
}

export const WhatTheyProbablyOwn = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('tab', { name: 'Recommendations' }))
        await waitFor(() => expect(canvas.getByText('Metenox Moon Drill in Lamaa added to Structures')).toBeVisible())
        await expect(canvas.getByRole('button', { name: /^Undo/ })).toBeVisible()
        const open = canvas.getByRole('button', { name: 'Kills behind Metenox Moon Drill, Kourmonen' })
        await expect(open).toHaveAttribute('aria-expanded', 'false')
        await userEvent.click(open)
        await waitFor(() => expect(canvas.getByRole('link', { name: 'Open the kill of Oct 3 on zKillboard' })).toBeVisible())
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 9' }))
        await waitFor(() => expect(canvas.getByText('They hold the system.')).toBeVisible())
        await overview(canvas)
    },
}

export const EnemyForAPilot = {
    args: { group: fixtures.enemy_for_a_pilot },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await overview(canvas)
        await waitFor(() => expect(canvas.getByRole('heading', { name: 'Stagings' })).toBeVisible())
        await expect(canvas.getByText('1,142 kills')).toBeVisible()
        await expect(canvas.queryByText('Ship caches')).toBeNull()
        await expect(canvas.queryByText(/Recommendations/)).toBeNull()
        await expect(canvas.queryByRole('button', { name: /Add|Change|Edit group/ })).toBeNull()
        // Nothing tells them that there is more.
        await expect(canvas.queryByText('Not everyone can see this')).toBeNull()
    },
}

export const Friend = {
    args: { group: fixtures.friend },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await overview(canvas)
        await waitFor(() => expect(canvas.getByText('Edda Tarn')).toBeVisible())
        await expect(canvas.getByText('Talks to Wick Tender')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'eddatarn on Discord' })).toHaveAttribute('href', 'https://discord.com/users/1')
        await expect(canvas.getByText('Not blue in EVE')).toBeVisible()
        await expect(canvas.getByText(/^Until Dec 27/)).toBeVisible()
        await expect(canvas.getByAltText('Paper Wolves')).toBeVisible()
        await expect(canvas.queryByText('They could dock at our Fortizar in Huola.')).toBeNull()
        const page = within(document.body)
        await userEvent.click(canvas.getByRole('button', { name: '1 ended' }))
        await waitFor(() => expect(page.getByText('Ended Nov 30, 2026')).toBeVisible())
        await userEvent.keyboard('{Escape}')
    },
}

export const ReadingTheirKills = {
    args: { group: fixtures.unread },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('Reading their kills')[0]).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Set standing' })).toBeVisible()
        await expect(canvas.queryByRole('tab', { name: 'Notes' })).toBeNull()
    },
}
