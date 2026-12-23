// Fixtures for the "Who can see it" block. Made-up pilots.
import type { FeatureAudience } from '@dtypes/api.minmatar.org'

const NAMES = ['Arna Kvist', 'Bryn Solvei', 'Dagny Rau', 'Eirik Vos', 'Halla Brekk', 'Ivo Stenn', 'Maeve Kestrel', 'Sigrun Dahl', 'Torvald Enn']

export const nobody_added: FeatureAudience = { code: 'freight.ships', audience: 'added', pilots: [] }

export const nine_pilots: FeatureAudience = {
    ...nobody_added,
    pilots: NAMES.map((character_name, index) => ({ user_id: index + 1, character_id: 90000001 + index, character_name })),
}

export const whole_alliance: FeatureAudience = { ...nine_pilots, audience: 'alliance' }
