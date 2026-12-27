import { describe, expect, it } from 'vitest'

import { CONTENT_HASH_PATHS, content_hub_redirect, content_tab_path, content_tag_path, find_content_tab } from '@helpers/content_hub'

describe('tab addresses', () => {
    it('Latest is the page itself, and the rest have their own', () => {
        expect(content_tab_path('latest')).toBe('/alliance/content/')
        expect(content_tab_path('newspapers', 'frontlines')).toBe('/alliance/content/newspapers/?series=frontlines')
    })

    it('finds a tab by its address, and nothing for anything else', () => {
        expect(find_content_tab('videos')).toBe('videos')
        expect(find_content_tab('latest')).toBeNull()
        expect(find_content_tab('Videos')).toBeNull()
        expect(find_content_tab(undefined)).toBeNull()
    })
})

describe('old addresses', () => {
    it.each([
        ['Metropolis', '/alliance/content/newspapers/?series=metropolis'],
        ['Frontlines', '/alliance/content/newspapers/?series=frontlines'],
        ['The Cope', '/alliance/content/videos/?series=the-cope'],
        ['Waifu Wars', '/alliance/content/comics/'],
        ['Propaganda', '/alliance/content/posters/'],
        ['Dispatches', '/alliance/content/dispatches/'],
        ['Campaigns', '/campaigns/'],
        ['Warzone Reports', '/warzone/'],
        ['Our guides', '/guides/'],
    ])('%s leads to %s', (slug, path) => {
        expect(content_hub_redirect(slug)).toBe(path)
    })

    it('an address that never was one leads nowhere', () => {
        expect(content_hub_redirect('Nonsense')).toBeNull()
        expect(content_hub_redirect(undefined)).toBeNull()
        expect(content_tag_path('Campaigns')).toBeNull()
    })

    it("the long page's sections lead to their tabs", () => {
        expect(CONTENT_HASH_PATHS.WarzoneReports).toBe('/alliance/content/reports/')
        expect(CONTENT_HASH_PATHS.Metro_Daily_News).toBe('/alliance/content/videos/?series=metro-daily-news')
        expect(CONTENT_HASH_PATHS.Propaganda_Poster).toBe('/alliance/content/posters/')
    })
})
