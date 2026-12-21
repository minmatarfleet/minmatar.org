// "Fitting included" is offered on ship lines only (#3557).
import { AUTOCANNON, FORTIZAR, RIFTER } from './structure_sde'
import { expect, test } from 'vitest'

import { ship_type_ids } from '@helpers/sde/ships'

test('only ships count: not structures, not modules', async () => {
    expect(await ship_type_ids([RIFTER, FORTIZAR, AUTOCANNON])).toEqual(new Set([RIFTER]))
})

test('no type ids, no query', async () => {
    expect(await ship_type_ids([])).toEqual(new Set())
})
