import { expect, within } from 'storybook/test'
import DoctrineDetails from '@components/blocks/DoctrineDetails.astro'
import type { PlayArgs } from './_helpers'
import { doctrine_full, doctrine_readiness, doctrine_readiness_academy, doctrine_rifter_nonstrategic } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/DoctrineDetails',
    component: DoctrineDetails,
    // The "fleets in the past 30 days" caption reads `recently_fleets_count` from the page's Alpine scope.
    decorators: [(Story: () => unknown) => `<div x-data="{ recently_fleets_count: 0 }">${Story()}</div>`],
    parameters: {
        docs: {
            description: {
                component: 'The body of a doctrine page, `/ships/doctrines/<id>-<name>/`: the ships under what they do in the fleet (the Fleet Roles guides\' roles, then dreads, carriers, FAX and alts, with an icon to the guide) and the fleets that recently flew it. A group with no ships is not drawn. A signed-in pilot sees whether they can fly each ship. Academy pilots see the same page with their own ships in green and the ones they can\'t fly yet faded. The scenarios show a doctrine with every kind of ship, a member\'s and an academy pilot\'s view, a minimal doctrine and one with no recent fleets.',
            },
        },
    },
    argTypes: {
        doctrine: { control: 'object', description: 'The doctrine (`DoctrineType`) with its fittings by placement; each says its fleet role.' },
        readiness: { control: 'object', description: 'The signed-in pilot\'s characters against each fit (`DoctrineSkillPlans`), and whether they fly with the academy. Null when signed out.' },
        recently_fleets: { control: 'object', description: 'Fleets that flew the doctrine in the last 30 days (`FleetItem[]`). An empty list shows the "no recent fleets" line; the list itself is the fleet block\'s own story.' },
    },
    args: { doctrine: doctrine_full, recently_fleets: [] },
}

const GUIDE = '/guides/'
const headings = (canvasElement: HTMLElement, level: number) =>
    within(canvasElement).queryAllByRole('heading', { level }).map(h => h.textContent?.trim())

export const EveryRole = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(headings(canvasElement, 2)).toEqual([
            'Damage', 'Remote Repair', 'Fleet Support', 'Fleet Disruption', 'Dreads', 'Capitals', 'Alts', 'Recent fleets',
        ])
        await expect(canvas.getByRole('link', { name: 'Remote Repair guide' }).getAttribute('href')).toContain(GUIDE)
        await expect(canvas.getByRole('link', { name: 'Dreads guide' }).getAttribute('href')).toContain(`${GUIDE}dreadnought-guide`)
        await expect(canvas.queryByRole('link', { name: 'Alts guide' })).toBeNull()
        // The one to bring first comes first, whatever order the doctrine lists them in.
        await expect(headings(canvasElement, 3).filter(name => name?.startsWith('Revelation'))).toEqual(['Revelation Navy Issue', 'Revelation'])
        await expect(canvas.getAllByText('Primary')).toHaveLength(1)
        await expect(canvas.getAllByText('For Academy pilots')).toHaveLength(2)
    },
}

export const MemberSignedIn = {
    args: { readiness: doctrine_readiness },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('Ready')).toHaveLength(1)
        await expect(canvas.getAllByText('Skills short')).toHaveLength(2)
        await expect(canvas.getAllByText('Not yet')).toHaveLength(1)
        await expect(canvas.getAllByText('SRP')).toHaveLength(1)
        await expect(canvas.getAllByText('For Academy pilots')).toHaveLength(2)
    },
}

export const AcademyPilot = {
    args: { readiness: doctrine_readiness_academy },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        // The same page as everyone's.
        await expect(headings(canvasElement, 2)[0]).toBe('Damage')
        await expect(canvas.queryByText('For Academy pilots')).toBeNull()
        await expect(canvas.getAllByText('Can’t fly yet')).toHaveLength(1)
        await expect(canvasElement.querySelectorAll('.doctrine-ship--academy')).toHaveLength(2)
    },
}

export const MinimalPrimaryOnly = {
    args: { doctrine: doctrine_rifter_nonstrategic },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(headings(canvasElement, 2)).toEqual(['Damage', 'Alts', 'Recent fleets'])
    },
}

export const NoRecentFleets = {
    args: { doctrine: doctrine_rifter_nonstrategic },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No recent fleets using this doctrine.')).toBeVisible()
        await expect(canvas.getByText('0 fleets in the past 30 days')).toBeVisible()
    },
}
