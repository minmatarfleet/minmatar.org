import { expect, within } from 'storybook/test'
import DoctrineDetails from '@components/blocks/DoctrineDetails.astro'
import type { PlayArgs } from './_helpers'
import {
    doctrine_full, doctrine_gap_elsewhere, doctrine_gap_no_ship, doctrine_gap_skills, doctrine_readiness, doctrine_readiness_academy,
    doctrine_rifter_nonstrategic,
} from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/DoctrineDetails',
    component: DoctrineDetails,
    parameters: {
        docs: {
            description: {
                component: 'The body of a doctrine page, `/ships/doctrines/<id>-<name>/`: what the pilot is missing, then the ships, one role per line (the Fleet Roles guides\' roles, then dreads, carriers, FAX and alts). A ship is a picture with its name; only the ones the pilot is ready for are marked. Academy ships are grey for everyone else. On phones one role is open at a time and the capitals share one. The scenarios show every kind of ship, a member\'s and an academy pilot\'s view, each thing a pilot can be missing, and a small doctrine.',
            },
        },
    },
    argTypes: {
        doctrine: { control: 'object', description: 'The doctrine (`DoctrineType`) with its fittings by placement; each says its fleet role.' },
        readiness: { control: 'object', description: 'What the signed-in pilot is ready for and missing (`DoctrineReadiness`). Null when signed out or unknown.' },
    },
    args: { doctrine: doctrine_full },
}

const rows = (canvasElement: HTMLElement) =>
    Array.from(canvasElement.querySelectorAll('.doctrine-role__head h2')).map((title) => title.textContent?.trim())
const ships = (canvasElement: HTMLElement) =>
    Array.from(canvasElement.querySelectorAll('.doctrine-ship h3')).map((title) => title.textContent?.trim())

export const EveryRole = {
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(rows(canvasElement)).toEqual([
            'Damage', 'Remote Repair', 'Fleet Support', 'Fleet Disruption', 'Dreads', 'Capitals', 'Alts',
        ])
        await expect(canvasElement.querySelector('a[aria-label="Remote Repair guide"]')?.getAttribute('href')).toContain('/guides/')
        await expect(canvasElement.querySelector('a[aria-label="Alts guide"]')).toBeNull()
        // The one to bring first comes first, without a label.
        await expect(ships(canvasElement).filter((name) => name?.startsWith('Revelation'))).toEqual(['Revelation Navy Issue', 'Revelation'])
        await expect(canvasElement.textContent).not.toMatch(/Primary|SRP/)
        await expect(canvasElement.querySelectorAll('.doctrine-ship--faded')).toHaveLength(2)
        await expect(canvasElement.querySelectorAll('.doctrine-ship__ready')).toHaveLength(0)
    },
}

export const MemberReady = {
    args: { readiness: doctrine_readiness },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByText('Ready')).toHaveLength(1)
        await expect(canvasElement.querySelector('.doctrine-gap')).toBeNull()
        await expect(canvasElement.querySelectorAll('.doctrine-ship--faded')).toHaveLength(2)
    },
}

export const AcademyPilot = {
    args: { readiness: doctrine_readiness_academy },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(rows(canvasElement)[0]).toBe('Damage')
        await expect(canvasElement.querySelectorAll('.doctrine-ship--faded')).toHaveLength(0)
        await expect(canvasElement.querySelectorAll('.doctrine-ship__academy')).toHaveLength(2)
    },
}

export const ShipsElsewhere = {
    args: { readiness: doctrine_gap_elsewhere },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Send by freight' })).toBeVisible()
        await expect(canvasElement.querySelectorAll('.doctrine-gap img')).toHaveLength(2)
    },
}

export const NoShip = {
    args: { readiness: doctrine_gap_no_ship },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('link', { name: 'See contracts' })).toBeVisible()
    },
}

export const MissingSkills = {
    args: { readiness: doctrine_gap_skills },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('link', { name: 'View skill plan' })).toBeVisible()
    },
}

export const SmallDoctrine = {
    args: { doctrine: doctrine_rifter_nonstrategic },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(rows(canvasElement)).toEqual(['Damage', 'Alts'])
    },
}
