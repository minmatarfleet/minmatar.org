import { expect, within } from 'storybook/test'
import TribeGroupExternalGuildPickers from '@components/blocks/TribeGroupExternalGuildPickers.astro'
import { tribe_group_external_guild_options } from '../../../fixtures/features/corporations-and-tribes'

export default {
    title: 'Features/Corporations and tribes/TribeGroupExternalGuildPickers',
    component: TribeGroupExternalGuildPickers,
    parameters: {
        docs: {
            description: {
                component: 'The member role and alert channel pickers for one Discord server (#3001), inside TribeGroupExternalGuildSettings; the partial returns this alone when the People Team picks another server.',
            },
        },
    },
    argTypes: {
        options: { control: 'object', description: 'null when the server\'s roles couldn\'t be read.' },
        role_id: { control: 'text' },
        channel_id: { control: 'text' },
    },
    args: { options: tribe_group_external_guild_options },
}

export const Fresh = {
    name: 'A server just picked',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('combobox', { name: /^Member role/ })).toHaveValue('')
        await expect(canvas.getByRole('option', { name: 'DM the chief' })).toBeInTheDocument()
    },
}

export const Selected = {
    args: { role_id: '1543301902375329923', channel_id: '1543302547157286973' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('select[name="member_role_id"] option[selected]')).toHaveTextContent('Guests')
        await expect(canvasElement.querySelector('select[name="alert_channel_id"] option[selected]')).toHaveTextContent('#general')
    },
}

export const RolesFailed = {
    name: 'Roles could not be read',
    args: { options: null },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent("Couldn't read this server's roles")
    },
}
