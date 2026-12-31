import { expect, within } from 'storybook/test'
import SourcingMine from '@components/blocks/sourcing/SourcingMine.astro'
import { buying, contract_up, not_started, paid, part_delivered, pilot, waiting, wrong_price } from '../../../fixtures/features/sourcing'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/SourcingMine',
    component: SourcingMine,
    parameters: {
        docs: { description: { component: 'Fitting orders › Sourcing: the pilot’s claims, with the two steps and every value to copy.' } },
    },
    argTypes: {
        claims: { control: 'object', description: '`SourcingMine[]`: open ones first.' },
        contract_from: { control: 'text', description: 'The station the contract is made in.' },
        url: { control: 'text', description: 'The Sourcing partial.' },
    },
    args: { claims: [buying, contract_up, paid, not_started], contract_from: pilot.contract_from, url: '/partials/sourcing_component/' },
}

export const Mixed = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('401,670,000')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Copy contract price' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Give this item back' })).toBeVisible()
        await expect(canvas.getAllByText(new RegExp(`Paid ${eve_day_short('en', '2026-12-21')}`))[0]).toBeInTheDocument()
        await expect(canvas.getAllByText(/Ended, no buy order in time/)[0]).toBeInTheDocument()
    },
}

export const JustClaimed = {
    args: { claims: [waiting] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getAllByText(new RegExp(`Buy order up by ${eve_day_short('en', '2026-12-27')}`))[0]).toBeInTheDocument()
    },
}

export const PartDelivered = {
    args: { claims: [part_delivered] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('20 of 60')).toBeVisible()
        await expect(canvas.getByText('267,780,000')).toBeVisible()
    },
}

export const WrongPrice = {
    args: { claims: [wrong_price] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Your contract asks too much. 60 pay 401,670,000 ISK.')).toBeVisible()
    },
}
