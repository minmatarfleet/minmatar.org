import { expect, userEvent, waitFor, within } from 'storybook/test'
import FreightContractsTable from '@components/blocks/FreightContractsTable.astro'
import { freight_expiring, freight_history, freight_mixed, freight_reward_checks, freight_urgent, without_freight_details } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

const open_contracts = freight_mixed.slice(0, 2)
const express = { ...freight_mixed[2], status: 'outstanding' as const, completed_by_id: null, completed_by_character_name: null }
const headers = (canvas: ReturnType<typeof within>) => canvas.getAllByRole('columnheader').map((header) => header.textContent?.trim())

export default {
    title: 'Features/Industry/FreightContractsTable',
    component: FreightContractsTable,
    parameters: {
        docs: {
            description: {
                component: [
                    'The courier contracts on the Freight pages: the open queue at `/market/freight/contracts/` (a pilot\'s own contracts for anyone but haulers), and the finished ones in History.',
                    'The queue comes in order: Express and Urgent first, then oldest first. Servicing names the hauler, or says "Not taken", with the kind of haul and the time left under it. A contract still waiting for a hauler turns red when it expires within a day and pulses within 6 hours.',
                    'Haulers and freight managers get an arrow on the left of each row that opens its reward and collateral, and in History its route, delivery time and quote check too. The API sends those values only to them, so the arrows show only when a row carries a quote check.',
                    'On a phone each contract is a few short lines. In History the page\'s search box (`item_name_filter`) hides the rows that don\'t match.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        contracts: { control: 'object', description: '`FreightContract[]`, in the order to list them.' },
        is_history: { control: 'boolean', description: 'Finished contracts: fewer columns, the rest in the breakdown.' },
    },
    args: { contracts: freight_reward_checks, is_history: false },
}

export const Queue = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(headers(canvas)).toEqual(['Details', 'Created', 'Creator', 'Start', 'End', 'Size (m³)', 'Quote check', 'Servicing'])
        const arrows = canvas.getAllByRole('button', { name: /^Details of the contract from / })
        await expect(arrows).toHaveLength(4)
        await expect(arrows[1]).toHaveAttribute('aria-expanded', 'false')
        await userEvent.click(arrows[1])
        await waitFor(() => expect(arrows[1]).toHaveAttribute('aria-expanded', 'true'))
        await waitFor(() => expect(canvas.getByText('25,000,000 ISK')).toBeVisible())
        await expect(canvas.getAllByText('2,500,000,000 ISK')[1]).toBeVisible()
        await expect(arrows[0]).toHaveAttribute('aria-expanded', 'false')
    },
}

export const QuoteChecks = {
    play: async ({ canvasElement }: Ctx) => {
        const checks = [...canvasElement.querySelectorAll('[data-reward-check]')].map((row) => row.getAttribute('data-reward-check'))
        await expect(checks).toEqual(['correct', 'underpaid', 'above', 'unchecked'])
        const [underpaid] = within(canvasElement).getAllByText('Underpaid')
        await expect(underpaid).toHaveAttribute('data-tippy-content', 'Quote: 38,000,000 ISK, 13,000,000 ISK short')
        const [above] = within(canvasElement).getAllByText('Above quote')
        await expect(above).toHaveAttribute('data-tippy-content', 'Quote: 38,000,000 ISK, 7,000,000 ISK over')
    },
}

export const YourContracts = {
    args: { contracts: without_freight_details([express, ...open_contracts]) },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(headers(canvas)).toEqual(['Created', 'Creator', 'Start', 'End', 'Size (m³)', 'Servicing'])
        await expect(canvas.queryByRole('button', { name: /^Details of/ })).toBeNull()
        await expect(canvas.queryByText(/ ISK$/)).toBeNull()
    },
}

export const HaulKinds = {
    args: { contracts: [freight_urgent, express, ...open_contracts] },
    play: async ({ canvasElement }: Ctx) => {
        // Corporation, Express and Urgent rows are tinted and named; standard rows aren't.
        const kinds = [...canvasElement.querySelectorAll('[data-kind]')]
        await expect(kinds.map((row) => row.getAttribute('data-kind'))).toEqual(['urgent', 'express', 'corporation'])
        await expect(within(kinds[0] as HTMLElement).getAllByText('Urgent').length).toBeGreaterThan(0)
    },
}

export const ExpiringSoon = {
    args: { contracts: freight_expiring },
    play: async ({ canvasElement }: Ctx) => {
        // Red within a day, pulsing within 6 hours; the time left is spelled out too.
        const rows = [...canvasElement.querySelectorAll<HTMLElement>('.freight-contract')]
        await expect(rows.map((row) => row.getAttribute('data-expiry'))).toEqual(['imminent', 'soon', null])
        await expect(within(rows[0]).getAllByText(/^Expires in /).length).toBeGreaterThan(0)
        await expect(within(rows[2]).queryByText(/^Expires in /)).toBeNull()
    },
}

export const IssuerNotOnSite = {
    args: { contracts: [{ ...freight_mixed[0], issuer_id: 77777, issuer_character_name: null, issuer_name: 'Hauling Customer' }] },
    play: async ({ canvasElement }: Ctx) => {
        // A customer with no character on the site still gets a row, with
        // their EVE name (stored when contracts sync) linking to EVE Who.
        const link = canvasElement.querySelector('a[href="https://evewho.com/character/77777"]')
        await expect(link).toHaveTextContent('Hauling Customer')
        await expect(link).toHaveAttribute('target', '_blank')
        await expect(within(canvasElement).queryByText('Unknown pilot')).toBeNull()
    },
}

export const IssuerNameNotLookedUpYet = {
    args: { contracts: [{ ...freight_mixed[0], issuer_id: 77777, issuer_character_name: null, issuer_name: null }] },
    play: async ({ canvasElement }: Ctx) => {
        // Until the next sync names the issuer, the row reads "Unknown pilot".
        await expect(within(canvasElement).getAllByText('Unknown pilot').length).toBeGreaterThan(0)
        await expect(canvasElement.querySelector('a[href^="https://evewho.com"]')).toBeNull()
    },
}

export const History = {
    args: { contracts: freight_history, is_history: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(headers(canvas)).toEqual(['Details', 'Created', 'Creator', 'Size (m³)', 'Status', 'Delivered by'])
        await expect(canvasElement.querySelectorAll('.freight-contract')).toHaveLength(12)
        await userEvent.click(canvas.getAllByRole('button', { name: /^Details of the contract from / })[0])
        const details = canvasElement.querySelector<HTMLElement>('.freight-contract__details')!
        await waitFor(() => expect(details).toBeVisible())
        await expect([...details.querySelectorAll('dt')].map((label) => label.textContent)).toEqual(['Start', 'End', 'Reward', 'Collateral', 'Delivery time', 'Quote check'])
        await expect(within(details).getByText('1,800,000 ISK')).toBeVisible()
        await expect(within(details).getByText('12 hours')).toBeVisible()
    },
}

export const HistoryForOtherPilots = {
    args: { contracts: without_freight_details(freight_history), is_history: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(headers(canvas)).toEqual(['Created', 'Creator', 'Size (m³)', 'Status', 'Delivered by'])
        await expect(canvasElement.querySelector('.freight-contract__details')).toBeNull()
        await expect(canvas.queryByRole('button', { name: /^Details of/ })).toBeNull()
    },
}

export const Empty = {
    args: { contracts: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryAllByRole('row')).toHaveLength(1)
    },
}
