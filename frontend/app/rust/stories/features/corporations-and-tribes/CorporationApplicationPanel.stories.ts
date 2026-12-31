import { expect, within } from 'storybook/test'
import CorporationApplicationPanel from '@components/blocks/CorporationApplicationPanel.astro'
import { applied, corporation_page } from '../../../fixtures/features/corporation_page'
import { eve_day_short } from '@helpers/date'

export default {
    title: 'Features/Corporations and tribes/CorporationApplicationPanel',
    component: CorporationApplicationPanel,
    parameters: {
        docs: {
            description: {
                component: "Where the pilot's application stands, above the tabs of a corporation's page (`/alliance/corporations/<corp>/`), with the one thing to do next. The page passes what `GET /api/applications/corporations/{id}/mine` answers. `CorporationApplicationDraft` covers the state before it: answers kept but not sent.",
            },
        },
    },
    argTypes: {
        application: { control: 'object', description: 'MyCorporationApplication; its `state` picks the panel.' },
        corporation: { control: 'object', description: 'CorporationInfo: name, recruiters and usual answer time.' },
        trial_days: { control: 'number', description: 'How long a trial takes; null when it is not known.' },
    },
    args: { corporation: corporation_page(), application: applied('open'), user_id: 7, trial_days: 47 },
}

type Play = { canvasElement: HTMLElement }

export const Sent = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Application sent' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /Open the chat/ })).toHaveAttribute('href', 'https://discord.com/channels/1/2')
        await expect(canvasElement.querySelector('[aria-current="step"]')).toHaveTextContent('Chat with a recruiter')
    },
}

export const TakesLonger = {
    args: { application: applied('open', { sent_at: '2026-12-01T15:04:00Z', reminded_at: '2026-12-03T09:00:00Z' }) },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'No answer yet' })).toBeVisible()
        await expect(canvas.getByText(`We reminded your recruiters on ${eve_day_short('en', '2026-12-03')}.`)).toBeVisible()
    },
}

export const Accepted = {
    args: { application: applied('accepted') },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('button', { name: /Copy/ })).toBeVisible()
    },
}

export const NotAccepted = {
    args: { application: applied('rejected') },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Soltech Armada' }))
            .toHaveAttribute('href', '/alliance/corporations/soltech-armada/apply/')
    },
}

export const WithAnotherCorporation = {
    args: { application: applied('open_elsewhere') },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Move it here' })).toBeVisible()
    },
}
