import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import RifterIcon from '@components/icons/RifterIcon.astro'
import ReferralLink from '@components/blocks/ReferralLink.astro'

// Every page draws these from the shared layout (#3416).

test('each Rifter icon draws its stars with gradient ids no other copy uses', async () => {
    const container = await AstroContainer.create()
    const html = (await container.renderToString(RifterIcon)) + (await container.renderToString(RifterIcon))
    const ids = [...html.matchAll(/<linearGradient id="([^"]+)"/g)].map((match) => match[1])
    expect(ids).toHaveLength(6)
    expect(new Set(ids).size).toBe(6)
    expect(html).not.toContain('id="grad"')
    for (const id of ids) expect(html).toContain(`url(#${id})`)
})

test('the referral copy button has an accessible name', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(ReferralLink, { props: { user_id: 1, pathname: '/fleets/' } })
    const button = html.slice(html.indexOf('<button'), html.indexOf('</button>'))
    expect(button).toContain('aria-label="Referral link"')
})
