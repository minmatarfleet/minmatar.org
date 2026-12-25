import { expect, within } from 'storybook/test'
import FeatureCharacters from '@components/blocks/FeatureCharacters.astro'
import { nine_characters } from '../../../fixtures/features/feature-characters'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Settings/FeatureCharacters',
    component: FeatureCharacters,
    parameters: {
        docs: {
            description: {
                component: '"Who can see {feature}": the characters its managers added by name. For any feature with the `characters` scope; load it with `/partials/feature_characters_component/?code=`, which saves each change at once.',
            },
        },
    },
    argTypes: {
        code: { control: 'text', description: "The feature's code." },
        characters: { control: 'object', description: '`FeatureCharacter[]` from `/api/features/{code}/characters`.' },
        feature_name: { control: 'text', description: "The feature's name as pilots know it." },
        url: { control: 'text', description: 'The partial every change posts to.' },
        search_url: { control: 'text', description: 'Partial listing characters by name.' },
        hint: { control: 'text', description: 'What to know before adding.' },
        error: { control: 'text', description: 'Why the last change failed.' },
    },
    args: {
        code: 'freight.ships',
        characters: nine_characters,
        feature_name: 'Ships',
        url: '/partials/feature_characters_component/?code=freight.ships',
        search_url: '/partials/campaign_character_search_component',
    },
}

export const AddedCharacters = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Who can see Ships' })).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: 'Add a character' })).toBeVisible()
        await expect(canvas.getAllByRole('listitem')).toHaveLength(9)
        await expect(canvas.getByRole('button', { name: 'Remove Arna Kvist' })).toBeVisible()
    },
}

export const NobodyAdded = {
    args: {
        code: 'market.ship_orders',
        characters: [],
        feature_name: 'Ship orders',
        hint: 'Add two pilots or more: nobody can supply their own order.',
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('combobox', { name: 'Add a character' })).toBeVisible()
        await expect(canvas.getByText(/^Add two pilots or more/)).toBeVisible()
        await expect(canvas.queryByRole('list')).toBeNull()
    },
}

export const Refused = {
    args: { error: 'No character is called Arna Kvis.' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('No character is called Arna Kvis.')
    },
}
