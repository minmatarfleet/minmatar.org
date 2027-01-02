import { expect, userEvent, waitFor, within } from 'storybook/test'
import StandingCoalitionForm from '@components/blocks/affiliations/StandingCoalitionForm.astro'
import * as fixtures from '../../../fixtures/features/affiliations'

export default {
    title: 'Features/Intel and combat/StandingCoalitionForm',
    component: StandingCoalitionForm,
    parameters: {
        docs: {
            description: {
                component: 'Makes a coalition, in the window of "Add group" on `/universe/affiliations/`, or changes one from its page. Once one alliance is picked, those that fly with it are offered (`StandingCoalitionOffers`).',
            },
        },
    },
    argTypes: { coalition: { control: 'object', description: 'The one to change (IntelStandingGroupPage); none to make one.' } },
}

type Play = { canvasElement: HTMLElement }

export const NewCoalition = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'New coalition' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Break up coalition' })).toBeNull()
        await expect(canvas.queryByText(/talking about/)).not.toBeVisible()
        await userEvent.click(canvas.getByRole('radio', { name: 'Developing' }))
        await waitFor(() => expect(canvas.getByText(/talking about/)).toBeVisible())
    },
}

export const EditCoalition = {
    args: { coalition: fixtures.coalition },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await waitFor(() => expect(canvas.getAllByRole('button', { name: /^Remove / })).toHaveLength(9))
        await userEvent.click(canvas.getByRole('button', { name: 'Remove Lime Kiln' }))
        await waitFor(() => expect(canvas.queryByText('Lime Kiln')).toBeNull())
        await expect(canvas.getByRole('button', { name: 'Break up coalition' })).toBeVisible()
    },
}
