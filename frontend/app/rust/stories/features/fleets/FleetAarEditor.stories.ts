import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetAarEditor from '@components/blocks/FleetAarEditor.astro'
import { draft, posted } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetAarEditor',
    component: FleetAarEditor,
    parameters: {
        docs: {
            description: {
                component: 'Where the FC writes the after action report. It starts with the fights in it; a draft saves itself, a posted report changes on Save changes.',
            },
        },
    },
    argTypes: {
        report: { control: 'object', description: 'The draft or posted report (FleetAar).' },
        has_fights: { control: 'boolean', description: 'Offer Make a battle report.' },
        aar_link: { control: 'text', description: 'A report already written in Discord.' },
        can_edit_link: { control: 'boolean', description: 'The viewer may change that link.' },
    },
    args: { report: draft, has_fights: true, can_edit_link: true },
}

type Play = { canvasElement: HTMLElement }

export const Draft = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const post = canvas.getByRole('button', { name: 'Post to #aars' })
        await expect(post).toBeDisabled()
        await waitFor(() => expect(canvas.getAllByPlaceholderText('What happened?')).toHaveLength(3))
        await userEvent.type(canvas.getByLabelText('Prologue'), 'We formed.')
        await waitFor(() => expect(post).toBeEnabled())
    },
}

export const Posted = {
    args: { report: { ...posted, can_edit: true } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Save changes' })).toBeVisible()
        await expect(within(canvasElement).getByText('The bot changes its post in #aars too.')).toBeVisible()
    },
}

export const SiteOnly = {
    args: { report: { ...draft, site_only: 'private' } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Publish' })).toBeVisible()
    },
}
