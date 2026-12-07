import { describe, expect, it, vi } from 'vitest'

const init = vi.fn()
const setUser = vi.fn()

vi.mock('@sentry/astro', () => ({
	init,
	setUser,
	BrowserTracing: class {},
	Replay: class {},
}))

async function load() {
	await import('../../sentry.client.config.js')
	return init.mock.calls[0][0]
}

function ignored(options: { ignoreErrors: (string | RegExp)[] }, message: string): boolean {
	return options.ignoreErrors.some((pattern) =>
		typeof pattern === 'string' ? message.includes(pattern) : pattern.test(message),
	)
}

describe('sentry.client.config', () => {
	it('ignores view transitions Astro skips while the tab is hidden', async () => {
		const options = await load()
		expect(ignored(options, 'InvalidStateError: Skipped ViewTransition due to document being hidden')).toBe(true)
		expect(ignored(options, 'TypeError: Cannot read properties of null')).toBe(false)
	})

	it('sends envelopes through our own tunnel', async () => {
		expect((await load()).tunnel).toBe('/api/relay')
	})

	it('keeps our errors and drops extension errors in beforeSend', async () => {
		const { beforeSend } = await load()
		const ours = { exception: { values: [{ stacktrace: { frames: [{ filename: 'https://my.minmatar.org/_astro/page.js' }] } }] } }
		const extension = { exception: { values: [{ stacktrace: { frames: [{ filename: 'chrome-extension://abc/content.js' }] } }] } }
		expect(beforeSend(ours)).toBe(ours)
		expect(beforeSend(extension)).toBeNull()
	})

	it('reports signed-out visitors without a user', async () => {
		await load()
		expect(setUser).toHaveBeenCalledWith(null)
	})
})
