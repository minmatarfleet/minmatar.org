import { expect, userEvent, waitFor, within } from 'storybook/test'
import StandingGroup from '@components/blocks/affiliations/StandingGroup.astro'
import * as fixtures from '../../../fixtures/features/affiliations'
import { eve_day_short, format_date_time } from '@helpers/date'
import { agreement_day } from '@helpers/intel_standings'

export default {
    title: 'Features/Intel and combat/StandingGroup',
    component: StandingGroup,
    parameters: {
        docs: {
            description: {
                component: 'One group\'s page under `/universe/affiliations/`, below its title: where we stand, where they stage, their structures, notes and who they fly with. The API only sends what the pilot may see. Fleet Commanders and Diplomats change everything in dialogs, and Recon what they find; every save redraws the block, and the button beside the title (`StandingAction`).',
            },
        },
    },
    argTypes: {
        group: { control: 'object', description: 'What this pilot may see of the group (IntelStandingGroupPage).' },
        url: { control: 'text', description: 'Partial that takes every change.' },
    },
    args: { group: fixtures.enemy, url: '/partials/affiliation_group_component/?kind=alliance&eve_id=110' },
}

type Play = { canvasElement: HTMLElement }

/** The open tab is kept in the address, so another story may have left it elsewhere. */
const overview = async (canvas: ReturnType<typeof within>) => userEvent.click(canvas.getByRole('tab', { name: 'Overview' }))

export const EnemyForAnFc = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await overview(canvas)
        await waitFor(() => expect(canvas.getByText('40 Abaddon, 12 Damnation')).toBeVisible())
        await expect(canvas.getByText('Likely pet')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Edit group' })).toBeVisible()
        await userEvent.click(canvas.getByRole('tab', { name: 'Structures' }))
        await waitFor(() => expect(canvas.getByText(`Armor timer, ${format_date_time('en', '2026-12-26T18:45:00Z')}`)).toBeVisible())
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
        await waitFor(() => expect(canvas.getByRole('link', { name: `Open the kill of ${eve_day_short('en', '2026-10-03')} on zKillboard` })).toBeVisible())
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

export const EnemyForRecon = {
    args: { group: fixtures.enemy_for_recon },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await overview(canvas)
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Add ship cache' })).toBeVisible())
        await expect(canvas.queryByRole('button', { name: 'Edit group' })).toBeNull()
        await userEvent.click(canvas.getByRole('button', { name: 'Add staging' }))
        const page = within(document.body)
        await waitFor(() => expect(page.getByRole('dialog')).toBeVisible())
        await expect(page.getByRole('dialog')).toHaveTextContent('Fleet Commanders and Recon')
        await userEvent.keyboard('{Escape}')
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
        // Each side's promises are in their own tab, two cards for two sets of groups.
        await userEvent.click(canvas.getByRole('tab', { name: 'Agreements' }))
        await waitFor(() => expect(canvas.getByText(`Until ${agreement_day('en', '2026-12-27')}`)).toBeVisible())
        await expect(canvas.getByText('Eastmark and Highfell')).toBeVisible()
        await expect(canvas.getByText('No promise')).toBeVisible()
        await expect(canvas.getByAltText('Paper Wolves')).toBeVisible()
        await expect(canvas.getAllByText('We')).toHaveLength(2)
        const page = within(document.body)
        await userEvent.click(canvas.getByRole('button', { name: '1 ended' }))
        await waitFor(() => expect(page.getByText(`Ended ${agreement_day('en', '2026-11-30')}`)).toBeVisible())
        await userEvent.keyboard('{Escape}')
    },
}

/** Nothing but an agreement to show: its tab takes Overview's place. */
export const OnlyAnAgreement = {
    args: { group: fixtures.pact_only },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('tab', { name: 'Agreements' }))
        await waitFor(() => expect(canvas.getByText('Don\'t shoot anything of theirs')).toBeVisible())
        await expect(canvas.getByText('Everyone')).toBeVisible()
        await expect(canvas.queryByRole('tab', { name: 'Overview' })).toBeNull()
        await expect(canvas.queryByRole('button', { name: /Change|ended/ })).toBeNull()
    },
}

/** Ticks for each side: a term's name ticks both, and Everything covers the rest. */
export const ChangeAnAgreement = {
    args: { group: fixtures.friend },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('tab', { name: 'Agreements' }))
        await userEvent.click((await canvas.findAllByRole('button', { name: /^Change Agreement with Harbor Lights/ }))[0])
        const dialog = within(await within(document.body).findByRole('dialog'))
        const box = (name: string) => dialog.getByRole('checkbox', { name })
        await waitFor(() => expect(box('We: XL structures')).toBeVisible())
        await expect(box('We: XL structures')).toBeChecked()
        await expect(box('They: XL structures')).not.toBeChecked()
        await expect(box('They: Eastmark')).toBeChecked()
        await userEvent.click(dialog.getByRole('button', { name: /^XL structures/ }))
        await expect(box('They: XL structures')).toBeChecked()
        await userEvent.click(box('They: Everything'))
        await waitFor(() => expect(box('They: XL structures')).toBeDisabled())
        await expect(box('We: XL structures')).toBeEnabled()
        await expect(dialog.getByRole('radio', { name: 'Alliance, no trials' })).toBeChecked()
        await userEvent.keyboard('{Escape}')
    },
}

export const ReadingTheirKills = {
    args: { group: fixtures.unread },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('Reading their kills')[0]).toBeVisible()
        await expect(canvas.queryByRole('tab', { name: 'Notes' })).toBeNull()
    },
}

export const Coalition = {
    args: { group: fixtures.coalition },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await overview(canvas)
        await waitFor(() => expect(canvas.getByRole('heading', { name: 'Alliances' })).toBeVisible())
        await expect(canvas.getByText('9 alliances')).toBeVisible()
        await expect(canvas.queryByRole('link', { name: /zKillboard/ })).toBeNull()
        await expect(canvas.getByText(/Pilots still see Tallow Street Team and Lime Kiln as a target/)).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Gull Point' })).toHaveAttribute('href', '/universe/affiliations/alliance/164/')
        await expect(canvas.queryByRole('tab', { name: 'Recommendations' })).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Edit coalition' })).toBeVisible()
        await userEvent.click(canvas.getByRole('tab', { name: 'Structures' }))
        await waitFor(() => expect(canvas.getByText('Gull Point', { selector: 'small' })).toBeVisible())
        await overview(canvas)
    },
}

export const AllianceInACoalition = {
    args: { group: fixtures.alliance_in_a_coalition },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'In The Birch League' })).toHaveAttribute('href', '/universe/affiliations/coalition/9/')
        await userEvent.click(canvas.getByRole('tab', { name: 'Agreements' }))
        await waitFor(() => expect(canvas.getByRole('link', { name: 'From The Birch League' })).toBeVisible())
        await expect(canvas.queryByRole('button', { name: /^Change/ })).toBeNull()
        await expect(canvas.queryByRole('button', { name: 'Edit group' })).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Take out of The Birch League' })).toBeVisible()
        await overview(canvas)
    },
}
