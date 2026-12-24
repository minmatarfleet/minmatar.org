import { describe, expect, it, vi } from 'vitest'
import {
	apply_monitoring_user,
	before_send,
	is_crawler,
	monitoring_user_id,
} from '@helpers/sentry_client'

const CHROME = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

function error_from(...filenames: string[]) {
	return { exception: { values: [{ stacktrace: { frames: filenames.map((filename) => ({ filename })) } }] } }
}

function doc_with(html: string) {
	const doc = document.implementation.createHTMLDocument('')
	doc.head.innerHTML = html
	return doc
}

describe('before_send', () => {
	it('keeps errors thrown by the website', () => {
		const event = error_from('https://my.minmatar.org/_astro/page.js')
		expect(before_send(event, CHROME)).toBe(event)
	})

	it('keeps errors without a stack trace', () => {
		const event = { message: 'Unhandled promise rejection: undefined' }
		expect(before_send(event, CHROME)).toBe(event)
	})

	it('keeps our error when an extension called into our code', () => {
		const event = error_from('chrome-extension://abc/inject.js', 'https://my.minmatar.org/_astro/page.js')
		expect(before_send(event, CHROME)).toBe(event)
	})

	it('drops errors thrown by an extension', () => {
		for (const filename of [
			'chrome-extension://abc/content.js',
			'moz-extension://abc/content.js',
			'safari-web-extension://abc/content.js',
			'webkit-masked-url://hidden/',
		])
			expect(before_send(error_from('https://my.minmatar.org/_astro/page.js', filename), CHROME), filename).toBeNull()
	})

	it('drops crawler events, from the event or the browser', () => {
		const event = error_from('https://my.minmatar.org/_astro/page.js')
		expect(before_send(event, 'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)')).toBeNull()
		expect(before_send({ ...event, request: { headers: { 'User-Agent': 'Mozilla/5.0 HeadlessChrome/120.0' } } }, CHROME)).toBeNull()
	})
})

describe('headless browser', () => {
	it('drops an event with the headless browser\'s own script in its stack', () => {
		expect(before_send(error_from('<obscura:bootstrap>', 'https://my.minmatar.org/_astro/page.js'), CHROME)).toBeNull()
		expect(before_send(error_from('https://my.minmatar.org/_astro/page.js', '<obscura:bootstrap>'), CHROME)).toBeNull()
	})

	it('keeps errors with other unnamed frames', () => {
		const event = error_from('<anonymous>', 'https://my.minmatar.org/_astro/page.js')
		expect(before_send(event, CHROME)).toBe(event)
	})
})

describe('is_crawler', () => {
	it('knows crawlers from people', () => {
		expect(is_crawler('Mozilla/5.0 (compatible; bingbot/2.0)')).toBe(true)
		expect(is_crawler('facebookexternalhit/1.1')).toBe(true)
		expect(is_crawler(CHROME)).toBe(false)
		expect(is_crawler('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148')).toBe(false)
		expect(is_crawler(undefined)).toBe(false)
	})
})

describe('searches on the Assets pages', () => {
	it('leave the address and the trail of requests', () => {
		const event = before_send({
			request: { url: 'https://my.minmatar.org/assets/alliance/?by=ship&find=Mira+Tash&reason=never_used' },
			breadcrumbs: [
				{ data: { url: '/partials/assets_groups_component/?tab=alliance&find=Hek', status_code: 200 } },
				{ data: { to: '/ships/?find=drake' } },
				{},
			],
		}, CHROME)
		expect(event?.request?.url).toBe('https://my.minmatar.org/assets/alliance/?by=ship&find=[redacted]&reason=never_used')
		expect(event?.breadcrumbs?.map(({ data }) => data)).toEqual([
			{ url: '/partials/assets_groups_component/?tab=alliance&find=[redacted]', status_code: 200 },
			{ to: '/ships/?find=drake' },
			undefined,
		])
	})
})

describe('monitoring user', () => {
	it('reads the site user id from the meta tag', () => {
		expect(monitoring_user_id(doc_with('<meta name="monitoring-user-id" content="42">'))).toBe('42')
		expect(monitoring_user_id(doc_with(''))).toBeNull()
		expect(monitoring_user_id(doc_with('<meta name="monitoring-user-id" content="Some Pilot">'))).toBeNull()
	})

	it('sets only the id, and clears it when signed out', () => {
		const sentry = { setUser: vi.fn() }
		apply_monitoring_user(sentry, doc_with('<meta name="monitoring-user-id" content="42">'))
		apply_monitoring_user(sentry, doc_with(''))
		expect(sentry.setUser.mock.calls).toEqual([[{ id: '42' }], [null]])
	})
})
