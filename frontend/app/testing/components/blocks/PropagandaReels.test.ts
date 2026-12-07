// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import type { PostListUI } from '@dtypes/layout_components'
import PropagandaReels from '@components/blocks/PropagandaReels.astro'

const post = (post_id: number, title: string, tags: string[]): PostListUI => ({
    post_id,
    title,
    state: 'published',
    slug: `post-${post_id}`,
    date_posted: '2026-11-20T12:00:00Z',
    user_id: 7,
    author: { character_id: 2112954532, character_name: 'Author' },
    tags,
    image: `https://i.ytimg.com/vi/video${post_id}/maxresdefault.jpg`,
})

const cope = post(11, 'EvE Online - The Cope - The Imperium Retreats', ['The Cope', 'Videos'])
const cope_reddit = post(12, 'EvE Online - The Cope - The Imperium Retreats (Reddit)', ['The Cope'])
const review = post(13, 'Minmatar Fleet YC128 in review', ['Videos'])

async function render(is_editing: boolean) {
    const container = await AstroContainer.create()
    return container.renderToString(PropagandaReels, {
        props: {
            posts: {
                'The Cope': [cope, cope_reddit],
                'Videos': [cope, review],
            },
            is_editing,
            editor_id: 7,
        },
    })
}

const count = (html: string, text: string) => html.split(text).length - 1

// /alliance/content/ showed The Cope twice, plus a "(Reddit)" copy (#3417).
test('the public hub shows a Cope episode once, without its Reddit copy', async () => {
    const html = await render(false)

    expect(html).not.toContain('(Reddit)')
    expect(count(html, 'video11')).toBe(1)
    expect(html).toContain('video13')
})

test('editors still see every post, copies included', async () => {
    const html = await render(true)

    expect(html).toContain('(Reddit)')
    expect(count(html, 'video11')).toBeGreaterThan(1)
})
