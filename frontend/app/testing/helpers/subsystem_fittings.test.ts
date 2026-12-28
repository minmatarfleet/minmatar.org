// A strategic cruiser's subsystems are fitted (#4062), not cargo.
import './structure_sde'
import Database from 'better-sqlite3'
import { expect, test } from 'vitest'

const LOKI = 29990
const CORE = 45633

const db = new Database(process.env.SDE_PATH as string)
db.exec(`
    INSERT INTO invGroups VALUES (963,6,'Strategic Cruiser',1), (958,7,'Core Systems',1);
    INSERT INTO invTypes (typeID, groupID, typeName, raceID, published) VALUES (${LOKI},963,'Loki',NULL,1), (${CORE},958,'Loki Core - Immobility Drivers',NULL,1);
    INSERT INTO dgmAttributeTypes VALUES (1367,'maxSubSystems',NULL,0);
    INSERT INTO dgmTypeAttributes VALUES (${LOKI},14,NULL,0), (${LOKI},1367,NULL,5);
    INSERT INTO dgmTypeEffects VALUES (${CORE},3772);
`)
db.close()

import { fitting_contents } from '@helpers/fitting_contents'
import { useTranslations } from '@i18n/utils'

test('a subsystem is on the ring, and the slots it leaves aren’t padded', async () => {
    const eft_format = '[Loki, Webs]\n\n\n\n\n\nLoki Core - Immobility Drivers\n'
    const { slots, groups } = await fitting_contents({ eft_format, minimum_pod: '', recommended_pod: '' }, useTranslations('en'))

    expect(slots.map(({ rack, module }) => [rack, module?.id])).toEqual([['subsystems', CORE]])
    expect(groups).toEqual([])
})
