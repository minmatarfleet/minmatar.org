import { expect } from 'storybook/test'
import DiscordLoginNotice from '@components/blocks/DiscordLoginNotice.astro'

export default {
    title: 'Features/Account/DiscordLoginNotice',
    component: DiscordLoginNotice,
    parameters: {
        docs: {
            description: {
                component: "The sign-in screen: what signing in does and one button to Discord. From a corporation's Apply button it names the corporation; after a failed sign-in it says so and the same button tries again.",
            },
        },
    },
    args: {},
}

export const SignIn = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('h1')?.textContent).toBe('Sign in')
        await expect(canvasElement.querySelectorAll('button')).toHaveLength(1)
        await expect(canvasElement.querySelector('[role="alert"]')).toBeNull()
    },
}

export const ToApply = {
    args: { corporation: { corporation_id: 98726134, corporation_name: 'Rattini Tribe' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('h1')?.textContent).toBe('Sign in to apply to Rattini Tribe')
    },
}

export const Failed = {
    args: { error: 'Discord didn’t sign you in. Try again.' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('[role="alert"]')?.textContent).toContain('Try again')
        await expect(canvasElement.querySelectorAll('button')).toHaveLength(1)
    },
}
