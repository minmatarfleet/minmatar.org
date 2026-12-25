// Fixtures for the "Who can see it" block. Made-up pilots.
import type { FeatureCharacter } from '@dtypes/api.minmatar.org'

const NAMES = ['Arna Kvist', 'Bryn Solvei', 'Dagny Rau', 'Eirik Vos', 'Halla Brekk', 'Ivo Stenn', 'Maeve Kestrel', 'Sigrun Dahl', 'Torvald Enn']

export const nine_characters: FeatureCharacter[] = NAMES.map((character_name, index) => ({ character_id: 90000001 + index, character_name }))
