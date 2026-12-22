// Every page carries the report-only Content-Security-Policy, and a normal
// page load raises no report (a would-be violation shows as a console error,
// which the harness fails the test on).

import assert from 'node:assert/strict'

import { test } from '../harness.mjs'

test('pages send the report-only Content-Security-Policy', async ({ visit }) => {
    const { response } = await visit('member', '/fleets/upcoming/', { expect_status: 200 })
    const policy = response.headers()['content-security-policy-report-only'] ?? ''
    assert.match(policy, /default-src 'self'/)
    assert.match(policy, /report-uri \/api\/csp-report/)
}, { read_only: true })
