import { expect, userEvent, within } from 'storybook/test'
import DiscordBotAbilities from '@components/blocks/DiscordBotAbilities.astro'
import { discord_bot_access } from '../../../fixtures/features/corporations-and-tribes'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Corporations and tribes/DiscordBotAbilities',
    component: DiscordBotAbilities,
    parameters: {
        docs: {
            description: {
                component: 'What our bot may do on a Discord server (#4210): the list to pick from before adding it, and the same list, "What the bot can do", to change it later. Each line names what it does, with Discord\'s name for the permission beneath. Its button goes to Discord, which confirms every change.',
            },
        },
    },
    argTypes: {
        access: { control: false, description: 'The API\'s DiscordBotAccess for one use of a server.' },
        action: { control: 'text', description: 'The redirect page that starts the trip to Discord.' },
        params: { control: 'object', description: 'What that page needs.' },
        connected: { control: 'boolean' },
        in_dialog: { control: 'boolean', description: 'The button is the dialog\'s action, with Cancel.' },
        ticker: { control: 'text' },
        variant: { control: 'inline-radio', options: ['primary', 'secondary'] },
    },
    args: {
        access: discord_bot_access('corporation', ['view', 'invite']),
        action: '/redirects/discord_bot_connect_init',
        params: { corporation_id: '98000001' },
        ticker: 'CNDR',
    },
}

export const Add = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('checkbox', { name: /Keep a working invite on your page/ })).toBeChecked()
        await expect(canvas.getByText('Name your members [CNDR] Pilot')).toBeVisible()
        await expect(canvas.getByText('Always')).toBeVisible()
        const post = canvas.getByRole('checkbox', { name: /Post fleets in the channels you pick/ })
        const ping = canvas.getByRole('checkbox', { name: /Ping @here when a fleet starts/ })
        // A ping goes out with a post.
        await userEvent.click(ping)
        await expect(post).toBeChecked()
        await userEvent.click(post)
        await expect(ping).not.toBeChecked()
        await expect(canvas.getByRole('button', { name: 'Add to Discord' })).toBeVisible()
    },
}

export const Change = {
    name: 'What the bot can do',
    args: { access: discord_bot_access('corporation', ['view', 'invite', 'roles', 'names']), connected: true },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'What the bot can do' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Continue to Discord' })).toBeNull()
        await userEvent.click(canvas.getByRole('checkbox', { name: /Remove people who aren’t allowed/ }))
        await expect(await canvas.findByRole('button', { name: 'Continue to Discord' })).toBeVisible()
        await expect(canvas.getByText('Discord asks you to confirm')).toBeVisible()
    },
}

export const Administrator = {
    name: 'Still an administrator',
    args: {
        access: discord_bot_access('campaign_ally', ['view', 'post', 'ping'], {
            administrator: true,
            lost_channels: [{ id: '12', name: 'fleet-pings' }],
        }),
        action: '/redirects/campaign_discord_bot_connect_init',
        params: { slug: 'northern-push', purpose: 'link', server: '4242' },
        connected: true,
        in_dialog: true,
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('The bot is an administrator on this server. This is all it needs.')).toBeVisible()
        await expect(canvas.getByText(/Add the bot to these private channels first.*#fleet-pings/)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Reduce in Discord' })).toBeVisible()
    },
}

export const OutOfDate = {
    name: 'Discord didn\'t answer',
    args: { access: discord_bot_access('tribe', ['view', 'roles'], { known: false }), connected: true, in_dialog: true },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Discord didn’t answer, so this may be out of date.')).toBeVisible()
    },
}

export const InUseElsewhere = {
    name: 'Something else on the server uses it',
    args: {
        access: (() => {
            const access = discord_bot_access('corporation', ['view', 'invite', 'post', 'ping'])
            return { ...access, abilities: access.abilities.map((row) => ({ ...row, elsewhere: row.key === 'post' || row.key === 'ping' })) }
        })(),
        connected: true,
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('In use elsewhere')).toHaveLength(2)
        await expect(canvas.queryByRole('checkbox', { name: /Ping @here/ })).toBeNull()
        await expect(canvas.getByRole('checkbox', { name: /Keep a working invite/ })).toBeChecked()
    },
}
