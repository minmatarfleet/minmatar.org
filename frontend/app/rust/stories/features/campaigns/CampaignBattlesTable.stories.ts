import { expect, within } from 'storybook/test'
import CampaignBattlesTable from '@components/blocks/CampaignBattlesTable.astro'
import { battle_report, battle_third_party, battles_kills, battles_typical, battles_with_npsi, ensure_edge_fade } from '../../../fixtures/features/campaigns'

ensure_edge_fade()

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignBattlesTable',
    component: CampaignBattlesTable,
    parameters: {
        docs: {
            description: {
                component: [
                    "The Activity tab of `/campaigns/<slug>/` (panel `#battles`): one row per system of each battle (or, with `kind=\"kills\"`, each of our smaller fights), newest battle first, with the EVE time the fighting there started, our alliances on its mails (logos, names on hover), the ISK destroyed there and its own br.evetools link. Battles come from the killfeed and from reports coordinators add; a battle's first row carries its report link and Remove, and a report still waiting says what it needs under its name. An NPSI battle shows a purple NPSI tag before our logos (beside the system name on phones); a third party's fight says it doesn't count under its system, with its logos dimmed and its ISK muted. `next_url` ends the table with a loading row that fetches the next page when it scrolls into view.",
                    'Scenarios: a typical list with a report over two systems and a report that could not be read, the same list for a coordinator who may remove reports (Remove asks in the confirm dialog first), NPSI and third-party battles, the Kills filter, a list with more pages, and an empty list of each kind.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        battles: { control: 'object', description: 'From `/api/campaigns/<slug>/battles`.' },
        partial_url: { control: 'text', description: "The partial a report's Remove posts to; no Remove without it." },
        target: { control: 'text', description: 'What the partial re-renders.' },
        kind: { control: 'inline-radio', options: ['battle', 'kills'], description: 'Battles or Kills: the empty text, label and loading row follow it.' },
        next_url: { control: 'text', description: 'The next page; while set, a last row loads it on reveal.' },
    },
    args: { battles: battles_typical },
}

export const Typical = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const rows = battles_typical.reduce((count, battle) => count + Math.max(1, battle.systems.length), 0)
        await expect(canvas.getAllByRole('row')).toHaveLength(rows + 1)
        await expect(canvas.getByRole('link', { name: 'br.evetools for XHQ-7V' })).toHaveAttribute('href', battle_report.systems[1].brtools_url)
        await expect(canvas.getAllByRole('link', { name: 'Battle report' })).toHaveLength(2)
        await expect(canvas.getByText(/Couldn't read this report/)).toBeVisible()
    },
}

export const Removable = {
    args: { partial_url: '/partials/campaign_battles_component?slug=war', target: '#campaign-battles' },
    play: async ({ canvasElement }: Ctx) => {
        const removable = battles_typical.filter((battle) => battle.can_remove).length
        const buttons = within(canvasElement).getAllByRole('button', { name: 'Remove' })
        await expect(buttons).toHaveLength(removable)
        await expect(buttons[0].getAttribute('x-on:click.prevent')).toMatch(/op=remove_report/)
    },
}

export const Empty = {
    args: { battles: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No battles yet.')).toBeVisible()
    },
}

export const NpsiAndThirdParty = {
    name: 'NPSI and third-party battles',
    args: { battles: battles_with_npsi },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const tags = canvas.getAllByTitle('Our side was mostly pilots outside our alliances')
        await expect(tags[0]).toHaveTextContent('NPSI')
        await expect(canvas.getAllByRole('list', { name: 'Groups' }).length).toBeGreaterThanOrEqual(battles_with_npsi.length)
        await expect(canvas.getByText('Third-party fight · does not apply to totals')).toBeVisible()
        const third_party_row = canvas.getByText(battle_third_party.systems[0].solar_system_name).closest('[role="row"]')
        await expect(third_party_row).toHaveClass(/campaign-battles-row--third-party/)
    },
}

export const Kills = {
    args: { battles: battles_kills, kind: 'kills' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('table', { name: 'Kills' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'br.evetools for Kamela' })).toHaveAttribute('href', battles_kills[0].brtools_url)
    },
}

export const MorePages = {
    name: 'More pages (endless scrolling)',
    args: { battles: battles_with_npsi, next_url: '/partials/campaign_battles_component?slug=war&kind=battle&offset=25' },
    play: async ({ canvasElement }: Ctx) => {
        const status = within(canvasElement).getByRole('status')
        await expect(status).toHaveTextContent('Loading older battles…')
        await expect(status.closest('[hx-get]')).toHaveAttribute('hx-trigger', 'intersect once')
    },
}

export const EmptyKills = {
    name: 'Empty (Kills)',
    args: { battles: [], kind: 'kills' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No kills yet.')).toBeVisible()
    },
}
