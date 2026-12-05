import { expect, within } from 'storybook/test'
import DeploymentBanner from '@components/blocks/DeploymentBanner.astro'
import {
    deployment_member,
    deployment_public,
    deployment_without_campaign,
} from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/DeploymentBanner',
    component: DeploymentBanner,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: [
                    'The alliance deployment bar, a compact toolbar floating above the foot of every page (`Viewport` loads it from `deployment_banner_component`). It names the station the alliance is deployed to, in full, and the campaign it serves, with View campaign.',
                    'A campaign\'s stations come only to alliance members and the campaign\'s members; everyone else sees the campaign and its button. A deployment that serves no campaign shows its station alone. Hide keeps it closed in this browser until the deployment changes.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        stagings: { control: 'object', description: 'The answer from `/api/structures/locations/stagings`.' },
    },
    args: { stagings: deployment_member },
}

export const Member = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('complementary', { name: 'Alliance deployment' })).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: /Jita IV - Moon 4/ })).toHaveAttribute('href', '/structures/60003760/')
        await expect(canvas.getByText('Jita Push')).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: /View campaign/ })).toHaveAttribute('href', '/campaigns/jita-push/')
    },
}

export const Public = {
    args: { stagings: deployment_public },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText(/Jita IV - Moon 4/)).toBeNull()
        await expect(canvas.getByText('Jita Push')).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: /View campaign/ })).toHaveAttribute('href', '/campaigns/jita-push/')
    },
}

export const WithoutCampaign = {
    args: { stagings: deployment_without_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Jita IV - Moon 4 - Caldari Navy Assembly Plant')).toBeInTheDocument()
        await expect(canvas.queryByRole('link', { name: /View campaign/ })).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Hide until the deployment changes' })).toBeInTheDocument()
    },
}

export const Nothing = {
    args: { stagings: { home: null, deployments: [], campaigns: [] } },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('complementary')).toBeNull()
    },
}
