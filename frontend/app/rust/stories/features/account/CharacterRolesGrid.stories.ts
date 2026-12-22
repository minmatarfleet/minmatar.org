import { expect } from 'storybook/test'
import CharacterRolesGrid from '@components/blocks/CharacterRolesGrid.astro'
import { characters_with_roles, new_character, role_tags } from '../../../fixtures/features/account'

export default {
    title: 'Features/Account/CharacterRolesGrid',
    component: CharacterRolesGrid,
    parameters: {
        docs: {
            description: {
                component: [
                    'Every character\'s roles in one grid on `/account/tags/`: characters are rows, main first, and roles are columns. A click saves straight away, and a failed save puts the tick back and says so by the character.',
                    'Below 64rem each character is a line with its roles underneath, and tapping it opens the roles. A character whose roles came from its skills is highlighted until the pilot changes one.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        characters: { control: 'object', description: 'The pilot\'s characters with their role ids.' },
        tags: { control: 'object', description: 'The site\'s roles; the grid puts them in its own order.' },
        open_character: { control: 'number', description: 'The character whose roles start open on a phone.' },
    },
    args: { characters: characters_with_roles, tags: role_tags },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelectorAll('.character-roles__row')).toHaveLength(3)
        const columns = [...canvasElement.querySelectorAll('.character-roles__column')].map((column) => column.textContent?.trim())
        await expect(columns).toEqual(['Damage', 'Logistics', 'Support', 'Dreadnought', 'Carrier', 'FAX', 'Hauler', 'Industry'])
        await expect(canvasElement.querySelectorAll('input:checked')).toHaveLength(4)
    },
}

export const FilledInFromSkills = {
    args: { characters: [...characters_with_roles, new_character] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const filled = canvasElement.querySelectorAll('.character-roles__row.is-filled')
        await expect(filled).toHaveLength(1)
        await expect(filled[0]).toHaveTextContent('Teo Harrowind')
        await expect(filled[0]).toHaveTextContent('Filled in from skills')
    },
}

export const RoleAddedInTheAdmin = {
    args: { tags: [{ id: 20, title: 'Scout', description: 'scout', image_name: null }, ...role_tags] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const columns = canvasElement.querySelectorAll('.character-roles__column')
        await expect(columns[8]).toHaveTextContent('Scout')
        await expect(columns[8].querySelector('img')).toBeNull()
    },
}

export const NoCharacters = {
    args: { characters: [] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('No characters yet')
        await expect(canvasElement.querySelector('a')).toHaveAttribute('href', '/account/')
    },
}
