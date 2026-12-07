// The flash form posts a voice, so a flash form can run on Mumble. Before, it
// posted none and every flash form went to the default (Discord) option.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import FlashFormButton from '@components/blocks/FlashFormButton.astro'

const AUDIENCES = [{ id: 3, display_name: 'Alliance', image_url: null }]

const render = async () => {
    const container = await AstroContainer.create()
    return container.renderToString(FlashFormButton, { props: { audiences: AUDIENCES } })
}

test('loads the voice picker when the dialog opens', async () => {
    const html = await render()

    expect(html).toContain('hx-get="/partials/fleet_voice_select_component/?id=flash-form-voice"')
    expect(html).toContain("voice: ''")
})

test('a Mumble flash form talks in the open Fleet 1', async () => {
    const html = await render()

    expect(html).toMatch(/<input type="hidden" name="mumble_open" value="open"/)
})

test('express links carry the audience and the picked voice', async () => {
    const html = await render()

    expect(html).toContain('href="/fleets/flash_form?audience=3"')
    expect(html).toContain("'/fleets/flash_form?audience=3' + (voice ? '&#38;voice=' + voice : '')")
})
