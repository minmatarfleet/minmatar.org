import { expect, within } from 'storybook/test'
import RecruitsTable from '@components/blocks/recruits/RecruitsTable.astro'
import { recruits_for_leader, recruits_for_recruiter, recruits_with_long_names } from '../../../fixtures/features/recruits'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Corporations and tribes/RecruitsTable',
    component: RecruitsTable,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'Corporation applications › Recruits: the pilots accepted in the last 6 months and what became of them. A CEO or director also sees who accepted each one.' } },
    },
    args: { recruits: recruits_for_leader.recruits, view: recruits_for_leader.view },
}

export const Leader = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Recruited by')).toBeInTheDocument()
        await expect(canvas.getByText('Not recorded')).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'Message Ilsa Sorn on Discord' })).toHaveAttribute('href', 'https://discord.com/users/900000000000000001')
        await expect(canvas.queryByRole('link', { name: 'Message Rusk Ulma on Discord' })).toBeNull()
    },
}

export const Recruiter = {
    args: { recruits: recruits_for_recruiter.recruits, view: recruits_for_recruiter.view },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Kaelen Vorn')).toBeInTheDocument()
        await expect(canvas.queryByText(/recruited by|not recorded/i)).toBeNull()
    },
}

export const LongNames = {
    args: { recruits: recruits_with_long_names },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Wolfgang Amadeus Thunderstruck Mozart')).toBeInTheDocument()
    },
}

export const Empty = {
    args: { recruits: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No recruits yet')).toBeInTheDocument()
    },
}
