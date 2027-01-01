import { expect, userEvent, within } from 'storybook/test'
import DiscordServerAccess from '@components/blocks/DiscordServerAccess.astro'
import { ADDED_CORPORATIONS, corporation_discord_settings } from '../../../fixtures/features/corporation-discord'

type PlayArgs = { canvasElement: HTMLElement }

const settings = corporation_discord_settings()

export default {
    title: 'Features/Corporations and tribes/DiscordServerAccess',
    component: DiscordServerAccess,
    parameters: {
        docs: {
            description: {
                component: 'A corporation\'s Discord, in the order a CEO decides it: who can join, the roles the bot gives, then what happens to everyone else. Other corporations can be added as rows (#4236); once they accept, their pilots count as members. Put it in a form: a change raises the save bar.',
            },
        },
    },
    argTypes: {
        access: { control: false },
        role_sync: { control: false },
        bot_access: { control: false },
        corporation: { control: 'object', description: 'Whose Discord this is.' },
        added_corporations: { control: 'object', description: 'The other corporations in the setup.' },
        add_url: { control: 'text', description: 'The pop-up that adds a corporation.' },
    },
    args: {
        access: settings.member_access,
        role_sync: settings.role_sync,
        bot_access: settings.bot_access,
        corporation: { corporation_id: settings.corporation_id, name: settings.name },
        add_url: '/partials/corporation_discord_add_component/',
        connect_url: '/redirects/discord_bot_connect_init?corporation_id=98000001',
        reload_url: '/partials/corporation_discord_component/',
    },
}

export const Alone = {
    // The menu needs real layout to open.
    tags: ['browser'],
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pilots in your corporation')).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: /Cinder Vanguard/ })).toHaveValue('1')
        await userEvent.click(canvas.getByRole('button', { name: '+ Add' }))
        await expect(await canvas.findByText('Any in the alliance or Associates')).toBeVisible()
    },
}

export const WithOtherCorporations = {
    args: { added_corporations: ADDED_CORPORATIONS },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pilots in the corporations below')).toBeVisible()
        await expect(canvas.getByRole('combobox', { name: /Cinder Foundry/ }).querySelector('option[selected]')).toHaveValue('2')
        await expect(canvas.getByText('Waiting for them to accept')).toBeVisible()
    },
}
