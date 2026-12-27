// @vitest-environment node
import { existsSync } from 'node:fs'
import { expect, describe, test } from 'vitest'

import { LINK_PREVIEWS } from '@/data/link_previews'
import { first_sentence, ready_made_pictures, share_tags, title_without_site, type ShareTagsInput } from '@helpers/link_preview'
import { useTranslations } from '@i18n/utils'

const t = useTranslations('en')
const ORIGIN = 'https://my.minmatar.org'
const tags = (input: Partial<ShareTagsInput>) => share_tags({ path: '/', title: 'Page', description: 'About it.', origin: ORIGIN, ...input }, t)
const picture = (file: string) => `${ORIGIN}/images/link-previews/${file}.jpg`

describe('what a shared link shows (#4025)', () => {
    test('a page with approved words shows them, and Google gets its own title', () => {
        expect(tags({ path: '/market/freight/calculator', title: 'Freight Calculator' })).toEqual({
            document_title: 'EVE Online freight calculator | Minmatar Fleet',
            title: 'Freight calculator',
            description: 'Pick a route and see the price. It costs much less than PushX or Black Frog Freight.',
            image: picture('freight'),
            image_alt: 'Freight calculator',
            from_template: true,
        })
    })

    test('a page without words of its own keeps its title, without our name', () => {
        expect(tags({ path: '/alliance/tribes/', title: 'Tribes | Minmatar Fleet' })).toMatchObject({
            document_title: 'Tribes | Minmatar Fleet', title: 'Tribes', description: 'About it.', image: picture('tribes'),
        })
    })

    test('a page under another borrows its picture, not its words', () => {
        expect(tags({ path: '/market/buyback/history/', title: 'History' })).toMatchObject({ title: 'History', image: picture('buyback') })
    })

    test("a page's own picture beats the one above it, and has no size", () => {
        expect(tags({ path: '/ships/fittings/normal/1-rifter/', meta_image: 'https://x.test/a.png' }))
            .toMatchObject({ image: 'https://x.test/a.png', from_template: false })
    })

    test("a month's report shows the report's picture over its cover", () => {
        expect(tags({ path: '/warzone/yc128-11/', meta_image: 'https://x.test/a.png' }).image).toBe(picture('warzone'))
    })

    test('a guide shows its own picture and short title', () => {
        expect(tags({ path: '/learning/guides/bookmarks/', title: 'EVE Online bookmarks guide | Minmatar Fleet', meta_image: 'https://x.test/a.png' }))
            .toMatchObject({ title: 'Bookmarks', image: picture('guides/bookmarks') })
    })

    test('a fleet says to sign in, never what it is', () => {
        expect(tags({ path: '/fleets/history/1234/', title: 'Secret roam', description: 'To Amarr' }))
            .toMatchObject({ title: 'Fleet 1234', description: 'Sign in with EVE to see this fleet.', image: picture('fleet') })
    })

    test('an address that is no page shows the home picture under its own title', () => {
        expect(tags({ path: null, title: 'Not found' })).toMatchObject({ title: 'Not found', document_title: 'Not found | Minmatar Fleet', image: picture('home') })
    })

    test('the title a page gives for sharing wins', () => {
        expect(tags({ path: '/alliance/corporations/rattini-tribe/', share_title: 'Rattini Tribe' }))
            .toMatchObject({ title: 'Rattini Tribe', image: picture('corporations') })
    })

    test('the picture made for one corporation, doctrine or campaign wins', () => {
        const share_picture = '/images/link-previews/doctrines/59.jpg'
        expect(tags({ path: '/ships/doctrines/59/', share_picture, meta_image: `${ORIGIN}/images/x.jpg` }))
            .toMatchObject({ image: `${ORIGIN}${share_picture}`, from_template: true })
    })
    test('titles and descriptions fit what Discord shows', () => {
        for (const { path } of LINK_PREVIEWS) {
            const { title, description } = tags({ path })
            expect(Buffer.byteLength(title), path).toBeLessThanOrEqual(70)
            expect(Buffer.byteLength(description), path).toBeLessThanOrEqual(350)
        }
    })
})

describe('the ready-made pictures', () => {
    test('every one is there: run scripts/link_preview_pictures.mjs after adding a page or guide', () => {
        const missing = ready_made_pictures(t).filter(({ file }) => !existsSync(`public/images/link-previews/${file}.jpg`))
        expect(missing.map(({ file }) => file)).toEqual([])
    })
})

test.each([
    ['A cult of pilots. Minmatar scientists say more.', 'A cult of pilots.'],
    ['We fly  T2.5 ships\nand win', 'We fly T2.5 ships and win.'],
    ['Ready?', 'Ready?'],
    ['', ''],
    [null, ''],
])('the first sentence of %j', (text, expected) => expect(first_sentence(text)).toBe(expected))

test('a very long sentence is cut between words', () => {
    const cut = first_sentence('word '.repeat(100))
    expect(cut).toMatch(/word…$/)
    expect(cut.length).toBeLessThan(225)
})

test('a title that is only our name stays', () => expect(title_without_site('Minmatar Fleet', 'Minmatar Fleet')).toBe('Minmatar Fleet'))
