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

const TOOLS = contract.tools as Record<string, { gate: string, admin: boolean }>

// The gates each role passes (backend/agent_access/pilot.py, "Gates").
const PASSES: Record<McpPersona, string[]> = {
    member: ['everyone', 'mcp_member'],
    director: ['everyone', 'mcp_member', 'corporation_leader', 'leader_or_executor'],
    executor: ['everyone', 'mcp_member', 'alliance_executor', 'leader_or_executor'],
    proposer: ['everyone', 'mcp_member', 'doctrine_reader', 'doctrine_proposer'],
    readiness: ['everyone', 'mcp_member', 'doctrine_reader', 'readiness_chief'],
    superuser: ['everyone', 'mcp_member', 'corporation_leader', 'alliance_executor', 'leader_or_executor', 'doctrine_reader', 'doctrine_proposer', 'readiness_chief', 'admin_only'],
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
            expect(html).toMatch(new RegExp(`>\\s*${client}\\s*<`))
        }
        for (const persona of ['Members', 'Directors', 'Executors', 'Readiness members', 'Readiness chief', 'Superusers']) {
            expect(html).toMatch(new RegExp(`>\\s*${persona}\\s*<`))
        }
    })

    test('sends pilots to the AI assistants tab of their account', async () => {
        const { html } = await render_page()

        expect(html).toContain('href="/account/#assistants"')
    })

    test('every tool it lists is a pilot MCP tool', () => {
        for (const [group, names] of Object.entries(GROUP_TOOLS)) {
            for (const name of names) {
                expect(TOOLS[name], `${group}: ${name} is not a pilot MCP tool`).toBeDefined()
                expect(TOOLS[name].admin, `${group}: ${name}`).toBe(ADMIN_GROUPS.includes(group as keyof typeof GROUP_TOOLS))
            }
        }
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
    })
})
