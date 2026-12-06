// The dialog partials show a ?message= in the dialog body. Anyone can link
// to them, so the message must not run script (same bug as PPL-9).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import DialogWithCharacter from '@/pages/partials/dialog_with_character.astro'
import DialogWithCorporation from '@/pages/partials/dialog_with_corporation.astro'
import DialogWithApplication from '@/pages/partials/dialog_with_application.astro'
import DialogVerifyStructureTimer from '@/pages/partials/dialog_verify_structure_timer.astro'

const MESSAGE = 'Could not <b>save</b> <img src=x onerror="alert(document.domain)">'

async function expect_message_sanitized(name: string, Page: any, extra: string) {
    const container = await AstroContainer.create()
    const url = `http://localhost:4321/partials/${name}?${extra}&message=${encodeURIComponent(MESSAGE)}`
    const html = await container.renderToString(Page, { request: new Request(url) })

    expect(html).toContain('<b>save</b>')
    expect(html).not.toContain('onerror')
}

test("dialog_with_character keeps the message's formatting and drops its script", () => expect_message_sanitized('dialog_with_character', DialogWithCharacter, 'id=1&character_name=Bob'))
test("dialog_with_corporation keeps the message's formatting and drops its script", () => expect_message_sanitized('dialog_with_corporation', DialogWithCorporation, 'corporation_id=1&corporation_name=Corp'))
test("dialog_with_application keeps the message's formatting and drops its script", () => expect_message_sanitized('dialog_with_application', DialogWithApplication, `character=${encodeURIComponent('{"character_id":1,"character_name":"Bob"}')}&corporation=${encodeURIComponent('{"id":1,"name":"Corp"}')}&type=accept`))
test("dialog_verify_structure_timer keeps the message's formatting and drops its script", () => expect_message_sanitized('dialog_verify_structure_timer', DialogVerifyStructureTimer, 'location=Amamake&timer=2026-12-06T10:00:00Z&structure_type=astrahus'))
