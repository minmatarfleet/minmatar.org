import { expect, userEvent, waitFor, within } from 'storybook/test'
import DeploymentUpdate from '@components/blocks/DeploymentUpdate.astro'
import {
    deployment_member,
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
                    'News of the alliance\'s deployment: a small tab on top of the bottom bar, or at the foot of the screen when there is none (`Viewport` loads it from `deployment_update_component` into `PageBar`). It opens the campaign and names it when pointed at. A deployment that serves no campaign opens its station.',
                    'It is lit until the pilot opens it, then plain until a deployment changes; what was opened is kept in the browser. It is not shown on the campaign\'s own page.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        stagings: { control: 'object', description: 'The answer from `/api/structures/locations/stagings`.' },
    },
    args: { stagings: deployment_member },
}

// Every story starts unopened, whatever an earlier one left behind.
const unopened = async () => { localStorage.removeItem('deployment_update_opened') }

const tab = (root: HTMLElement) => within(root).getByRole('link', { name: /Deployment Update/ })
/** Its state, not its class: the unit tests' DOM reads an old class back. */
const lit = (root: HTMLElement): boolean => (window as any).Alpine.$data(tab(root)).lit
/** Pressing the tab, without leaving the story. */
const press = async (root: HTMLElement) => {
    root.addEventListener('click', (event) => event.preventDefault(), { once: true })
    await userEvent.click(tab(root))
}

export const Lit = {
    beforeEach: unopened,
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('complementary', { name: 'Deployment Update' })).toBeInTheDocument()
        await expect(tab(canvasElement)).toHaveAttribute('href', '/campaigns/jita-push/')
        await waitFor(() => expect(lit(canvasElement)).toBe(true))
        await expect(tab(canvasElement).textContent).toContain('Jita Push')
    },
}

export const Opened = {
    beforeEach: unopened,
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(lit(canvasElement)).toBe(true))
        // What arriving on the campaign's page does.
        const state = (window as any).Alpine.$data(tab(canvasElement))
        state.open(state.shown)
        await waitFor(() => expect(lit(canvasElement)).toBe(false))
        await expect(tab(canvasElement)).toHaveAttribute('href', '/campaigns/jita-push/')
    },
}

export const TwoDeployments = {
    name: 'With two, a press opens the one it names',
    args: { stagings: { ...deployment_member, deployments: [...deployment_member.deployments, ...deployment_without_campaign.deployments.map((location) => ({ ...location, location_id: 60000001, name: 'Amamake staging' }))] } },
    beforeEach: unopened,
    play: async ({ canvasElement }: Ctx) => {
        const named = await waitFor(() => {
            const name = tab(canvasElement).textContent
            expect(name).toMatch(/Jita Push|Amamake staging/)
            return name
        })
        const href = tab(canvasElement).getAttribute('href') ?? ''
        await press(canvasElement)
        await new Promise((resolve) => { setTimeout(resolve, 50) })
        await expect(tab(canvasElement)).toHaveAttribute('href', href)
        await expect(tab(canvasElement).textContent).toBe(named)
    },
}

export const Public = {
    args: { stagings: deployment_public },
    beforeEach: unopened,
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.innerHTML).not.toContain('Jita IV - Moon 4')
        await expect(tab(canvasElement)).toHaveAttribute('href', '/campaigns/jita-push/')
    },
}

export const WithoutCampaign = {
    args: { stagings: deployment_without_campaign },
    beforeEach: unopened,
    play: async ({ canvasElement }: Ctx) => {
        await expect(tab(canvasElement)).toHaveAttribute('href', '/structures/60003760/')
        await expect(tab(canvasElement).textContent).toContain('Jita IV - Moon 4 - Caldari Navy Assembly Plant')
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
