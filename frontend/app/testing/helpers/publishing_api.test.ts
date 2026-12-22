// @vitest-environment node
import { beforeEach, describe, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({
    api_request: vi.fn(async (..._args: unknown[]): Promise<unknown> => ({ id: 3, uploads: [] })),
}))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))
const user = vi.hoisted(() => ({ auth_token: 'token' as string | null }))
vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: user.auth_token }) }))

import {
    create_submission,
    decide_submission,
    get_my_submissions,
    get_publishing_setup,
    get_publishing_status,
    mark_uploaded,
    publishing_connect_url,
    save_publishing_channels,
    test_setup_step,
    get_stories,
    get_tiktok_creator,
    decide_story,
    get_schedule,
    get_out,
    unlink_platform,
} from '@helpers/api.minmatar.org/publishing'
import { POST } from '@/pages/api/media'

type Options = { token?: string, method?: string, body?: unknown }
const sent = () => client.api_request.mock.lastCall as unknown as [string, Options]

beforeEach(() => {
    client.api_request.mockReset()
    client.api_request.mockImplementation(async () => ({ id: 3, uploads: [] }))
    user.auth_token = 'token'
})

describe('publishing API helpers', () => {
    test('each helper calls its endpoint with the token and method', async () => {
        const calls: [() => Promise<unknown>, string, string | undefined, unknown?][] = [
            [() => get_publishing_status('token'), '/api/publishing/status', undefined],
            [() => create_submission('token', { kind: 'video' } as never), '/api/publishing/submissions', 'POST', { kind: 'video' }],
            [() => mark_uploaded('token', 4), '/api/publishing/submissions/4/uploaded', 'POST'],
            [() => get_my_submissions('token'), '/api/publishing/submissions/mine', undefined],
            [() => decide_submission('token', 5, 'discard', { note: 'Too dark' }), '/api/publishing/submissions/5/discard', 'POST', { note: 'Too dark' }],
            [() => get_publishing_setup('token'), '/api/publishing/setup', undefined],
            [() => test_setup_step('token', 'b2 storage'), '/api/publishing/setup/test/b2%20storage', 'POST'],
            [() => save_publishing_channels('token', '1', '2', '3'), '/api/publishing/setup/discord', 'PUT', { youtube_channel_id: '1', instagram_channel_id: '2', tiktok_channel_id: '3', news_channel_id: null }],
            [() => save_publishing_channels('token', '1', '2', '3', '4'), '/api/publishing/setup/discord', 'PUT', { youtube_channel_id: '1', instagram_channel_id: '2', tiktok_channel_id: '3', news_channel_id: '4' }],
            [() => get_stories('token'), '/api/publishing/stories', undefined],
            [() => get_tiktok_creator('token'), '/api/publishing/tiktok/creator', undefined],
            [() => decide_story('token', 7, 'send-back', { note: 'Shorter' }), '/api/publishing/stories/7/send-back', 'POST', { note: 'Shorter' }],
            [() => decide_story('token', 7, 'pull-back'), '/api/publishing/stories/7/pull-back', 'POST'],
            [() => get_schedule('token'), '/api/publishing/schedule', undefined],
            [() => get_schedule('token', '2026-12-14'), '/api/publishing/schedule?week=2026-12-14', undefined],
            [() => get_out('token'), '/api/publishing/out', undefined],
            [() => unlink_platform('token', 'instagram'), '/api/publishing/credentials/instagram', 'DELETE'],
            [() => unlink_platform('token', 'tiktok'), '/api/publishing/credentials/tiktok', 'DELETE'],
            [() => decide_submission('token', 6, 'posted', { url: 'https://www.tiktok.com/@a/video/1' }), '/api/publishing/submissions/6/posted', 'POST', { url: 'https://www.tiktok.com/@a/video/1' }],
        ]
        for (const [call, path, method, body] of calls) {
            await call()
            const [url, options] = sent()
            expect(url.endsWith(path)).toBe(true)
            expect(options.token).toBe('token')
            expect(options.method).toBe(method)
            expect(options.body).toEqual(body)
        }
    })

    test('a decision without a body sends none', async () => {
        await decide_submission('token', 5, 'make-public')
        expect('body' in sent()[1]).toBe(false)
    })

    test('the connect link carries the one-time code, escaped', () => {
        expect(publishing_connect_url('https://api', 'youtube', 'a b')).toBe('https://api/api/publishing/connect/youtube?code=a%20b')
        expect(publishing_connect_url('https://api', 'tiktok', 't')).toBe('https://api/api/publishing/connect/tiktok?code=t')
    })
})

describe('/api/media', () => {
    const call = (body: unknown, content_type = 'application/json') => POST({
        request: new Request('http://localhost/api/media', {
            method: 'POST',
            headers: { 'Content-Type': content_type },
            body: typeof body === 'string' ? body : JSON.stringify(body),
        }),
        cookies: {},
        locals: {},
    } as never) as Promise<Response>

    test('create starts the submission and answers 201 with its links', async () => {
        const response = await call({ action: 'create', submission: { kind: 'video' } })
        expect(response.status).toBe(201)
        expect(await response.json()).toEqual({ id: 3, uploads: [] })
        expect(sent()[0].endsWith('/api/publishing/submissions')).toBe(true)
    })

    test('uploaded starts the check for that id', async () => {
        client.api_request.mockImplementation(async () => ({ status: 'checking' }))
        const response = await call({ action: 'uploaded', id: 9 })
        expect(response.status).toBe(200)
        expect(sent()[0].endsWith('/submissions/9/uploaded')).toBe(true)
    })

    test('the API refusal passes through with its sentence and status', async () => {
        client.api_request.mockImplementation(async () => { throw new Error('Five a day.', { cause: 429 }) })
        const response = await call({ action: 'create', submission: { kind: 'video' } })
        expect(response.status).toBe(429)
        expect((await response.json()).detail).toBe('Five a day.')
    })

    test('a failure without a status is a 502', async () => {
        client.api_request.mockImplementation(async () => { throw new Error('down') })
        expect((await call({ action: 'uploaded', id: 9 })).status).toBe(502)
    })

    test('bad requests and signed-out visitors are refused before the API', async () => {
        expect((await call({ action: 'create' }, 'text/plain')).status).toBe(400)
        expect((await call('{not json')).status).toBe(400)
        expect((await call({ action: 'uploaded', id: -1 })).status).toBe(400)
        expect((await call({ action: 'delete' })).status).toBe(400)
        user.auth_token = null
        expect((await call({ action: 'create', submission: {} })).status).toBe(403)
        expect(client.api_request).not.toHaveBeenCalled()
    })
})
