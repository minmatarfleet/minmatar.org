// Emoji in posts and applications drew as missing-glyph boxes (#3412): the site's web fonts have no
// emoji and the stacks named no emoji font, so a browser without one in its default fallback
// (Chromium on Linux) had nothing to draw them with. Every font token the body text, headings and
// buttons use must name the per-platform emoji fonts.
import { describe, expect, test } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const css = readFileSync(resolve(__dirname, '../../src/styles/properties/_font-families.scss'), 'utf8')

function declared(name: string): string {
    const m = css.match(new RegExp(`${name}:\\s*([^;]+);`))
    expect(m, `${name} is not declared`).not.toBeNull()
    return m![1]
}

// Follows `--default-font: var(--montserrat)` until it reaches a family list.
function resolved(name: string): string {
    const value = declared(name)
    const ref = value.match(/^var\((--[\w-]+)\)$/)
    return ref ? resolved(ref[1]) : value
}

const FONTS = ['Apple Color Emoji', 'Segoe UI Emoji', 'Noto Color Emoji']

function expect_emoji_fonts(token: string) {
    const stack = resolved(token)
    for (const font of FONTS) expect(stack, `${token} lacks ${font}`).toContain(font)
}

describe('emoji fonts', () => {
    test('default-font falls back to an emoji font on every platform', () => expect_emoji_fonts('--default-font'))
    test('content-font falls back to an emoji font on every platform', () => expect_emoji_fonts('--content-font'))
    test('button-font falls back to an emoji font on every platform', () => expect_emoji_fonts('--button-font'))
    test('heading-font falls back to an emoji font on every platform', () => expect_emoji_fonts('--heading-font'))
})
