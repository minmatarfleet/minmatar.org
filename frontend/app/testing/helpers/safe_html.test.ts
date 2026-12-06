import { describe, expect, test } from 'vitest'

import { render_markdown, sanitize_html } from '@helpers/safe_html'

describe('sanitize_html', () => {
    test('keeps what posts use: YouTube embeds and zoomable images', () => {
        const html = sanitize_html(
            '<lite-youtube videoid="abc123" posterquality="maxresdefault" autoload></lite-youtube>' +
            '<div class="image-row"><img data-zoomable class="w-full" alt="Rifter" src="https://example.com/r.png"></div>'
        )
        expect(html).toContain('<lite-youtube videoid="abc123" posterquality="maxresdefault" autoload')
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
