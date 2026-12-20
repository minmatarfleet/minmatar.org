// @vitest-environment node
//
// /mcp/ explains the AI assistant (MCP) sign-in to everyone, signed in or
// not, and lists the tools each role gets. The tool names are the backend's
// (backend/agent_access/), so a renamed or removed tool fails here instead of
// staying on the page.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { readdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'

import Page from '@/pages/mcp/index.astro'

const AGENT_ACCESS = resolve(__dirname, '../../../../backend/agent_access')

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

function backend_tool_source() {
    return readdirSync(AGENT_ACCESS)
        .filter((name) => name.endsWith('.py'))
        .map((name) => readFileSync(resolve(AGENT_ACCESS, name), 'utf8'))
        .join('\n')
}

describe('/mcp/ page', () => {
    test('renders for a visitor who is not signed in', async () => {
        const { status, html } = await render_page()

        expect(status).toBe(200)
        expect(html).toContain('https://api.minmatar.org/api/agent/mcp')
        for (const client of ['Claude', 'Claude Code', 'ChatGPT', 'Gemini CLI']) {
            expect(html).toContain(`>${client}<`)
        }
        for (const persona of ['Member', 'Directors', 'Executors', 'Superusers']) {
            expect(html).toContain(persona)
        }
    })

    test('sends pilots to the AI assistants tab of their account', async () => {
        const { html } = await render_page()

        expect(html).toContain('href="/account/#assistants"')
    })

    test('every tool it lists exists in the backend', async () => {
        const { html } = await render_page()
        const listed = [...html.matchAll(/<li[^>]*>\s*<span[^>]*class="mcp-tool__text[^"]*"[^>]*>[^<]*<\/span>\s*<code[^>]*>([a-z_]+)<\/code>/g)]
            .map((match) => match[1])
        const source = backend_tool_source()

        expect(new Set(listed).size).toBeGreaterThanOrEqual(20)
        for (const name of new Set(listed)) {
            expect(source, `${name} is not a tool in backend/agent_access`).toMatch(new RegExp(`["']${name}["']|def ${name}\\(`))
        }
    })
})
