import { afterEach, describe, expect, it, vi } from 'vitest'

import { get_mining_month, put_mining_goal } from '@helpers/api.minmatar.org/tribes'
import { goal_section } from '@helpers/fetching/tribe_group_goal_section'

const respond = (status: number, body: unknown) =>
    new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const calls: { url: string, method: string, body: string }[] = []
const stub = (...responses: Response[]) => {
    calls.length = 0
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
        calls.push({ url: String(url), method: init.method ?? 'GET', body: String(init.body ?? '') })
        return responses.shift()!
    }))
}
const post = (goal: string) => new Request('http://site/partial', {
    method: 'POST',
    body: new URLSearchParams({ goal }),
})
const t = (key: string) => key
const goals = { goals: [{ month: '2026-12' }] }

afterEach(() => vi.unstubAllGlobals())

describe('mining API', () => {
    it('asks for the month chosen', async () => {
        stub(respond(200, { month: '2026-11' }))
        await get_mining_month(2, 6, '2026-11')
        expect(calls[0].url).toMatch(/\/2\/groups\/6\/mining-month\?month=2026-11$/)
    })

    it('returns the reason a goal was refused', async () => {
        stub(respond(400, { detail: 'Not that month.' }))
        expect(await put_mining_goal('token', 6, '2020-01', 5)).toBe('Not that month.')
    })
})

describe('Monthly goal section', () => {
    it('loads the goals', async () => {
        stub(respond(200, goals))
        const section = await goal_section('token', 6, new Request('http://site/partial'), new URLSearchParams(), t)
        expect(section.data).toEqual(goals)
    })

    it('saves the typed millions as m³', async () => {
        stub(respond(200, {}), respond(200, goals))
        const section = await goal_section('token', 6, post('225'), new URLSearchParams({ month: '2027-01' }), t)
        expect(calls[0].method).toBe('PUT')
        expect(JSON.parse(calls[0].body)).toEqual({ month: '2027-01', m3: 225_000_000 })
        expect(section.status?.kind).toBe('success')
    })

    it('does not send a goal that is not a number', async () => {
        stub(respond(200, goals))
        const section = await goal_section('token', 6, post('0'), new URLSearchParams({ month: '2027-01' }), t)
        expect(calls.map((call) => call.method)).toEqual(['GET'])
        expect(section.status).toEqual({ kind: 'error', message: 'tribes.settings.goal.invalid' })
    })

    it('refuses a save without a month', async () => {
        stub()
        const section = await goal_section('token', 6, post('1'), new URLSearchParams(), t)
        expect(section.bad_request).toBe(true)
    })
})
