import { expect } from 'storybook/test'
import ApplicantDualCitizen from '@components/blocks/ApplicantDualCitizen.astro'
import { flagged_dual_citizen, linked_dual_citizen } from '../../../fixtures/features/corporation-members'

export default {
    title: 'Features/Corporations and tribes/ApplicantDualCitizen',
    component: ApplicantDualCitizen,
    parameters: {
        docs: {
            description: {
                component: 'The dual citizen character of a flagged applicant, above their own characters on an application, for recruiters. How it works: `docs/dual-citizens.md`.',
            },
        },
    },
    argTypes: {
        flag: { control: 'object', description: 'The flag, as the API sends it to who reviews the application.' },
        name: { control: 'text', description: 'The applicant.' },
    },
    args: { flag: flagged_dual_citizen, name: 'Torvin Hale' },
}

type Play = { canvasElement: HTMLElement }

export const NotLinked = {
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement).toHaveTextContent('Not linked yet')
    },
}

export const Linked = {
    args: { flag: linked_dual_citizen },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement).toHaveTextContent('Ivo Marr')
        await expect(canvasElement).toHaveTextContent('Frostpeak Survey')
    },
}

export const SaysNotOne = {
    args: { flag: { ...flagged_dual_citizen, answered: true, answer: 'I left them in November.' } },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement).toHaveTextContent("Torvin Hale says they aren't a dual citizen: I left them in November.")
    },
}
