import { describe, expect, it, vi } from 'vitest'

const init = vi.fn()

vi.mock('@sentry/astro', () => ({
	init,
	BrowserTracing: class {},
	Replay: class {},
}))

function ignored(message: string): boolean {
	const patterns: (string | RegExp)[] = init.mock.calls[0][0].ignoreErrors
	return patterns.some((pattern) =>
		typeof pattern === 'string' ? message.includes(pattern) : pattern.test(message),
	)
}

describe('sentry.client.config', () => {
	it('ignores view transitions Astro skips while the tab is hidden', async () => {
		await import('../../sentry.client.config.js')
		expect(ignored('InvalidStateError: Skipped ViewTransition due to document being hidden')).toBe(true)
		expect(ignored('TypeError: Cannot read properties of null')).toBe(false)
	})
})
