import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test, vi } from 'vitest'

import Markdown from '@components/blocks/Markdown.astro'
import { EXTERNAL_LINK_X_DATA, EXTERNAL_LINK_X_ON_CLICK } from '@helpers/marked'

// Corp page text, campaign briefings and tribe intros are written by pilots
// and rendered for everyone (PPL-9, TRB-6): raw HTML in the Markdown must not
// run script.
async function render(markdown: string, inline = false) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Markdown, { props: { markdown, inline } })
    const doc = new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')
    return { html, doc }
}

const ATTACK = [
    '<script>alert(1)</script>',
    '<img src=x onerror="alert(2)">',
    '[click](javascript:alert(3))',
    '<a href="https://example.com" x-data="{ boom: alert(4) }" x-on:click.prevent="alert(5)">alpine</a>',
    '<iframe src="https://example.com"></iframe>',
].join('\n\n')

async function expect_attack_dropped(inline: boolean) {
    const { html, doc } = await render(ATTACK, inline)

    expect(doc.querySelector('script')).toBeNull()
    expect(doc.querySelector('iframe')).toBeNull()
    expect(html).not.toMatch(/onerror/i)
    expect(html).not.toMatch(/javascript:/i)
    for (const el of doc.querySelectorAll('[x-data]'))
        expect(el.getAttribute('x-data')).toBe(EXTERNAL_LINK_X_DATA)
    for (const el of doc.querySelectorAll('a'))
        expect(el.getAttribute('x-on:click.prevent') ?? EXTERNAL_LINK_X_ON_CLICK).toBe(EXTERNAL_LINK_X_ON_CLICK)
    expect(html).not.toContain('alert(')
}

describe('Markdown', () => {
    test('drops script, handlers, javascript: links and foreign Alpine attributes (inline: false)', () => expect_attack_dropped(false))
    test('drops script, handlers, javascript: links and foreign Alpine attributes (inline: true)', () => expect_attack_dropped(true))

    test('keeps formatting, images and the off-site link disclaimer', async () => {
        const { doc } = await render([
            '**bold** and _it_',
            '![ship](https://images.evetech.net/types/587/render)',
            '[site](/fleets/) and [zkill](https://zkillboard.com/)',
        ].join('\n\n'))

        expect(doc.querySelector('strong')?.textContent).toBe('bold')
        expect(doc.querySelector('img')?.getAttribute('src')).toBe('https://images.evetech.net/types/587/render')
        expect(doc.querySelector('a[href="/fleets/"]')?.hasAttribute('x-data')).toBe(false)

        const external = doc.querySelector('a[href="https://zkillboard.com/"]')
        expect(external?.getAttribute('x-data')).toBe(EXTERNAL_LINK_X_DATA)
        expect(external?.getAttribute('x-on:click.prevent')).toBe(EXTERNAL_LINK_X_ON_CLICK)
        expect(external?.getAttribute('target')).toBe('_blank')
    })

    test("a link's URL never becomes code in its Alpine handler", async () => {
        const { doc } = await render("[x](https://example.com/');alert(document.domain);//)")
        const link = doc.querySelector('a')

        expect(link?.getAttribute('x-data')).toBe(EXTERNAL_LINK_X_DATA)
        expect(link?.getAttribute('x-on:click.prevent')).toBe(EXTERNAL_LINK_X_ON_CLICK)
    })
})

// The disclaimer finds the alert dialog on <body> when clicked, so a page without one (or a link
// Alpine initialised outside <body>'s scope) opens the link instead of throwing
// "show_alert_dialog is not defined" (#3594).
describe("the off-site link's disclaimer", () => {
    function link_data(body_data: Record<string, unknown> | undefined) {
        const open = vi.fn()
        const data = new Function('$persist', 'Alpine', 'window', `return (${EXTERNAL_LINK_X_DATA})`)(
            (value: unknown) => value,
            { $data: () => body_data },
            { open },
        )
        return { data, open }
    }

    test('opens the link when the page has no alert dialog', () => {
        const { data, open } = link_data({ ui_scaling: 100 })
        data.show_external_link_disclaimer('https://zkillboard.com/')
        expect(open).toHaveBeenCalledWith('https://zkillboard.com/', '_blank')
    })

    test('asks first when it has one, and opens only once accepted', async () => {
        const show_alert_dialog = vi.fn(async () => true)
        const { data, open } = link_data({ show_alert_dialog })

        data.show_external_link_disclaimer('https://zkillboard.com/')
        expect(show_alert_dialog).toHaveBeenCalledWith(expect.objectContaining({ partial: '/partials/external_link_disclaimer_dialog/' }))
        await Promise.resolve()
        await Promise.resolve()
        expect(open).toHaveBeenCalledWith('https://zkillboard.com/', '_blank')
    })
})
