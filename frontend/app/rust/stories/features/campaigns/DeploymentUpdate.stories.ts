import { expect, userEvent, waitFor, within } from 'storybook/test'
import DeploymentUpdate from '@components/blocks/DeploymentUpdate.astro'
import {
    deployment_member,
    deployment_providence,
    deployment_public,
    deployment_without_campaign,
} from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/DeploymentUpdate',
    component: DeploymentUpdate,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: [
                    'News of the alliance\'s deployment: a card that comes in above the bottom bar a second after the page, with the campaign\'s art, its name and one button (`Viewport` loads it from `deployment_update_component` into `PageBar`). A deployment that serves no campaign shows its station on a plain sky.',
                    'It leaves after 10 seconds, but waits while it is pointed at or has the focus. Closed or opened, it stays away until the deployment changes; when it left by itself it comes back another day, three times in all. What was seen is kept in the browser. It waits for the analytics question, and is not shown on the campaign\'s own page.',
                    'The pictures are in `src/data/campaigns/deployment_art.ts`, by campaign. One without a picture gets the plain sky.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        stagings: { control: 'object', description: 'The answer from `/api/structures/locations/stagings`.' },
    },
    args: { stagings: deployment_member },
}

const state = (root: HTMLElement) => (window as any).Alpine.$data(root.querySelector('.deployment-update'))
/** A browser that has seen nothing yet, whatever an earlier story left behind. */
const unseen = (root: HTMLElement) => {
    localStorage.removeItem('deployment_update_opened')
    localStorage.removeItem('deployment_update_seen')
    state(root).shown = null
    state(root).arrive_soon()
}
/** The card after its second's wait. */
const arrived = async (root: HTMLElement, key: string) => {
    await waitFor(() => expect(state(root).shown).toBe(key), { timeout: 4000 })
    return within(root.querySelector(`aside[data-deployment="${key}"]`) as HTMLElement)
}
const opened = () => JSON.parse(localStorage.getItem('deployment_update_opened') ?? '[]')

export const Campaign = {
    args: { stagings: deployment_providence },
    play: async ({ canvasElement }: Ctx) => {
        unseen(canvasElement)
        const card = await arrived(canvasElement, 'second-providence-war:')
        await expect(card.getByText('Second Providence War')).toBeInTheDocument()
        await expect(await card.findByRole('link', { name: 'See the campaign' })).toHaveAttribute('href', '/campaigns/second-providence-war/')
        // It arrives without taking the focus.
        await expect(canvasElement.contains(document.activeElement)).toBe(false)
    },
}

export const Closed = {
    name: 'Closed, it stays away',
    play: async ({ canvasElement }: Ctx) => {
        unseen(canvasElement)
        const card = await arrived(canvasElement, 'jita-push:60003760')
        await userEvent.click(await card.findByRole('button', { name: 'Close' }))
        await expect(state(canvasElement).shown).toBeNull()
        await expect(opened()).toEqual(['jita-push:60003760'])
        // Not even on another day.
        localStorage.removeItem('deployment_update_seen')
        state(canvasElement).arrive()
        await expect(state(canvasElement).shown).toBeNull()
    },
}

export const TwoDeployments = {
    name: 'With two, the one seen least comes first',
    args: { stagings: { ...deployment_member, deployments: [...deployment_member.deployments, { ...deployment_without_campaign.deployments[0], location_id: 60000001, name: 'Amamake staging', short_name: 'Amamake staging' }] } },
    play: async ({ canvasElement }: Ctx) => {
        unseen(canvasElement)
        await arrived(canvasElement, 'jita-push:60003760')
        // The next day.
        const seen = JSON.parse(localStorage.getItem('deployment_update_seen') ?? '{}')
        localStorage.setItem('deployment_update_seen', JSON.stringify({ ...seen, day: 'yesterday' }))
        state(canvasElement).shown = null
        state(canvasElement).arrive()
        const card = await arrived(canvasElement, ':60000001')
        await expect(card.getByText('Amamake staging')).toBeInTheDocument()
    },
}

export const Public = {
    args: { stagings: deployment_public },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.innerHTML).not.toContain('Jita IV - Moon 4')
        unseen(canvasElement)
        const card = await arrived(canvasElement, 'jita-push:')
        await expect(await card.findByRole('link', { name: 'See the campaign' })).toHaveAttribute('href', '/campaigns/jita-push/')
    },
}

export const WithoutCampaign = {
    name: 'No campaign: the station on a plain sky',
    args: { stagings: deployment_without_campaign },
    play: async ({ canvasElement }: Ctx) => {
        unseen(canvasElement)
        const card = await arrived(canvasElement, ':60003760')
        await expect(card.getByText('Jita IV - Moon 4')).toBeInTheDocument()
        await expect(await card.findByRole('link', { name: 'See the station' })).toHaveAttribute('href', '/structures/60003760/')
    },
}

export const Nothing = {
    args: { stagings: { home: null, deployments: [], campaigns: [] } },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelector('.deployment-update')).toBeNull()
    },
}
