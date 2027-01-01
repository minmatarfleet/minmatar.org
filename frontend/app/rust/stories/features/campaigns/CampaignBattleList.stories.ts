import { expect, userEvent, waitFor, within } from 'storybook/test'
import CampaignBattleList from '@components/blocks/CampaignBattleList.astro'
import { battle_sections } from '@helpers/campaign_battles'
import { battle_days, battle_major, battle_near, battles_redesign, ensure_edge_fade } from '../../../fixtures/features/campaigns'

ensure_edge_fade()

type Ctx = { canvasElement: HTMLElement }

const sections = battle_sections(battles_redesign, battle_days)

export default {
    title: 'Features/Campaigns/CampaignBattleList',
    component: CampaignBattleList,
    parameters: {
        docs: {
            description: {
                component: [
                    "The list on the campaign Battles tab (`/campaigns/<slug>/#battles`), grouped by EVE day: each day is a panel with its battles and ISK we destroyed, a column header (EVE time, System, Sides, ISK we destroyed, Report), a line for the third parties' battles that day (Show loads them in place), then a row per battle. The row has the time, the system with “+N” more (their names on hover; it opens a row per system), NPSI and MAJOR beside it, the blue and red pilots bar, the battle's tags and our logos, ISK we destroyed with a bar (its tooltip: everything lost there) and “View ›”, the battle's /brs report, made from its systems and time on first open with sides named from the campaign's parties.",
                    'Scenarios: the Default view over three days, the Compact view, a third party fighting next to our battle, and the next page loading on reveal.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        sections: { control: 'object', description: 'From `battle_sections(battles, stats.days)`.' },
        view: { control: 'inline-radio', options: ['default', 'compact', 'advanced'], description: 'Compact is one line a battle.' },
        largest_isk: { control: 'number', description: "ISK we destroyed in the largest battle: the bars' full width." },
        third_party_url: { control: 'text', description: "Loads one day's third parties' battles; no Show line without it." },
        next_url: { control: 'text', description: 'The next page; while set, a last row loads it on reveal.' },
        campaign_slug: { control: 'text', description: "The campaign, for each battle's report link." },
    },
    args: { campaign_slug: 'second-providence-war', sections, largest_isk: battle_major.isk_ours, third_party_url: '/partials/campaign_battles_component?slug=demo&tp=1' },
}

export const ByDay = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // A day of another year has its year instead of its weekday.
        await expect(canvas.getByRole('heading', { name: /^(Sun 13 Dec|13 Dec 2026)$/ })).toBeVisible()
        await expect(canvas.getByText('2 battles · 56.2B ISK')).toBeVisible()
        await expect(canvas.getByText('Major')).toBeVisible()
        // The pilots cell shows the bar alone on desktop; the header says Sides.
        await expect(canvas.getByRole('img', { name: '62 on our side, 167 on theirs' })).toBeVisible()
        await expect(canvas.getAllByText('ISK we destroyed').length).toBeGreaterThan(0)
        await expect(canvas.getByText('2 third-party battles nearby · 4.1B ISK · not counted')).toBeVisible()
        await expect(canvas.getByRole('heading', { name: /^(Fri 11 Dec|11 Dec 2026)$/ })).toBeVisible()
        await expect(canvas.getByText('None of ours')).toBeVisible()
    },
}

export const RowsLikeTheBoard = {
    play: async ({ canvasElement }: Ctx) => {
        // "229 pilots", with its space.
        const pilots = [...canvasElement.querySelectorAll('.campaign-battle-odds__pilots')].map((el) => el.textContent?.trim())
        await expect(pilots.length).toBeGreaterThan(0)
        for (const text of pilots) await expect(text).toMatch(/^[\d,]+ pilots$/)
        // Only battles across systems get a "+N" that opens them.
        const across = battles_redesign.filter((battle) => (battle.systems ?? []).length > 1).length
        await expect(canvasElement.querySelectorAll('button.campaign-battle__more')).toHaveLength(across)
        // Every day has its column header.
        await expect(canvasElement.querySelectorAll('.campaign-battle-cols').length).toBeGreaterThan(0)
    },
}

export const OpenSystems = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const toggle = canvas.getByRole('button', { name: 'Show the systems of the battle in KBP7-G' })
        await expect(toggle).toHaveAttribute('aria-expanded', 'false')
        await userEvent.click(toggle)
        // Alpine shows the systems on its next tick.
        await waitFor(() => expect(toggle).toHaveAttribute('aria-expanded', 'true'))
        await waitFor(() => expect(canvas.getByText('└ XHQ-7V')).toBeVisible())
    },
}

export const BattleReports = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // A battle with a report opens it; one without makes it on first open.
        const kbp = canvas.getAllByRole('link', { name: 'View the battle report for KBP7-G' }).map((link) => link.getAttribute('href'))
        await expect(kbp).toContain('/brs/k3x9q2/')
        await expect(canvas.getByRole('link', { name: 'View the battle report for Kamela' })).toHaveAttribute('href', '/campaigns/second-providence-war/battles/22/report/')
        // Mixed and unknown sides are the report's to tell apart.
        await expect(canvas.queryByText('Mixed sides')).toBeNull()
        await expect(canvas.queryByRole('button', { name: /Sides unknown/ })).toBeNull()
    },
}

export const Compact = {
    args: { view: 'compact' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByLabelText('62 on our side, 167 on theirs')).toBeVisible()
        await expect(canvas.queryByText('Mixed')).toBeNull()
    },
}

export const ThirdPartyNextToOurs = {
    args: { sections: [{ key: '2026-12-13', heading: false, summary: { battles: 0, isk_ours: 0, third_party_battles: 0, isk_third_party: 0 }, battles: [battle_near] }], third_party_url: '' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Not us')).toBeVisible()
        await expect(canvas.getByText(/next to our fight at 18:17/)).toBeVisible()
    },
}

export const MorePages = {
    args: { next_url: '/partials/campaign_battles_component?slug=demo&offset=25' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Loading older battles…')).toBeInTheDocument()
    },
}
