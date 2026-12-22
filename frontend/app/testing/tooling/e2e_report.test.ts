import { describe, expect, it } from 'vitest'

import { closest_names, collapse, refused_hint } from '../e2e/report.mjs'

describe('collapse', () => {
	it('prints lines that differ only in numbers once, with a count', () => {
		const problems = [
			'member /fleets/ @desktop: console error: WebSocket connection to ws://127.0.0.1:4390/ws/1 failed',
			'member /fleets/ @desktop: console error: WebSocket connection to ws://127.0.0.1:4390/ws/2 failed',
			'member /fleets/ @desktop: HTTP 500 from /partials/x',
			'member /fleets/ @desktop: console error: WebSocket connection to ws://127.0.0.1:4390/ws/3 failed',
		]
		expect(collapse(problems)).toEqual([
			'member /fleets/ @desktop: console error: WebSocket connection to ws://127.0.0.1:4390/ws/1 failed (×3)',
			'member /fleets/ @desktop: HTTP 500 from /partials/x',
		])
	})

	it('leaves different problems alone', () => {
		expect(collapse(['a: HTTP 403', 'b: uncaught TypeError: x'])).toEqual(['a: HTTP 403', 'b: uncaught TypeError: x'])
	})
})

describe('closest_names', () => {
	const names = [
		'frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET /fleets/upcoming/ as member',
		'frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET /fleets/upcoming/ as member @390px',
		'frontend/app/testing/e2e/specs/tribes.e2e.mjs > chief filters the roster by timezone',
		'frontend/app/testing/e2e/specs/tribes.e2e.mjs > member opens the tribe page',
	]

	it('puts names containing a partial pattern first', () => {
		expect(closest_names('roster by timezone', names)[0]).toBe(names[2])
	})

	it('falls back to shared words', () => {
		expect(closest_names('member upcoming fleets', names).slice(0, 2)).toEqual([names[0], names[1]])
	})

	it('suggests nothing when no word is shared', () => {
		expect(closest_names('zzz', names)).toEqual([])
	})
})

describe('refused_hint', () => {
	it('points at the personas file', () => {
		expect(refused_hint('member', '/tmp/e2e/personas.json')).toContain('/tmp/e2e/personas.json')
		expect(refused_hint('member', '/tmp/e2e/personas.json')).toContain('member lacks the gate')
	})

	it('says nothing without the file', () => {
		expect(refused_hint('member', undefined)).toBe('')
	})
})
