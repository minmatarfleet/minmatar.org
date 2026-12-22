import { expect, within } from 'storybook/test'
import DoctrineTier from '@components/blocks/DoctrineTier.astro'
import type { PlayArgs } from './_helpers'
import { rifter_fitting, fittings_t1_busy, hurricane_fitting, stabber_fitting, long_name_fitting, revelation_fitting, revelation_navy_issue_fitting } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/DoctrineTier',
    component: DoctrineTier,
    parameters: {
        docs: {
            description: {
                component: 'The ships of one group of a doctrine page, `/ships/doctrines/<id>-<name>/`: a role, a capital class or Alts, up to five in a row and stacked on phones. A card opens the fit in the page\'s FittingView and copies it. Its outline is gray; red marks the capital the FC wants first, green an academy pilot\'s own ships. Words set into the outline say Primary, Secondary or Minmatar Fleet Academy. Ships that aren\'t the viewer\'s to bring are faded and say why. The scenarios show a signed-out viewer, the three readiness states with SRP, capitals in order, Academy ships for a member and for an academy pilot, a hull listed twice and a busy group.',
            },
        },
    },
    argTypes: {
        fittings: { control: 'object', description: 'The fittings in the group. A card is titled by its hull, or by its fit where the hull is there twice.' },
        viewer: { control: false, description: 'What the page knows about the viewer (`doctrine_viewer`): academy pilot or not, their closest pilot per fit and the hulls SRP covers.' },
    },
    args: { fittings: [rifter_fitting] },
}

const cards = (canvasElement: HTMLElement) => within(canvasElement).queryAllByRole('listitem')
const titles = (canvasElement: HTMLElement) => within(canvasElement).queryAllByRole('heading', { level: 3 }).map(h => h.textContent)
const viewer = (academy: boolean, states: [number, string][] = [], srp: [number, number][] = []) =>
    ({ academy, states: Object.fromEntries(states), srp: Object.fromEntries(srp) })

export const SignedOut = {
    args: { fittings: [hurricane_fitting, stabber_fitting, rifter_fitting] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(titles(canvasElement)).toEqual(['Hurricane', 'Stabber', 'Rifter'])
        const [card] = cards(canvasElement)
        await expect(within(card).getByRole('link').getAttribute('href')).toBe('/ships/fittings/normal/1203-hurricane-autocannon-fleet/')
        await expect(within(card).getByRole('button', { name: 'Copy fit: Hurricane' })).toBeVisible()
        await expect(canvasElement.querySelector('.ship-state')).toBeNull()
    },
}

export const ReadinessAndSrp = {
    args: {
        fittings: [hurricane_fitting, stabber_fitting, rifter_fitting],
        viewer: viewer(false, [[hurricane_fitting.id, 'ready'], [stabber_fitting.id, 'can_fly'], [rifter_fitting.id, 'not_yet']], [[hurricane_fitting.id, 90_000_000]]),
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const [ready, can_fly, not_yet] = cards(canvasElement)
        await expect(within(ready).getByText('Ready')).toBeVisible()
        await expect(within(ready).getByText('SRP')).toBeVisible()
        await expect(within(can_fly).getByText('Skills short')).toBeVisible()
        await expect(within(can_fly).queryByText('SRP')).toBeNull()
        await expect(within(not_yet).getByText('Not yet')).toBeVisible()
        await expect(canvasElement.querySelector('.doctrine-ship--faded')).toBeNull()
    },
}

export const CapitalsInOrder = {
    args: { fittings: [revelation_navy_issue_fitting, revelation_fitting] },
    play: async ({ canvasElement }: PlayArgs) => {
        const [first, next] = cards(canvasElement)
        await expect(within(first).getByText('Primary')).toBeVisible()
        await expect(first).toHaveClass('doctrine-ship--primary')
        await expect(within(next).getByText('Secondary')).toBeVisible()
        await expect(next).toHaveClass('doctrine-ship--plain')
    },
}

export const AcademyShipForMembers = {
    args: { fittings: [hurricane_fitting, { ...stabber_fitting, academy: true, academy_only: true }] },
    play: async ({ canvasElement }: PlayArgs) => {
        const [own, academy] = cards(canvasElement)
        await expect(own).not.toHaveClass('doctrine-ship--faded')
        await expect(academy).toHaveClass('doctrine-ship--faded')
        await expect(within(academy).getByText('Minmatar Fleet Academy')).toBeVisible()
        await expect(within(academy).getByText('For Academy pilots')).toBeVisible()
        // Still theirs to look at and copy.
        await expect(within(academy).getByRole('button', { name: 'Copy fit: Stabber' })).toBeVisible()
    },
}

export const AcademyPilot = {
    args: {
        fittings: [hurricane_fitting, rifter_fitting, { ...stabber_fitting, academy: true, academy_only: true }],
        viewer: viewer(true, [[hurricane_fitting.id, 'not_yet'], [rifter_fitting.id, 'can_fly'], [stabber_fitting.id, 'ready']]),
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const [out_of_reach, open, academy] = cards(canvasElement)
        await expect(within(out_of_reach).getByText('Can’t fly yet')).toBeVisible()
        await expect(out_of_reach).toHaveClass('doctrine-ship--faded')
        await expect(open).toHaveClass('doctrine-ship--plain')
        await expect(academy).toHaveClass('doctrine-ship--academy')
        await expect(within(academy).getByText('Ready')).toBeVisible()
    },
}

export const SameHullTwice = {
    args: { fittings: [{ ...rifter_fitting, fitting_name: '[FL33T] Buffer Rifter' }, { ...rifter_fitting, id: 1299, fitting_name: '[FL33T] Active Rifter' }, long_name_fitting, stabber_fitting] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(titles(canvasElement)).toEqual(['Buffer Rifter', 'Active Rifter', long_name_fitting.fitting_name, 'Stabber'])
    },
}

export const BusyTier = {
    args: { fittings: fittings_t1_busy },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(cards(canvasElement)).toHaveLength(16)
    },
}
