// @vitest-environment node
//
// /mcp/ explains the AI assistant (MCP) sign-in to everyone, signed in or
// not, and lists the tools each role gets. The tools and their gates come from
// testing/contracts/agent_pilot_tools.json, which a backend test writes from
// backend/agent_access/pilot.py (agent_access.tests.test_pilot_tools_contract),
// so a renamed, removed or regated tool fails here instead of staying on the page.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'

import Page from '@/pages/mcp/index.astro'
import { ADMIN_GROUPS, GROUP_TOOLS, PERSONA_GROUPS, type McpPersona } from '@/data/mcp/tools'
import contract from '../contracts/agent_pilot_tools.json'

const TOOLS = contract.tools as Record<string, { gate: string, admin: boolean, area: string, changes: boolean }>

// The gates every member passes once the areas are switched on. Every alliance
// pilot may schedule a fleet (fleets.create).
const MEMBER = ['everyone', 'mcp_member', 'doctrine_browser', 'intel_viewer', 'affiliations_viewer', 'timer_adder', 'structure_viewer', 'intel_sharer', 'fleet_scheduler', 'fleet_commander', 'campaign_pilot', 'gang_starter', 'class_pilot', 'post_writer']

// The gates each role passes (backend/agent_access/pilot.py, "Gates").
const PASSES: Record<McpPersona, string[]> = {
    member: MEMBER,
    chief: [...MEMBER, 'team_leader', 'group_chief'],
    people: [...MEMBER, 'structure_manager'],
    recruiter: [...MEMBER, 'application_reviewer'],
    director: [...MEMBER, 'application_reviewer', 'trial_promoter', 'team_leader', 'corporation_leader'],
    executor: [...MEMBER, 'corporation_ceo', 'team_leader', 'alliance_executor', 'trial_promoter'],
    proposer: [...MEMBER, 'team_leader', 'doctrine_reader', 'doctrine_proposer', 'skillset_manager'],
    readiness: [...MEMBER, 'team_leader', 'group_chief', 'doctrine_reader', 'readiness_chief'],
    diplomat: [...MEMBER, 'affiliations_editor', 'affiliations_filler'],
    recon: [...MEMBER, 'affiliations_filler', 'scouting_pilot', 'intel_record_keeper', 'timer_corrector'],
    campaign: [...MEMBER, 'campaign_manager'],
    pricing: [...MEMBER, 'freight_manager', 'srp_amounts_manager', 'place_manager', 'buyback_manager', 'lp_price_manager', 'settings_manager'],
    supply: [...MEMBER, 'order_manager', 'order_placer', 'order_canceller'],
    market: [...MEMBER, 'market_manager', 'order_placer', 'order_canceller', 'settings_manager'],
    thinkspeak: [...MEMBER, 'learning_manager', 'tag_manager', 'creator_moderator', 'settings_manager'],
    superuser: [...MEMBER, 'superuser', 'application_reviewer', 'trial_promoter', 'corporation_ceo', 'recruitment_scout', 'structure_manager', 'tribe_configurer', 'scouting_pilot', 'intel_record_keeper', 'timer_corrector', 'campaign_manager', 'place_manager', 'buyback_manager', 'lp_price_manager', 'order_manager', 'order_placer', 'order_canceller', 'affiliations_editor', 'affiliations_filler', 'freight_manager', 'srp_amounts_manager', 'market_manager', 'feed_manager', 'team_leader', 'group_chief', 'survey_manager', 'survey_runner', 'settings_manager', 'learning_manager', 'tag_manager', 'creator_moderator', 'help_topic_manager', 'task_rule_manager', 'esi_health_manager', 'corporation_leader', 'alliance_executor', 'doctrine_reader', 'doctrine_proposer', 'readiness_chief', 'skillset_manager', 'admin_only'],
}

beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render_page() {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request('http://localhost/mcp/'),
    })
    return { status: response.status, html: await response.text() }
}

describe('/mcp/ page', () => {
    test('renders for a visitor who is not signed in', async () => {
        const { status, html } = await render_page()

        expect(status).toBe(200)
        expect(html).toContain('https://api.minmatar.org/api/agent/mcp')
        for (const client of ['Claude', 'Claude Code', 'ChatGPT', 'Gemini CLI']) {
            expect(html).toContain(`>${client}<`)
        }
        for (const persona of ['Members', 'Tribe chiefs', 'People Team', 'Recruiters', 'Directors', 'Executors', 'Readiness members', 'Readiness chief', 'FCs and Diplomats', 'FCs and Recon', 'Price managers', 'Supply chiefs', 'Thinkspeak', 'Superusers']) {
            expect(html).toMatch(new RegExp(`>\\s*${persona}\\s*<`))
        }
    })

    test('sends pilots to the AI assistants tab of their account', async () => {
        const { html } = await render_page()

        expect(html).toContain('href="/account/?section=assistants#settings"')
    })

    test('every tool it lists is a pilot MCP tool', () => {
        for (const [group, names] of Object.entries(GROUP_TOOLS)) {
            for (const name of names) {
                expect(TOOLS[name], `${group}: ${name} is not a pilot MCP tool`).toBeDefined()
                expect(TOOLS[name].admin, `${group}: ${name}`).toBe(ADMIN_GROUPS.includes(group as keyof typeof GROUP_TOOLS))
            }
        }
    })

    test('every tool a pilot can get is on the page', () => {
        const listed = new Set<string>(Object.values(GROUP_TOOLS).flat())
        const missing = Object.keys(TOOLS).filter((name) => !TOOLS[name].admin && !listed.has(name))

        expect(missing).toEqual([])
    })

    test('says that areas open one at a time', async () => {
        const { html } = await render_page()

        expect(html).toContain('Areas open one at a time')
    })

    test('each role is offered only tools its gates let it use', () => {
        for (const [persona, groups] of Object.entries(PERSONA_GROUPS) as [McpPersona, readonly (keyof typeof GROUP_TOOLS)[]][]) {
            for (const group of groups) {
                for (const name of GROUP_TOOLS[group]) {
                    expect(PASSES[persona], `${persona} is shown ${name}`).toContain(TOOLS[name].gate)
                }
            }
        }
    })

    test('the page renders the tools it lists', async () => {
        const { html } = await render_page()

        for (const name of Object.values(GROUP_TOOLS).flat()) {
            expect(html).toContain(`>${name}</code>`)
        }
        // Each with its line of what it does.
        expect(html).not.toMatch(/mcp-tool__text"[^>]*>\s*<\/span>/)
    })
})
