import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import AARLinkButton from '@components/blocks/AARLinkButton.astro'
import AnalizeCombatLogButton from '@components/blocks/AnalizeCombatLogButton.astro'
import MembershipDecisionButtons from '@components/blocks/MembershipDecisionButtons.astro'
import OrderCoordinatorCard from '@components/blocks/OrderCoordinatorCard.astro'

const render = async (component: unknown, props: Record<string, unknown>) => {
    const html = await (await AstroContainer.create()).renderToString(component as any, { props })
    return new DOMParser().parseFromString(html, 'text/html')
}

/** The document and the content of its <template>s, where a pop-up waits. */
const find_all = (root: ParentNode, selector: string): Element[] => [
    ...root.querySelectorAll(selector),
    ...[...root.querySelectorAll('template')].flatMap((template) => find_all(template.content, selector)),
]
const words = (element: Element) => element.textContent!.replace(/\s+/g, ' ').trim()
const buttons = (doc: Document) => find_all(doc, 'button')
const submit_words = (doc: Document) => buttons(doc).filter((button) => button.getAttribute('type') === 'submit').map(words)
const opener_words = (doc: Document) => buttons(doc).filter((button) => button.getAttribute('type') !== 'submit').map(words)

// #4129: the button inside a pop-up repeats the words that opened it.
describe('the button inside a pop-up', () => {
    const type = { eve_type_id: 34, eve_type_name: 'Tritanium' }
    const card = (offer: string, coordinators: unknown[] = []) => render(OrderCoordinatorCard, {
        role: 'minerals', title: 'Minerals', description: '', offer, pick: '', options: [type],
        coordinators, character_id: 7, partial: '/partials/order_coordinators_component/?order_id=1',
    })

    test('repeats Offer minerals, Offer PI and Volunteer', async () => {
        for (const offer of ['Offer minerals', 'Offer PI', 'Volunteer']) {
            const doc = await card(offer)
            expect(opener_words(doc)).toContain(offer)
            expect(submit_words(doc)).toEqual([offer])
        }
    })

    test('repeats Change your offer for a pilot who already offered', async () => {
        const doc = await card('Offer minerals', [{ id: 1, character_id: 7, character_name: 'Member Pilot', eve_types: [type] }])
        expect(opener_words(doc)).toEqual(expect.arrayContaining(['Change your offer', 'Take back your offer']))
        expect(submit_words(doc)).toEqual(['Change your offer'])
    })

    const repeats = async (component: unknown, label: string, props: Record<string, unknown>) => {
        const doc = await render(component, props)
        expect(opener_words(doc)).toContain(label)
        expect(submit_words(doc)).toEqual([label])
    }

    test('repeats Analyze combat log', () => repeats(AnalizeCombatLogButton, 'Analyze combat log', { target: '#logs' }))

    test('repeats Add Combat Log on a fleet', () => repeats(AnalizeCombatLogButton, 'Add Combat Log', { target: '#logs', fleet_id: 501 }))

    test('repeats Link an AAR from Discord', () => repeats(AARLinkButton, 'Link an AAR from Discord', { fleet_id: 501, can_edit: true }))

    test('repeats Edit the link when there is one', () =>
        repeats(AARLinkButton, 'Edit the link', { fleet_id: 501, can_edit: true, aarlink: 'https://discord.com/channels/1/2' }))
})

test('Mark inactive asks as a destructive action, naming the member and what happens', async () => {
    const doc = await render(MembershipDecisionButtons, {
        review: { membership_id: 10, status: 'active', group_name: 'Dreads', character_name: 'Vessa Korder', requirements: [], trial_requirement: null },
        tribe_id: 901, group_id: 950, action_url: '/partials/review?membership_id=10',
    })
    const button = buttons(doc).find((element) => words(element) === 'Mark inactive')!
    expect(JSON.parse(button.getAttribute('data-confirm')!)).toMatchObject({
        danger: true, accept_label: 'Mark inactive', target: 'Vessa Korder',
        consequence: 'Vessa Korder leaves Dreads and shows under Inactive. They can apply again.',
    })
})
