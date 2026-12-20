import { describe, expect, test } from 'vitest'

import { render_markdown, safe_href, sanitize_html } from '@helpers/safe_html'

describe('sanitize_html', () => {
    test('keeps what posts use: YouTube embeds and zoomable images', () => {
        const html = sanitize_html(
            '<lite-youtube videoid="dQw4w9WgXcQ" posterquality="maxresdefault" autoload></lite-youtube>' +
            '<div class="image-row"><img data-zoomable class="w-full" alt="Rifter" src="https://example.com/r.png"></div>'
        )
        expect(html).toContain('<lite-youtube videoid="dQw4w9WgXcQ" posterquality="maxresdefault" autoload')
        expect(html).toContain('data-zoomable')
        expect(html).toContain('<div class="image-row">')
    })

    test('drops event handlers, scripts and javascript: URLs', () => {
        const html = sanitize_html('<img src="x" onerror="alert(1)"><script>alert(2)</script><a href="javascript:alert(3)">x</a>')
        expect(html).not.toContain('onerror')
        expect(html).not.toContain('<script')
        expect(html).not.toContain('javascript:')
    })

    test('empty input renders nothing', () => {
        expect(sanitize_html(null)).toBe('')
        expect(render_markdown(undefined)).toBe('')
    })
})

describe('render_markdown', () => {
    test('renders inline Markdown without a paragraph', () => {
        expect(render_markdown('**Roam** to <img src=x onerror=alert(1)>', { inline: true }))
            .toBe('<strong>Roam</strong> to <img src="x" />')
    })
})

describe('embeds', () => {
    test('keeps Reddit and YouTube embeds, drops other iframes', () => {
        const html = sanitize_html(
            '<iframe src="https://embed.reddit.com/r/Eve/comments/abc/x/" height="500" width="640"></iframe>' +
            '<iframe src="https://evil.example/"></iframe><iframe src="javascript:alert(1)"></iframe>'
        )
        expect(html).toContain('src="https://embed.reddit.com/r/Eve/comments/abc/x/"')
        expect(html).not.toContain('evil.example')
        expect(html).not.toContain('javascript:')
    })
})

describe('lite-youtube embeds', () => {
    const PAYLOAD = `<lite-youtube videoid="dQw4w9WgXcQ" autoload params='x"></iframe><img src=x onerror=alert(document.domain)>' playlabel="a" title="b"></lite-youtube>`

    test('keeps only the video id, poster and autoload', () => {
        const html = render_markdown(PAYLOAD)
        expect(html).toContain('videoid="dQw4w9WgXcQ"')
        expect(html).not.toMatch(/params|playlabel|title=|onerror|<img/)
    })

    test('sanitize_html drops params, playlabel and title', () => {
        expect(sanitize_html(PAYLOAD)).not.toMatch(/params|playlabel|title=|onerror/)
    })

    test.each(['x"><img src=x onerror=alert(1)>', 'short', 'toolongvideoid1', 'abc def ghi', ''])(
        'drops an embed whose video id is %j',
        (videoid) => {
            const html = sanitize_html(`<lite-youtube videoid='${videoid}' autoload></lite-youtube>`)
            expect(html).not.toContain('lite-youtube')
            expect(html).not.toContain('onerror')
        },
    )

    test('an unknown poster quality falls back to a known one', () => {
        expect(sanitize_html('<lite-youtube videoid="dQw4w9WgXcQ" posterquality="x&quot;y"></lite-youtube>'))
            .toContain('posterquality="hqdefault"')
    })
})

describe('safe_href', () => {
    test.each([
        ['/fleets/92282', '/fleets/92282'],
        ['https://discord.com/channels/1/2', 'https://discord.com/channels/1/2'],
        ['http://example.com', 'http://example.com'],
        ['javascript:alert(document.domain)', null],
        [' JavaScript:alert(1)', null],
        ['data:text/html,<script>alert(1)</script>', null],
        ['//evil.example/x', null],
        ['/\\evil.example', null],
        ['not a url', null],
        ['', null],
        [null, null],
    ])('%s -> %s', (url, expected) => {
        expect(safe_href(url)).toBe(expected)
    })
})
