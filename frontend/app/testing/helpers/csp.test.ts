import { describe, expect, it } from 'vitest'
import { add_csp, content_security_policy, CSP_HEADER, new_report_logger, summarise_report } from '@helpers/csp'
import { POST } from '../../src/pages/api/csp-report'

const API = 'https://api.minmatar.org'

describe('content security policy', () => {
    it('is report-only and reports to the site', () => {
        expect(CSP_HEADER).toBe('Content-Security-Policy-Report-Only')
        expect(content_security_policy(API)).toContain('report-uri /api/csp-report')
    })

    it('limits framing, plugins and the base URL', () => {
        const policy = content_security_policy(API)
        expect(policy).toContain("frame-ancestors 'self'")
        expect(policy).toContain("object-src 'none'")
        expect(policy).toContain("base-uri 'self'")
    })

    it('lets pages call the API and nothing it does not name', () => {
        const connect = content_security_policy(API).split('; ').find((d) => d.startsWith('connect-src'))!
        expect(connect).toContain(API)
        expect(connect.split(' ')).not.toContain('https:')
        expect(connect).not.toContain('*.minmatar.org')
    })

    it('adds the header to pages only', () => {
        const page = add_csp(new Response('<p>', { headers: { 'content-type': 'text/html' } }), API)
        expect(page.headers.get(CSP_HEADER)).toContain("default-src 'self'")
        const json = add_csp(new Response('{}', { headers: { 'content-type': 'application/json' } }), API)
        expect(json.headers.has(CSP_HEADER)).toBe(false)
    })

    it('keeps a broken API URL out of the policy', () => {
        expect(content_security_policy('not a url')).toContain("connect-src 'self' https://us.i.posthog.com")
    })
})

describe('CSP reports', () => {
    const report = {
        'csp-report': {
            'document-uri': 'https://my.minmatar.org/fleets/?token=abc',
            'effective-directive': 'script-src-elem',
            'blocked-uri': 'https://evil.example/x.js?q=1',
        },
    }

    it('keeps only the directive and the addresses without their query', () => {
        expect(summarise_report(report)).toEqual({
            directive: 'script-src-elem',
            blocked: 'https://evil.example/x.js',
            page: 'https://my.minmatar.org/fleets/',
        })
    })

    it('reads the Reporting API format too', () => {
        expect(summarise_report([{ body: { effectiveDirective: 'img-src', blockedURL: 'inline', documentURL: 'https://my.minmatar.org/' } }]))
            .toEqual({ directive: 'img-src', blocked: 'inline', page: 'https://my.minmatar.org/' })
    })

    it('ignores what is not a report', () => {
        expect(summarise_report({})).toBeNull()
        expect(summarise_report('x')).toBeNull()
    })

    it('logs each kind of violation once an hour', () => {
        let now = 0
        const lines: string[] = []
        const log = new_report_logger(() => now, (line) => lines.push(line))
        const violation = summarise_report(report)!
        expect(log(violation)).toBe(true)
        expect(log(violation)).toBe(false)
        now = 61 * 60 * 1000
        expect(log(violation)).toBe(true)
        expect(lines).toHaveLength(2)
    })

    it('answers every post with 204, even junk', async () => {
        const response = await POST({ request: new Request('https://my.minmatar.org/api/csp-report', { method: 'POST', body: 'junk' }) } as any)
        expect(response.status).toBe(204)
    })
})
