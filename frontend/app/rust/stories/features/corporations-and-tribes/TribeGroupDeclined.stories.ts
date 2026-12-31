import { expect, within } from 'storybook/test'
import TribeGroupDeclined from '@components/blocks/TribeGroupDeclined.astro'
import {
    membership_declined,
    membership_declined_quiet,
} from '../../../fixtures/features/corporations-and-tribes'
import { eve_day_short } from '@helpers/date'

export default {
    title: 'Features/Corporations and tribes/TribeGroupDeclined',
    component: TribeGroupDeclined,
    parameters: {
        docs: {
            description: {
                component: [
                    "On a tribe group's page, for a pilot whose last application was declined: who declined it and when, the reason and the chief's message. The Apply button above it says when they may apply again.",
                    'Scenarios show a decline with a reason and message, and an older decline with neither.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        membership: { control: 'object', description: "The pilot's TribeMembership, with the decision fields." },
    },
    args: { membership: membership_declined },
}

export const WithReasonAndMessage = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Declined')).toBeVisible()
        await expect(canvas.getByText(`Hela Brutori declined your application on ${eve_day_short('en', '2026-12-20')} · Missing a required ship or asset`)).toBeVisible()
        await expect(canvas.getByText(/Your Naglfar is in Jita/)).toBeVisible()
    },
}

export const WithoutReason = {
    args: { membership: membership_declined_quiet },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(`Your application was declined on ${eve_day_short('en', '2026-12-20')}`)).toBeVisible()
    },
}
