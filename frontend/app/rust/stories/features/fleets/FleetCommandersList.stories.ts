import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetCommandersList from '@components/blocks/FleetCommandersList.astro'
import { commanders, commanders_by_timezone, FCS } from '../../../fixtures/features/fleets'

export default {
    title: 'Features/Fleets/FleetCommandersList',
    component: FleetCommandersList,
    parameters: {
        docs: {
            description: {
                component: [
                    'The Fleet Commanders tribe group in tiers, one per rank (Strategic FC, Skirmish FC, ...), highest first: on Fleets › Commanders (`/fleets/commanders`) and on the group\'s own Members tab (#3702). Pilots without a rank form the plain "FC" tier at the bottom. Inside a tier the FC who has led the most fleets comes first, and pilots who have never led are dimmed. With more than one tier, the top tier has wide cards and the rest portrait cards.',
                    'Timezone chips (All, then each timezone someone plays in, and No TZ yet) filter the cards in place; tiers with nobody left hide. The `actions` slot sits at the end of the chip row (the group page puts Edit ranks there).',
                    'The scenarios show the full roster, timezone filtering, a single commander, an all-unranked roster, a busy roster of 24 and the empty state.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        commanders: { control: 'object', description: 'FleetCommander rows from the API: rank, fleets led, last led, timezone.' },
    },
    args: { commanders },
}

export const Typical = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const tiers = canvas.getAllByRole('heading', { level: 2 }).map((h) => h.firstChild?.textContent?.trim())
        // Highest rank first, unranked "FC" last.
        await expect(tiers).toEqual(['Strategic FC', 'Skirmish FC', 'FC'])
        await expect(canvasElement.querySelectorAll('article')).toHaveLength(6)
        // Most fleets led comes first inside a tier.
        const strategic = [...canvasElement.querySelectorAll('section')[0].querySelectorAll('strong')].map((s) => s.textContent)
        await expect(strategic).toEqual([FCS.keldar.name, FCS.brakka.name])
        await expect(canvas.getByText(/112 fleets/)).toBeVisible()
        await expect(canvas.getByText(/1 fleet(?!s)/)).toBeVisible()
        await expect(canvas.getByText(/last fleet today/)).toBeVisible()
    },
}

export const FilterByTimezone = {
    args: { commanders: commanders_by_timezone },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const chips = within(canvas.getByRole('group', { name: 'Timezone' })).getAllByRole('button')
        await expect(chips.map((chip) => chip.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['All6', 'USTZ3', 'EUTZ3', 'AUTZ1', 'No TZ yet1'])
        await expect(chips[0]).toHaveAttribute('aria-pressed', 'true')
        // The top tier is wide; the rest are portrait cards.
        const grids = canvasElement.querySelectorAll('.fleet-commanders__grid')
        await expect(grids[0]).toHaveClass('fleet-commanders__grid--featured')
        await expect(grids[1]).not.toHaveClass('fleet-commanders__grid--featured')

        // aria-pressed follows the click in a browser; vitest's DOM doesn't apply Alpine's bindings.
        await userEvent.click(canvas.getByRole('button', { name: /^AUTZ/ }))
        const visible = () => [...canvasElement.querySelectorAll<HTMLElement>('article')].filter((a) => a.style.display !== 'none')
        await waitFor(() => expect(visible().map((a) => a.querySelector('strong')?.textContent)).toEqual([FCS.tarsus.name]))
        // Only Skirmish FC has an AUTZ commander: the other tiers hide, and its count follows the filter.
        // A browser hides the emptied tiers a frame after their cards.
        const sections = [...canvasElement.querySelectorAll<HTMLElement>('section')]
        await waitFor(() => expect(sections.filter((s) => s.style.display !== 'none').map((s) => s.querySelector('h2')?.textContent?.trim())).toEqual(['Skirmish FC1']))

        await userEvent.click(canvas.getByRole('button', { name: /^All/ }))
        await waitFor(() => expect(visible()).toHaveLength(6))
    },
}

export const NoChipsWhenEveryoneSharesAZone = {
    args: { commanders: commanders_by_timezone.map((commander) => ({ ...commander, timezone: { brackets: ['EUTZ'], secondary: [], source: 'calculated' as const, weekend: [] } })) },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).queryByRole('group', { name: 'Timezone' })).toBeNull()
        await expect(canvasElement.querySelectorAll('article')).toHaveLength(6)
    },
}

export const BasePlusBracketAndNoTz = {
    args: { commanders: commanders_by_timezone },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const visible = () => [...canvasElement.querySelectorAll<HTMLElement>('article')].filter((a) => a.style.display !== 'none').map((a) => a.querySelector('strong')?.textContent)
        // EUTZ matches EUTZ+ too: keldar, tarsus, vaenne.
        await userEvent.click(canvas.getByRole('button', { name: /^EUTZ/ }))
        await waitFor(() => expect(visible()).toHaveLength(3))
        await expect(visible()).toEqual(expect.arrayContaining([FCS.keldar.name, FCS.tarsus.name, FCS.vaenne.name]))
        // No TZ yet shows only the commander with no brackets; the other tiers hide.
        await userEvent.click(canvas.getByRole('button', { name: /^No TZ yet/ }))
        await waitFor(() => expect(visible()).toEqual([FCS.ilsa.name]))
        // A browser hides the emptied tiers a frame after their cards.
        const sections = [...canvasElement.querySelectorAll<HTMLElement>('section')]
        await waitFor(() => expect(sections.filter((s) => s.style.display !== 'none')).toHaveLength(1))
    },
}

export const AllUnrankedHasNoFeaturedGrid = {
    args: { commanders: commanders_by_timezone.map((commander) => ({ ...commander, rank_name: null, rank_order: null })) },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelectorAll('.fleet-commanders__grid')).toHaveLength(1)
        await expect(canvasElement.querySelector('.fleet-commanders__grid--featured')).toBeNull()
    },
}

export const NullTimezoneAndFleetsTotal = {
    args: { commanders: [{ ...commanders[0], timezone: null, fleets_total: null, last_led: null }, commanders[1]] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelectorAll('article')).toHaveLength(2)
    },
}

export const ActionsSlot = {
    args: { commanders: commanders_by_timezone, slots: { actions: '<button type="button">Edit ranks</button>' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Edit ranks' })).toBeVisible()
    },
}

export const IdleCommandersAreDimmed = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const idle = [...canvasElement.querySelectorAll('article.is-idle')]
        await expect(idle).toHaveLength(1)
        await expect(idle[0].textContent).toContain(FCS.ilsa.name)
        await expect(idle[0].textContent).toContain('0 fleets')
        await expect(idle[0].textContent).not.toContain('last ')
    },
}

export const SingleCommander = {
    args: { commanders: [commanders[0]] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('article')).toHaveLength(1)
        await expect(canvas.getByRole('heading', { level: 2 })).toHaveTextContent('Strategic FC1')
        await expect(canvas.getByText(FCS.keldar.name)).toBeVisible()
        await expect(canvas.getByText(FCS.keldar.corporation_name)).toBeVisible()
    },
}

export const AllUnranked = {
    args: { commanders: commanders.map((commander) => ({ ...commander, rank_name: null, rank_order: null })) },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const headings = within(canvasElement).getAllByRole('heading', { level: 2 })
        await expect(headings).toHaveLength(1)
        await expect(headings[0]).toHaveTextContent('FC6')
    },
}

export const BusyRoster = {
    args: {
        commanders: Array.from({ length: 24 }, (_, index) => ({
            ...commanders[index % commanders.length],
            user_id: 100 + index,
            primary_character_id: 2112980000 + index,
            primary_character_name: `Commander ${index + 1}`,
            fleets_total: 60 - index,
        })),
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelectorAll('article')).toHaveLength(24)
        await expect(canvasElement.querySelectorAll('section').length).toBeGreaterThanOrEqual(3)
    },
}

export const LongName = {
    args: { commanders: [commanders[5]] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText(FCS.long_one.name)).toBeVisible()
    },
}

export const MissingPortraitAndCorp = {
    args: {
        commanders: [{ ...commanders[4], primary_character_id: null, primary_character_name: null, corporation_name: null }],
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('.fleet-commanders__no-portrait')).not.toBeNull()
        await expect(canvasElement.querySelector('img')).toBeNull()
        await expect(within(canvasElement).getByText('—')).toBeVisible()
    },
}

export const Empty = {
    args: { commanders: [] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText('No fleet commanders yet.')).toBeVisible()
        await expect(canvasElement.querySelector('article')).toBeNull()
    },
}
