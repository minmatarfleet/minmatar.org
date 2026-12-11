import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'
import DestructiveConfirm from '@components/blocks/DestructiveConfirm.astro'
import {
    confirm_attributes,
    destructive_confirm_attributes,
    destructive_dialog_args,
    missing_props,
    DESTRUCTIVE_REQUIRED,
} from '@helpers/confirm_dialog'

const ORDER = {
    action_label: 'Delete order',
    target: 'Order #1234',
    consequence: 'The builders lose their claim.',
}

const render = async (props: Record<string, unknown>) => {
    const container = await AstroContainer.create()
    return container.renderToString(DestructiveConfirm, { props })
}

const decode = (html: string) => html.replaceAll('&#34;', '"').replaceAll('&quot;', '"').replaceAll('&#39;', "'").replaceAll('&amp;', '&')

describe('DestructiveConfirm', () => {
    test('a destructive button without its consequence does not render', async () => {
        await expect(render({ action_label: 'Delete order', target: 'Order #1234', 'hx-post': '/x' })).rejects.toThrow(/consequence/)
    })

    for (const name of DESTRUCTIVE_REQUIRED) {
        test(`refuses to render without ${name}`, async () => {
            const props: Record<string, unknown> = { ...ORDER, 'hx-post': '/x' }
            delete props[name]
            await expect(render(props)).rejects.toThrow(new RegExp(name))
        })

        test(`refuses a blank ${name}`, async () => {
            await expect(render({ ...ORDER, [name]: '   ' })).rejects.toThrow(new RegExp(name))
        })
    }

    test('renders a button that asks before its htmx request', async () => {
        const html = decode(await render({ ...ORDER, amount: '42.5M ISK', affected_count: 3, 'hx-post': '/partials/orders/?delete=1234', 'hx-target': '#orders' }))
        expect(html).toContain('hx-post="/partials/orders/?delete=1234"')
        expect(html).toContain('x-on:htmx:confirm="confirm_htmx_request($event)"')
        expect(html).toContain('"danger":true')
        expect(html).toContain('"title":"Delete order"')
        expect(html).toContain('"amount":"42.5M ISK"')
        expect(html).toContain('"affected_count":3')
        expect(html).toMatch(/>\s*Delete order\s*</)
        expect(html).not.toContain('hx-confirm')
    })
})

describe('@helpers/confirm_dialog', () => {
    test('missing_props names the blank and absent ones', () => {
        expect(missing_props({ action_label: 'Delete', target: ' ' }, DESTRUCTIVE_REQUIRED)).toEqual(['target', 'consequence'])
        expect(missing_props(undefined, DESTRUCTIVE_REQUIRED)).toEqual([...DESTRUCTIVE_REQUIRED])
    })

    test('destructive dialog args name the action on the title and the accept button', () => {
        const args = destructive_dialog_args({ ...ORDER, type_to_confirm: '  Sneak ', losses: ['4 pilots', ''] })
        expect(args).toMatchObject({ title: 'Delete order', accept_label: 'Delete order', danger: true, type_to_confirm: 'Sneak', losses: ['4 pilots'], affected_count: null })
        expect(args).not.toHaveProperty('cancel_label')
    })

    test('a labelled confirmation needs both labels', () => {
        expect(() => confirm_attributes({ title: 'Start fleet?', content: 'x', accept_label: 'Start fleet', cancel_label: '' })).toThrow(/cancel_label/)
        expect(confirm_attributes({ title: 'Start fleet?', accept_label: 'Start fleet', cancel_label: 'Not yet' })['data-confirm']).toContain('"accept_label":"Start fleet"')
    })

    test('destructive_confirm_attributes throws without a consequence', () => {
        expect(() => destructive_confirm_attributes({ action_label: 'Delete order', target: 'Order #1234', consequence: '' })).toThrow(/consequence/)
    })
})
