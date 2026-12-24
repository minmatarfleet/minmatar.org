// @vitest-environment node
/**
 * The legal pages mark the document you are on in the Privacy / Terms switcher
 * and open with a table of contents that links to each numbered section (#3428).
 *
 * The terms keep the clauses that protect a volunteer-run hobby site, and the
 * sign-in notice asks for the terms as they are dated now.
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: '', user: null }),
}))

import Terms from '../../src/pages/legal/terms.astro'
import Privacy from '../../src/pages/legal/privacy.astro'
import { LOGIN_NOTICE_ACCEPTED_VALUE } from '../../src/helpers/login_notice'

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

async function render(page: Parameters<AstroContainer['renderToString']>[0], path: string): Promise<string> {
    const container = await AstroContainer.create()
    return container.renderToString(page, { request: new Request(`http://localhost${path}`) })
}

/** The text of one numbered section, tags removed. */
function section(html: string, heading: string): string {
    const start = html.indexOf(`>${heading}</h2>`)
    expect(start, `section "${heading}"`).toBeGreaterThan(-1)
    const rest = html.slice(start + heading.length + 6)
    const end = rest.indexOf('<h2')
    return (end === -1 ? rest : rest.slice(0, end)).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
}

test('terms page lists its sections and links each to its heading', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Terms, { request: new Request('http://localhost/legal/terms/') })

    expect(html).toMatch(/<a[^>]*href="\/legal\/terms\/"[^>]*aria-current="page"/)
    expect(html).toContain('aria-label="Contents"')
    expect(html).toMatch(/<a href="#section-1"[^>]*>1\. Who operates the Site<\/a>/)
    expect(html).toMatch(/<h2[^>]*id="section-1"[^>]*>1\. Who operates the Site<\/h2>/)
})

test('terms say the site is a free hobby run by volunteers, for adults', async () => {
    const html = await render(Terms, '/legal/terms/')

    expect(section(html, '1. Who operates the Site')).toMatch(/not a company or other registered legal entity/)
    expect(section(html, '1. Who operates the Site')).toMatch(/unpaid, in their free time, each in a personal capacity/)
    expect(section(html, '2. A free hobby project')).toMatch(/We charge no fees, subscriptions or paid features/)
    expect(section(html, '5. Eligibility')).toMatch(/at least 18 years old/)
})

test('terms say support through Patreon or the store is optional and buys nothing', async () => {
    const html = await render(Terms, '/legal/terms/')
    const hobby = section(html, '2. A free hobby project')

    expect(hobby).toMatch(/nothing on the Site depends on paying anyone/)
    expect(hobby).toMatch(/support the alliance through Patreon or by buying from our print-on-demand store/)
    expect(hobby).toMatch(/never Site access or features, ISK, items, reimbursement, in-game advantage/)
    expect(hobby).toMatch(/we do not give refunds ourselves/)
    expect(hobby).toMatch(/not official EVE Online merchandise/)
    expect(hobby).toMatch(/servers, software and AI subscriptions, tools, PLEX for alliance use/)
    expect(hobby).toMatch(/Nobody is paid to run the Site/)
    // The earlier wording said donations were only a possibility.
    expect(hobby).not.toMatch(/If we ever accept donations/)
})

test('terms limit liability for every volunteer and name the law and courts', async () => {
    const html = await render(Terms, '/legal/terms/')
    const liability = section(html, '16. Limitation of liability')
    const disputes = section(html, '18. Disputes and governing law')

    expect(liability).toMatch(/EVERY VOLUNTEER, OFFICER, DIRECTOR, FLEET COMMANDER/)
    // No liability first; a small cap only if a court won't accept none.
    expect(liability).toMatch(/NO LIABILITY TO YOU FOR DAMAGES OF ANY KIND/)
    expect(liability).toMatch(/IF A COURT DECIDES THAT SOME LIABILITY MUST REMAIN/)
    expect(liability).toMatch(/TEN U\.S\. DOLLARS \(USD \$10\)/)
    expect(liability).not.toMatch(/ONE HUNDRED/)
    expect(liability).toMatch(/Each FL33T Party may rely on sections 15 to 18/)
    expect(disputes).toMatch(/governed by the laws of the State of New York/)
    expect(disputes).toMatch(/state or federal courts located in the State of New York/)
    expect(disputes).toMatch(/give us 30 days to try to settle it/)
    expect(disputes).toMatch(/only on an individual basis/)
})

test('terms keep the notices CCP requires of third-party developers', async () => {
    const html = await render(Terms, '/legal/terms/')

    expect(section(html, '3. Not an official CCP service')).toMatch(/This material is used with limited permission of CCP Games\. No official affiliation or endorsement by CCP Games is stated or implied\./)
    // The agreement's name is a link, so the sentence is checked in two parts.
    expect(section(html, '3. Not an official CCP service')).toMatch(/This application has been created under the/)
    expect(html).toMatch(/href="https:\/\/developers\.eveonline\.com\/license-agreement"[^>]*>EVE Developer License Agreement<\/a>\./)
    expect(section(html, '4. CCP intellectual property')).toMatch(/CCP hf\. All rights reserved\./)
})

test('terms say how to report a copyright problem', async () => {
    const html = await render(Terms, '/legal/terms/')

    expect(section(html, '13. Copyright complaints')).toMatch(/under penalty of perjury/)
    expect(section(html, '13. Copyright complaints')).toMatch(/infringe repeatedly/)
})

test('terms change by posting, with no duty to announce', async () => {
    const html = await render(Terms, '/legal/terms/')
    const changes = section(html, '20. Changes')

    expect(changes).toMatch(/at any time by posting the new version on this page/)
    expect(changes).toMatch(/We do not have to announce changes/)
    expect(changes).toMatch(/Using the Site after an update means you accept the updated Terms/)
    expect(html.replace(/<[^>]+>/g, ' ')).not.toMatch(/we will announce/i)
})

test('privacy policy gives the same minimum age as the terms', async () => {
    const html = await render(Privacy, '/legal/privacy/')

    expect(section(html, '9. Children and under-18s')).toMatch(/you must be 18 or older to sign in/)
})

// Each of these is something the site does (docs/architecture/monitoring.md, backend/discord,
// backend/users/deletion.py). The policy has to say so: an untrue policy is the risk.
test('privacy policy says what the site records that a pilot would not expect', async () => {
    const html = await render(Privacy, '/legal/privacy/')

    expect(section(html, '4. Analytics and error reporting')).toMatch(/records a replay of some visits/)
    expect(section(html, '4. Analytics and error reporting')).not.toMatch(/Session replay is not enabled/)
    expect(section(html, '2. Information we collect')).toMatch(/how long people spend in the alliance’s voice channels/)
    expect(section(html, '2. Information we collect')).toMatch(/pilots who never signed up/)
    expect(section(html, '5. When we share information')).toMatch(/AI assistant providers/)
})

test('privacy policy says visits may be used to ask for feedback, and how to stop it', async () => {
    const html = await render(Privacy, '/legal/privacy/')
    const use = section(html, '3. How we use information')

    expect(use).toMatch(/the pages you viewed and what you did on the Site to choose whom to ask/)
    expect(use).toMatch(/Tell us to stop/)
})

test('privacy policy says what stays after an account is deleted', async () => {
    const html = await render(Privacy, '/legal/privacy/')
    const retention = section(html, '6. Retention and deletion')

    expect(retention).toMatch(/It does not remove everything/)
    expect(retention).toMatch(/Game data already collected for your characters/)
    expect(retention).toMatch(/fleet attendance, SRP, killmails, combat logs, intel reports, and Discord voice time/)
    expect(retention).toMatch(/can take a week or more/)
    expect(html.replace(/<[^>]+>/g, ' ')).not.toMatch(/deletes? your Site account and associated personal data/)
})

test('the sign-in notice asks for the terms as dated on the terms page', async () => {
    const html = await render(Terms, '/legal/terms/')
    const [year, month, day] = LOGIN_NOTICE_ACCEPTED_VALUE.split('-').map(Number)

    expect(html).toContain(`Last updated: ${day} ${MONTHS[month - 1]} ${year}`)
})

// The "Count your visit?" bar and the switch (public/js/analytics_consent.js):
// the policy has to say who is asked and where to change the choice.
test('privacy policy says Europe is asked before analytics, and section 8 has the switch', async () => {
    const html = await render(Privacy, '/legal/privacy/')

    expect(section(html, '4. Analytics and error reporting')).toMatch(/time zone is in Europe/)
    expect(section(html, '4. Analytics and error reporting')).toMatch(/error reports without a replay are sent from every visit/)
    const choices = section(html, '8. Your choices')
    expect(choices).toMatch(/Analytics on this device/)
    expect(choices.indexOf('Analytics on this device')).toBeGreaterThan(choices.indexOf('Contact us to access'))
    expect(choices.indexOf('Analytics on this device')).toBeLessThan(choices.indexOf('data-protection rights'))
})

