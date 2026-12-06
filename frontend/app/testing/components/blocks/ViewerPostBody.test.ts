import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import ViewerPostBody from '@components/blocks/content_viewer/ViewerPostBody.astro'

// The ContentViewer shows the same posts as /alliance/propaganda/{id}/
// (TRB-11): a post's HTML must not run script there either.
test('an article post renders without the script or javascript: source link a writer put in it', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(ViewerPostBody, {
        props: {
            post: {
                post_id: 399,
                title: 'Crawl post',
                date_posted: '2026-12-01T10:00:00Z',
                content: 'Body <img src=y onerror="alert(1)">\n\n**kept**\n\n[Posted on Reddit](javascript:alert(2))',
                author: { character_id: 1, character_name: 'Author' },
                tags: [],
            },
            view: { kind: 'article' },
        },
    })
    const doc = new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')

    expect(doc.querySelector('strong')?.textContent).toBe('kept')
    expect(doc.querySelectorAll('[onerror]')).toHaveLength(0)
    expect(html).not.toMatch(/href="javascript:/i)
})
