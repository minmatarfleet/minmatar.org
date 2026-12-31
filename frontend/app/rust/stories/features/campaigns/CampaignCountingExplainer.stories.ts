import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import CampaignCountingExplainer from '@components/blocks/CampaignCountingExplainer.astro'
import { format_date_time } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

const open = async (canvasElement: HTMLElement) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'How do we get these numbers?' }))
    return screen.findByRole('dialog')
}

export default {
    title: 'Features/Campaigns/CampaignCountingExplainer',
    component: CampaignCountingExplainer,
    parameters: {
        docs: {
            description: {
                component: [
                    "\"How do we get these numbers?\" under a campaign's war numbers (Overview) and its battles: a quiet button that opens a dialog saying which killmails count (the campaign's area, between its start and end in EVE time), where they come from (zKillboard, ESI as a backup), how sides, kills, losses and battles are decided, and a #help link for problems.",
                    "It shows the campaign's own start and end, so a claim that fights before the announcement were counted is answered with the date. The text follows the backend's counting rules; change it when they change.",
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        start_at: { control: 'text', description: "The campaign's `start_at` (ISO)." },
        end_at: { control: 'text', description: "The campaign's `end_at` (ISO)." },
    },
    args: { start_at: '2026-12-01T18:00:00Z', end_at: '2027-01-12T18:00:00Z' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const dialog = within(await open(canvasElement))
        // The dialog fades in: wait for it to be opaque.
        await waitFor(() => expect(dialog.getByRole('heading', { name: 'How data is pulled' })).toBeVisible())
        await expect(dialog.getByText(format_date_time('en', '2026-12-01T18:00:00Z'))).toBeVisible()
        await expect(dialog.getByText(format_date_time('en', '2027-01-12T18:00:00Z'))).toBeVisible()
    },
}

export const LateStart = {
    args: { start_at: '2026-12-01T23:30:00Z', end_at: '2026-12-29T23:30:00Z' },
    play: async ({ canvasElement }: Ctx) => {
        const dialog = within(await open(canvasElement))
        await waitFor(() => expect(dialog.getByText(format_date_time('en', '2026-12-01T23:30:00Z'))).toBeVisible())
        await expect(dialog.getByRole('heading', { name: 'Only our kills count' })).toBeVisible()
        await expect(dialog.getByRole('link', { name: '#help' })).toHaveAttribute('href', 'https://discordapp.com/channels/1041384161505722368/1183401618943791186')
    },
}
