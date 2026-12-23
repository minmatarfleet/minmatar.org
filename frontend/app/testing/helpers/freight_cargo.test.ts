import { describe, expect, it } from 'vitest'

import { read_freight_cargo } from '@helpers/fetching/freights'

const read = (query: string) => read_freight_cargo(new URLSearchParams(query))

describe('the cargo in a calculator link', () => {
    it('fills in the volume and the collateral, rounded up', () => {
        expect(read('m3=1200.2&collateral=280000000')).toEqual({ m3: 1201, collateral: 280_000_000 })
    })

    it('leaves out what is missing or not an amount', () => {
        expect(read('')).toEqual({ m3: undefined, collateral: undefined })
        expect(read('m3=-5&collateral=lots')).toEqual({ m3: undefined, collateral: undefined })
        expect(read('m3=Infinity&collateral=0')).toEqual({ m3: undefined, collateral: undefined })
    })
})
