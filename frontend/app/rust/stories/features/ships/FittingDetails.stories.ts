import { expect, within } from 'storybook/test'
import FittingDetails from '@components/blocks/FittingDetails.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_over, fit_check_signed_out, fit_history, fit_supply, hull_pilots, rifter_fit_groups } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingDetails',
    component: FittingDetails,
    parameters: { docs: { description: { component: 'One opened fit, in the FittingView and on its own page. Fitting and Skill plan on the left; does it fit, buy it and who flies it on the right. On a phone Buy and Pilots become tabs. History is the last tab, on a fit that has changed.' } } },
    argTypes: {
        fitting: { control: 'object', description: 'The fitting.' },
        fitting_groups: { control: 'object', description: 'Its modules by slot.' },
        details: { control: 'object', description: 'What `load_fitting_details` returns.' },
        signed_in: { control: 'boolean', description: 'For the check panel.' },
        view: { control: 'text', description: 'The tab it opens on: `fitting` or `skills`.' },
    },
    args: { fitting: { id: 1, name: '[FL33T] Rifter', ship_id: 587, eft_format: '[Rifter, Brawler]', refits: [] }, fitting_groups: rifter_fit_groups, signed_in: true, page_url: 'https://my.minmatar.org/', details: { check: fit_check_over, check_error: null, supply: fit_supply, pilots: hull_pilots, plan: null, history: fit_history } },
}

export const Opened = {
    play: async ({ canvasElement }: PlayArgs) => {
        await expect([...canvasElement.querySelectorAll('[role=tab]')].map((tab) => tab.textContent?.trim())).toEqual(['Fitting', 'Skill plan', 'Buy', 'Pilots', 'History'])
        await expect(canvasElement.querySelector('.fitting-check')).not.toBeNull()
        await expect(canvasElement.querySelector('.fitting-pilots')).not.toBeNull()
    },
}

export const SignedOut = {
    name: 'Signed out, nothing for sale known, never changed',
    args: { signed_in: false, details: { check: fit_check_signed_out, check_error: null, supply: [], pilots: null, plan: null, history: null } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect([...canvasElement.querySelectorAll('[role=tab]')].map((tab) => tab.textContent?.trim())).toEqual(['Fitting', 'Skill plan'])
    },
}
