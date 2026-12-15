// Any EVE player writes their own bio, and the character modal renders it
// with set:html: parse_eve_html must hand back formatting only.
import { describe, expect, test } from 'vitest'

import { parse_eve_html } from '@helpers/eve'

describe('parse_eve_html', () => {
    test('drops script a bio carries, even typed as unicode escapes', () => {
        const html = parse_eve_html(String.raw`o7 ${'\\'}u003cimg src=x onerror=alert(1)${'\\'}u003e <a href="javascript:alert(2)">x</a><script>alert(3)</script>`)
        expect(html).not.toContain('onerror')
        expect(html).not.toContain('javascript:')
        expect(html).not.toContain('<script')
        expect(html).toContain('o7')
    })

    test('keeps the bio formatting: colour, size, bold, line breaks, web links', () => {
        const html = parse_eve_html('<font size="14" color="#ff00ff00">Fly</font><br><b>safe</b> <a href="https://zkillboard.com/">kills</a>')
        expect(html).toContain('<span style="font-size:14px;color:#00ff00">Fly</span>')
        expect(html).toContain('<br />')
        expect(html).toContain('<b>safe</b>')
        expect(html).toContain('href="https://zkillboard.com/"')
    })

    test('drops styles that are not a colour, size or font', () => {
        const html = parse_eve_html('<font color="#ff112233" style="position:fixed;background:url(x)">x</font><span style="position:fixed">y</span>')
        expect(html).not.toContain('position')
        expect(html).not.toContain('url(')
        expect(html).toContain('<span>y</span>')
    })

    test('drops images and embeds, keeping their text', () => {
        const html = parse_eve_html('see <img src="https://tracker.example/p.gif"><iframe src="https://www.youtube.com/embed/x"></iframe><i>me</i>')
        expect(html).not.toContain('<img')
        expect(html).not.toContain('<iframe')
        expect(html).toBe('see <i>me</i>')
    })

    test('drops site classes, so a bio cannot restyle the page', () => {
        expect(parse_eve_html('<p class="fixed inset-0">a</p><span class="toast">b</span>')).toBe('<p>a</p><span>b</span>')
    })

    test('returns the bio, not a whole HTML document', () => {
        expect(parse_eve_html('hello')).toBe('hello')
    })
})
