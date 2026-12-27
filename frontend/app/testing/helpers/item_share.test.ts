// @vitest-environment node
import { expect, test } from 'vitest'

import { campaign_share, corporation_share, doctrine_share, is_coming_soon } from '@helpers/item_share'
import { useTranslations } from '@i18n/utils'

const t = useTranslations('en')

test('a corporation: the start of its introduction, or of its biography', async () => {
    const corporation = { corporation_id: 1, corporation_name: 'Rattini Tribe', introduction: 'A cult of pilots. More about it.', biography: 'Long **ago**. And so on.' }
    expect(await corporation_share(corporation, t)).toEqual({
        title: 'Rattini Tribe',
        document_title: 'Rattini Tribe | EVE Online corporation | Minmatar Fleet',
        description: 'A cult of pilots. See when they fly, then apply on the website.',
    })
    expect((await corporation_share({ ...corporation, introduction: '' }, t)).description).toMatch(/^Long ago\. See/)
    expect((await corporation_share({ ...corporation, introduction: '', biography: '' }, t)).description)
        .toBe('See when they fly, then apply on the website.')
})

test('a doctrine, which may already be called one', () => {
    expect(doctrine_share({ id: 1, name: 'Plexing', description: 'Armor ships. Often used.' }, t)).toEqual({
        title: 'Plexing doctrine',
        document_title: 'Plexing doctrine | EVE Online fleet fits | Minmatar Fleet',
        description: 'Armor ships. See every ship and fit you can bring.',
    })
    expect(doctrine_share({ id: 1, name: 'Kikimora Doctrine', description: '' }, t).title).toBe('Kikimora doctrine')
})

test('a campaign: the start of its briefing, or its tagline', async () => {
    const campaign = { slug: 'spw', name: 'Second Providence War', tagline: 'For the holy land', description_md: 'A **holy** war. More.' }
    expect(await campaign_share(campaign, t)).toEqual({
        title: 'Second Providence War',
        document_title: 'Second Providence War | EVE Online campaign | Minmatar Fleet',
        description: 'A holy war. See the battles and who is fighting.',
    })
    expect((await campaign_share({ ...campaign, description_md: '' }, t)).description).toMatch(/^For the holy land\. See/)
})

test('an undisclosed campaign is a secret to who only gets its cover story', () => {
    expect(is_coming_soon({ redacted: true, undisclosed: true })).toBe(true)
    expect(is_coming_soon({ redacted: true, undisclosed: false })).toBe(false)
    expect(is_coming_soon({ redacted: false, undisclosed: true })).toBe(false)
})
