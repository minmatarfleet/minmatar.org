import { readFileSync } from 'fs'
import { describe, expect, it } from 'vitest'

import {
    CONTENT_HUB_TABS,
    HIDE_WHEN_EMPTY_TAGS,
    PROPAGANDA_META,
    content_hub_redirect,
    find_content_tag,
    propaganda_meta,
    visible_content_hub_tabs,
} from '@helpers/content_hub'

const TAGS = [
    { tag_id: 1, tag: 'Propaganda' },
    { tag_id: 2, tag: 'Metropolis' },
    { tag_id: 3, tag: 'Frontlines' },
    { tag_id: 4, tag: 'Dispatches' },
]

describe('content hub tabs', () => {
    it('links the Campaigns tab to the campaigns page, not a tag feed', () => {
        const campaigns = CONTENT_HUB_TABS.find(tab => tab.id === 'Campaigns')

        expect(campaigns?.tag).toBeNull()
        expect(campaigns?.path).toBe('/campaigns/')
    })

    it('links Warzone Reports and Our guides to their own pages', () => {
        expect(CONTENT_HUB_TABS.find(tab => tab.id === 'Warzone Reports')?.path).toBe('/warzone/')
        expect(CONTENT_HUB_TABS.find(tab => tab.id === 'Our guides')?.path).toBe('/guides/')
    })

    it('links every post tag tab to its own tag page', () => {
        for (const tab of CONTENT_HUB_TABS.filter(tab => tab.tag !== null))
            expect(tab.path).toBe(`/alliance/content/${tab.tag}`)
    })

    it('redirects an old /alliance/content/Campaigns link to the campaigns page', () => {
        expect(content_hub_redirect('Campaigns')).toBe('/campaigns/')
        expect(content_hub_redirect('Warzone Reports')).toBe('/warzone/')
        expect(content_hub_redirect('Our guides')).toBe('/guides/')
    })

    it('does not redirect a post tag slug', () => {
        expect(content_hub_redirect('Metropolis')).toBeNull()
        expect(content_hub_redirect('Dispatches')).toBeNull()
        expect(content_hub_redirect(undefined)).toBeNull()
    })
})

describe('visible_content_hub_tabs', () => {
    it('leaves Dispatches out until the tag has a published post', () => {
        expect(HIDE_WHEN_EMPTY_TAGS).toEqual(['Dispatches'])
        expect(visible_content_hub_tabs(new Set()).map(tab => tab.id)).toEqual(['Metropolis', 'Frontlines', 'Campaigns', 'Warzone Reports', 'Our guides'])
    })

    it('shows Dispatches in its place once the tag has a published post', () => {
        expect(visible_content_hub_tabs(new Set(['Dispatches'])).map(tab => tab.id)).toEqual(CONTENT_HUB_TABS.map(tab => tab.id))
    })
})

describe('find_content_tag', () => {
    it('finds the post tag named by the slug', () => {
        expect(find_content_tag(TAGS, 'Frontlines')?.tag_id).toBe(3)
    })

    it('returns nothing for an unknown tag instead of the first tag', () => {
        expect(find_content_tag(TAGS, 'Campaigns')).toBeUndefined()
        expect(find_content_tag(TAGS, 'Nonsense')).toBeUndefined()
        expect(find_content_tag(TAGS, undefined)).toBeUndefined()
    })
})

describe('propaganda_meta', () => {
    it('describes Metropolis as Metropolis Daily News, not the meme feed', () => {
        expect(propaganda_meta('Metropolis')).toEqual({
            title: 'Metropolis Daily News',
            description_key: 'metropolis_description',
            hash: 'Metropolis',
        })
    })

    it('describes Frontlines with the Frontlines text', () => {
        expect(propaganda_meta('Frontlines').title).toBe('Frontlines')
        expect(propaganda_meta('Frontlines').description_key).toBe('frontlines_description')
    })

    it('describes Propaganda as the poster feed', () => {
        expect(propaganda_meta('Propaganda').title).toBe('Propaganda Poster')
        expect(propaganda_meta('Propaganda').description_key).toBe('odd_bunch_description')
    })

    it('describes Dispatches with the Dispatches text', () => {
        expect(propaganda_meta('Dispatches').title).toBe('Dispatches')
        expect(propaganda_meta('Dispatches').description_key).toBe('dispatches_description')
    })

    it('anchors every tag at its own title', () => {
        const hashes = Object.values(PROPAGANDA_META).map(meta => meta.hash)
        expect(new Set(hashes).size).toBe(hashes.length)
        expect(PROPAGANDA_META['Metro Daily News'].hash).toBe('Metro_Daily_News')
        expect(PROPAGANDA_META['Waifu Wars'].hash).toBe('Waifu_Wars')
    })

    it('titles a tag without an entry by its name', () => {
        expect(propaganda_meta('New Show')).toEqual({ title: 'New Show', description_key: null, hash: 'New_Show' })
    })
})

describe('content hub tag page source', () => {
    const page = readFileSync('src/pages/alliance/content/[tag].astro', 'utf8')
    const partial = readFileSync('src/pages/partials/content_sections_component2.astro', 'utf8')

    it('answers 404 for an unknown tag instead of showing the first tag', () => {
        for (const source of [page, partial]) {
            expect(source).not.toContain('posts_tags[0]')
            expect(source).toContain('HTTP_404_Not_Found()')
        }
    })

    it('leaves no console.log in the tag page', () => {
        expect(page).not.toContain('console.log')
        expect(partial).not.toContain('console.log')
    })

    it('reads the partial tag from the query string', () => {
        expect(partial).toContain("Astro.url.searchParams.get('tag')")
    })
})
