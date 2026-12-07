import { afterEach, describe, expect, it, vi } from 'vitest'
import {
	MAX_ENVELOPE_BYTES,
	envelope_url,
	parse_dsn,
	relay_envelope,
} from '@helpers/sentry_tunnel'

const DSN = 'https://abc123@o4500.ingest.us.sentry.io/4507'

function envelope(dsn: unknown, items = '{"type":"event"}\n{"message":"boom"}\n') {
	return `${JSON.stringify({ event_id: '0'.repeat(32), dsn })}\n${items}`
}

function post(body: BodyInit, headers: Record<string, string> = {}) {
	return new Request('https://my.minmatar.org/api/relay', { method: 'POST', body, headers })
}

afterEach(() => {
	vi.restoreAllMocks()
})

describe('parse_dsn', () => {
	it('reads key, host and project, with or without a path prefix', () => {
		expect(parse_dsn(DSN)).toEqual({
			protocol: 'https:', host: 'o4500.ingest.us.sentry.io', path: '', project_id: '4507', public_key: 'abc123',
		})
		expect(envelope_url(parse_dsn('https://k@sentry.example.com/prefix/12')!)).toBe('https://sentry.example.com/prefix/api/12/envelope/')
	})

	it('rejects values that are not DSNs', () => {
		for (const value of ['', 'DUMMY-VALUE', 'x', 'https://o1.ingest.sentry.io/1', 'https://k@host/abc', 'ftp://k@host/1', undefined, 42]) {
			expect(parse_dsn(value)).toBeNull()
		}
	})
})

describe('relay_envelope', () => {
	it('forwards an envelope for our DSN to its envelope endpoint, without visitor headers', async () => {
		const fetch = vi.fn(async () => new Response('{"id":"1"}', {
			status: 200,
			headers: { 'Content-Type': 'application/json', 'X-Sentry-Rate-Limits': '60:error:org', 'Set-Cookie': 'x=1' },
		}))
		const body = envelope(DSN)
		const response = await relay_envelope(post(body, { Cookie: 'auth_token=secret', 'X-Forwarded-For': '203.0.113.9' }), DSN, fetch)

		expect(response.status).toBe(200)
		expect(response.headers.get('X-Sentry-Rate-Limits')).toBe('60:error:org')
		expect(response.headers.get('Set-Cookie')).toBeNull()
		expect(await response.text()).toBe('{"id":"1"}')

		const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
		expect(url).toBe('https://o4500.ingest.us.sentry.io/api/4507/envelope/')
		expect(new TextDecoder().decode(init.body as ArrayBuffer)).toBe(body)
		expect(init.headers).toEqual({ 'Content-Type': 'application/x-sentry-envelope' })
	})

	it('passes the Sentry rate limit through', async () => {
		const fetch = vi.fn(async () => new Response('', { status: 429, headers: { 'Retry-After': '60' } }))
		const response = await relay_envelope(post(envelope(DSN)), DSN, fetch)
		expect(response.status).toBe(429)
		expect(response.headers.get('Retry-After')).toBe('60')
	})

	it('refuses an envelope for another host, project, key or scheme', async () => {
		const foreign = [
			'https://abc123@evil.example.com/4507',
			'https://abc123@o4500.ingest.us.sentry.io/9999',
			'https://other@o4500.ingest.us.sentry.io/4507',
			'http://abc123@o4500.ingest.us.sentry.io/4507',
		]
		const fetch = vi.fn()
		for (const dsn of foreign) {
			const response = await relay_envelope(post(envelope(dsn)), DSN, fetch)
			expect(response.status, dsn).toBe(403)
		}
		expect(fetch).not.toHaveBeenCalled()
	})

	it('refuses an envelope without a readable DSN', async () => {
		const fetch = vi.fn()
		expect((await relay_envelope(post('not json\n{}'), DSN, fetch)).status).toBe(400)
		expect((await relay_envelope(post(envelope(undefined)), DSN, fetch)).status).toBe(400)
		expect(fetch).not.toHaveBeenCalled()
	})

	it('refuses bodies over the size limit, declared or streamed', async () => {
		const fetch = vi.fn()
		const big = envelope(DSN, `{"type":"event"}\n${'x'.repeat(MAX_ENVELOPE_BYTES)}\n`)
		expect((await relay_envelope(post(big), DSN, fetch)).status).toBe(413)

		const stream = new ReadableStream({
			start(controller) {
				controller.enqueue(new TextEncoder().encode(envelope(DSN)))
				controller.enqueue(new Uint8Array(MAX_ENVELOPE_BYTES))
				controller.close()
			},
		})
		const request = new Request('https://my.minmatar.org/api/relay', { method: 'POST', body: stream, duplex: 'half' } as RequestInit)
		expect((await relay_envelope(request, DSN, fetch)).status).toBe(413)
		expect(fetch).not.toHaveBeenCalled()
	})

	it('is 404 when Sentry is not configured', async () => {
		const fetch = vi.fn()
		for (const configured of [undefined, '', 'DUMMY-VALUE']) {
			expect((await relay_envelope(post(envelope(DSN)), configured, fetch)).status).toBe(404)
		}
		expect(fetch).not.toHaveBeenCalled()
	})

	it('is 502 when Sentry cannot be reached', async () => {
		vi.spyOn(console, 'error').mockImplementation(() => {})
		const fetch = vi.fn(async () => { throw new TypeError('fetch failed') })
		expect((await relay_envelope(post(envelope(DSN)), DSN, fetch)).status).toBe(502)
	})
})
