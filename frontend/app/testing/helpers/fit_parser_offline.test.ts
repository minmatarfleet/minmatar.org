// "/offline" at the end of an EFT line marks a module that is fitted but not running.
import { AUTOCANNON } from './structure_sde'
import { describe, expect, it } from 'vitest'

import { parse_eft_for_render } from '@helpers/fit_parser'
import { fitting_contents } from '@helpers/fitting_contents'
import { useTranslations } from '@i18n/utils'

const fit = (...high:string[]) => `[Rifter, Offline guns]\r\n\r\n\r\n\r\n${high.join('\r\n')}\r\n`
const high_slots = async (...high:string[]) =>
    (await parse_eft_for_render(fit(...high)))?.high_slots?.map(({ id, name, offline }) => ({ id, name, offline }))

describe('modules fitted offline', () => {
    it('keep their name and item id, so the icon and tooltip load', async () => {
        expect(await high_slots('200mm AutoCannon II /offline')).toEqual([
            { id: AUTOCANNON, name: '200mm AutoCannon II', offline: true },
        ])
    })

    it('are read with a loaded charge and in any case', async () => {
        expect(await high_slots('200mm AutoCannon II, Barrage S /OFFLINE')).toEqual([
            { id: AUTOCANNON, name: '200mm AutoCannon II', offline: true },
        ])
    })

    it('do not mark an online module of the same type', async () => {
        expect((await high_slots('200mm AutoCannon II /offline', '200mm AutoCannon II'))?.map(module => module.offline)).toEqual([true, undefined])
    })

    it('are marked in their own slot on the ring', async () => {
        const eft_format = fit('200mm AutoCannon II', '200mm AutoCannon II /offline', '[Empty High slot]')
        const { slots } = await fitting_contents({ eft_format, minimum_pod: '', recommended_pod: '' }, useTranslations('en'))

        expect(slots.filter(({ rack }) => rack === 'high').slice(0, 3).map(({ module }) => module)).toEqual([
            { id: AUTOCANNON, name: '200mm AutoCannon II' },
            { id: AUTOCANNON, name: '200mm AutoCannon II', offline: true },
            null,
        ])
    })
})
