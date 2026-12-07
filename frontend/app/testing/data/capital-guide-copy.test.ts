/**
 * Capital guide copy reads as finished text (#3428): no "when we have them"
 * placeholder, and the RNI line names the tier list it is S-tier on.
 */
import { expect, test } from 'vitest'

import { shipsLead as carrier_ships_lead } from '@/data/carrier-guide/content'
import { guidanceReasons, shipsLead as dread_ships_lead } from '@/data/dreadnought-guide/content'

test('carrier and dread ship leads have no placeholder sentence', () => {
    for (const lead of [carrier_ships_lead, dread_ships_lead]) {
        expect(lead).not.toMatch(/when we have them/i)
    }
})

test('the RNI guidance names the anti-capital tier list', () => {
    expect(guidanceReasons).toContain('Revelation Navy Issue is an S-tier anti-capital dread.')
})
