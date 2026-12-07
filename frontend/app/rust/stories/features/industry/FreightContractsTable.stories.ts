import { expect, within } from 'storybook/test'
import FreightContractsTable from '@components/blocks/FreightContractsTable.astro'
import { freight_expiring, freight_history, freight_mixed, freight_reward_checks, freight_urgent } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/FreightContractsTable',
    component: FreightContractsTable,
    parameters: {
        docs: {
            description: {
                component: [
                    'The ledger of courier contracts on the alliance freight service, at `/market/freight/contracts/` and its history page. Each row shows who issued the contract, the route, its status, volume, collateral, reward and which hauler is servicing it ("Not taken" until someone accepts).',
                    'The open list comes in queue order: Express and Urgent first, then oldest first. A contract still waiting for a hauler turns red when it expires within a day and pulses within 6 hours, with the time left as a tag.',
                    'Haulers and freight managers also get a Quote check column beside Reward: Correct, Underpaid, Above quote or Not checked, with the quote and the difference in the tooltip. The API sends it only to them, so the column shows only when a row carries a check.',
                    'Outside history a button leads to the historical contracts. Scenarios show an empty ledger, a mix of outstanding, in-progress and finished contracts, contracts about to expire, reward checks, and a long history list.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        contracts: { control: 'object', description: '`FreightContract[]`, in the order to list them (queue order, or newest first in history).' },
        is_history: { control: 'boolean', description: 'Hides the "View all historical contracts" button.' },
    },
    args: { contracts: freight_mixed, is_history: false },
}

export const MixedStatuses = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('columnheader')).toHaveLength(8)
        await expect(canvas.getAllByRole('row')).toHaveLength(4)
        await expect(canvas.getByText('Outstanding')).toBeVisible()
        await expect(canvas.getByText('In progress')).toBeVisible()
        await expect(canvas.getByText('Recently completed')).toBeVisible()
        await expect(canvas.getByText('Jita IV - Moon 4 - Caldari Navy Assembly Plant → Amamake - Rattini Tribe Freeport')).toBeVisible()
        await expect(canvas.getByText('2,500,000,000')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'View all historical contracts' })).toHaveAttribute('href', '/market/freight/contracts/history/')
    },
}

export const HaulKinds = {
    args: { contracts: [freight_urgent, ...freight_mixed] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // Corporation, Express and Urgent rows are tinted and tagged; standard rows aren't.
        await expect(canvas.getByText('Urgent')).toBeVisible()
        await expect(canvas.getByText('Corporation')).toBeVisible()
        await expect(canvas.getByText('Express')).toBeVisible()
        const kinds = [...canvasElement.querySelectorAll('[data-kind]')].map((row) => row.getAttribute('data-kind'))
        await expect(kinds).toEqual(['urgent', 'corporation', 'express'])
    },
}

export const ExpiringSoon = {
    args: { contracts: freight_expiring },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // Red within a day, pulsing within 6 hours; the time left is spelled out too.
        const expiry = [...canvasElement.querySelectorAll('[role="row"].freight-contract-item')].map((row) => row.getAttribute('data-expiry'))
        await expect(expiry).toEqual(['imminent', 'soon', null])
        await expect(canvas.getAllByText(/^Expires in /)).toHaveLength(2)
    },
}

export const RewardChecks = {
    args: { contracts: freight_reward_checks },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('columnheader')).toHaveLength(9)
        await expect(canvas.getByRole('columnheader', { name: 'Quote check' })).toBeVisible()
        for (const text of ['Correct', 'Underpaid', 'Above quote', 'Not checked']) {
            await expect(canvas.getByText(text)).toBeVisible()
        }
        await expect(canvas.getByText('Underpaid')).toHaveAttribute('data-tippy-content', 'Quote: 38,000,000 ISK, 13,000,000 ISK short')
        await expect(canvas.getByText('Above quote')).toHaveAttribute('data-tippy-content', 'Quote: 38,000,000 ISK, 7,000,000 ISK over')
    },
}

export const NoRewardCheckForRequesters = {
    args: { contracts: freight_mixed },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // Rows without a check (anyone but haulers and managers): no column.
        await expect(canvas.queryByRole('columnheader', { name: 'Quote check' })).toBeNull()
        await expect(canvasElement.querySelector('[data-reward-check]')).toBeNull()
    },
}

export const NotTakenUntilAccepted = {
    args: { contracts: freight_mixed.slice(0, 2) },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('Not taken')).toHaveLength(1)
        await expect(canvas.getByText('Auga Hauler')).toBeVisible()
    },
}

export const IssuerNotOnSite = {
    args: { contracts: [{ ...freight_mixed[0], issuer_id: 77777, issuer_character_name: null, issuer_name: 'Hauling Customer' }] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // A customer with no character on the site still gets a row, with
        // their EVE name (stored when contracts sync) linking to EVE Who.
        await expect(canvas.getAllByRole('row')).toHaveLength(2)
        const link = canvas.getByRole('link', { name: 'Hauling Customer' })
        await expect(link).toHaveAttribute('href', 'https://evewho.com/character/77777')
        await expect(link).toHaveAttribute('target', '_blank')
        await expect(canvas.queryByText('Unknown pilot')).toBeNull()
    },
}

export const IssuerNameNotLookedUpYet = {
    args: { contracts: [{ ...freight_mixed[0], issuer_id: 77777, issuer_character_name: null, issuer_name: null }] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // Until the next sync names the issuer, the row reads "Unknown pilot".
        await expect(canvas.getByText('Unknown pilot')).toBeVisible()
        await expect(canvas.queryByRole('link', { name: /evewho/i })).toBeNull()
    },
}

export const IssuerOnSiteKeepsProfile = {
    args: { contracts: [freight_mixed[0]] },
    play: async ({ canvasElement }: Ctx) => {
        // A pilot on the site keeps the badge that opens their profile, not EVE Who.
        await expect(canvasElement.querySelector('a[href^="https://evewho.com"]')).toBeNull()
    },
}

export const Empty = {
    args: { contracts: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryAllByRole('row')).toHaveLength(1)
        await expect(canvas.getByRole('link', { name: 'View all historical contracts' })).toBeVisible()
    },
}

export const History = {
    args: { contracts: freight_history, is_history: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row')).toHaveLength(13)
        await expect(canvas.queryByRole('link', { name: 'View all historical contracts' })).toBeNull()
        await expect(canvas.getAllByText('Recently completed')).toHaveLength(12)
    },
}
