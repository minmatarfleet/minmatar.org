import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingDetails from '@components/blocks/FittingDetails.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_over, fit_check_signed_out, fit_history, fit_plan_pilot, fit_plan_signed_out, fit_supply, hull_pilots, rifter_contents } from '../../../fixtures/features/ships'

const eft_format = '[Rifter, Brawler]\nGyrostabilizer II\nGyrostabilizer II\nDamage Control II'
const details = { check: fit_check_over, check_error: null, supply: fit_supply, srp_amount: 0, pilots: hull_pilots, plan: fit_plan_pilot, history: fit_history }

export default {
    title: 'Features/Ships/FittingDetails',
    component: FittingDetails,
    parameters: { docs: { description: { component: 'One opened fit, in the FittingView and on its own page: its price, then Overview, Skill plan and History, with the ring beside them. Visual / EFT turns the ring into the text. On a phone the ring comes first. History is there only on a fit that has changed.' } } },
    argTypes: {
        fitting: { control: 'object', description: 'The fitting.' },
        contents: { control: 'object', description: 'What `fitting_contents` returns: slots, drones, cargo and pods.' },
        details: { control: 'object', description: 'What `load_fitting_details` returns.' },
        signed_in: { control: 'boolean', description: 'Signed out the skill plan offers signing in.' },
        is_structure: { control: 'boolean', description: 'A structure has no price, pilots or skill plan.' },
        view: { control: 'text', description: 'The tab it opens on: `overview` or `skills`.' },
        page_url: { control: 'text', description: 'Where signing in comes back to.' },
    },
    args: {
        fitting: { id: 1, name: '[FL33T] Rifter', ship_id: 587, eft_format, refits: [], tags: ['brawl', 'solo'], style: 'brawl', description: 'Get close and stay there.' },
        contents: rifter_contents, signed_in: true, page_url: 'https://my.minmatar.org/', details,
    },
}

const tabs = (canvas: HTMLElement) => [...canvas.querySelectorAll('[role=tab]')].map((tab) => tab.textContent?.trim())

export const Opened = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(tabs(canvasElement)).toEqual(['Overview', 'Skill plan', 'History'])
        await userEvent.click(view.getByRole('button', { name: 'EFT' }))
        await waitFor(() => expect(canvasElement.querySelector('pre')).toBeVisible())
        await waitFor(() => expect(canvasElement.querySelector('.fitting-ring')).not.toBeVisible())
        await userEvent.click(view.getByRole('button', { name: 'Visual' }))
        await waitFor(() => expect(canvasElement.querySelector('.fitting-ring')).toBeVisible())
        await userEvent.click(view.getByRole('button', { name: 'See swaps' }))
        await waitFor(() => expect(view.getByRole('heading', { name: 'Swap 2 modules to fit' })).toBeVisible())
    },
}

export const SignedOut = {
    name: 'Signed out, nothing for sale known, never changed',
    args: { signed_in: false, details: { ...details, check: fit_check_signed_out, supply: [], pilots: null, plan: fit_plan_signed_out, history: null } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(tabs(canvasElement)).toEqual(['Overview', 'Skill plan'])
        await expect(canvasElement.querySelector('.fitting-price, .fitting-over, .fitting-pilots')).toBeNull()
    },
}

export const Structure = {
    args: { is_structure: true, signed_in: false, details: { ...details, check: null, supply: [], pilots: null, plan: null, history: null } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-ring__numbers')).toBeNull()
        await userEvent.click(within(canvasElement).getByRole('tab', { name: 'Skill plan' }))
        await waitFor(() => expect(within(canvasElement).getByText('Structures have no skill plan')).toBeVisible())
    },
}
