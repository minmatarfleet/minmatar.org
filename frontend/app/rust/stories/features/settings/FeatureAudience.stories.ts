import { expect, within } from 'storybook/test'
import FeatureAudience from '@components/blocks/FeatureAudience.astro'
import { nine_pilots, nobody_added, whole_alliance } from '../../../fixtures/features/feature-audience'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Settings/FeatureAudience',
    component: FeatureAudience,
    parameters: {
        docs: {
            description: {
                component: '"Who can see {feature}": only pilots its managers add, or everyone in the alliance. For any feature with the `audience` scope; load it with `/partials/feature_audience_component/?code=`, which saves each change at once.',
            },
        },
    },
    argTypes: {
        audience: { control: 'object', description: '`FeatureAudience` from `/api/features/{code}/audience`.' },
        feature_name: { control: 'text', description: "The feature's name as pilots know it." },
        url: { control: 'text', description: 'The partial every change posts to.' },
        search_url: { control: 'text', description: 'Partial listing the pilots who can be added.' },
        error: { control: 'text', description: 'Why the last change failed.' },
    },
    args: {
        audience: nine_pilots,
        feature_name: 'Ships',
        url: '/partials/feature_audience_component/?code=freight.ships',
        search_url: '/partials/feature_audience_search_component/?code=freight.ships',
    },
}

export const AddedPilots = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Who can see Ships' })).toBeVisible()
        await expect(canvas.getByRole('radio', { name: 'Only pilots you add' })).toBeChecked()
        await expect(canvas.getByRole('combobox', { name: 'Add a pilot' })).toBeVisible()
        await expect(canvas.getAllByRole('listitem')).toHaveLength(9)
        await expect(canvas.getByRole('button', { name: 'Remove Arna Kvist' })).toBeVisible()
    },
}

export const NobodyAdded = {
    args: { audience: nobody_added },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('combobox', { name: 'Add a pilot' })).toBeVisible()
        await expect(canvas.queryByRole('list')).toBeNull()
    },
}

export const Everyone = {
    args: { audience: whole_alliance },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: 'Everyone in the alliance' })).toBeChecked()
        await expect(canvas.queryByRole('combobox')).toBeNull()
        await expect(canvas.queryByText('Arna Kvist')).toBeNull()
    },
}

export const Refused = {
    args: { error: 'Only alliance pilots can be added.' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('Only alliance pilots can be added.')
    },
}
