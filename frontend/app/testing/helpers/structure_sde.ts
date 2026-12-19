/**
 * A few real rows of EVE's static data in the SDE's table layout, so the
 * helpers that read ship and structure data run in CI, which has no snapshot.
 * Import this first: it points SDE_PATH at the fixture.
 */
import Database from 'better-sqlite3'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

export const FORTIZAR = 35833
export const RIFTER = 587
export const LAUNCHER = 35921
export const STRUCTURE_RIG = 37158
export const MARKET_HUB = 35892
export const CLONING_CENTER = 35894
export const EINHERJI = 47140
export const FUEL = 4051
export const AUTOCANNON = 2889
export const WARRIOR = 2488
export const BARRAGE = 12625
/** A structure with no service slots attribute. */
export const BARE_STRUCTURE = 35832

const path = join(mkdtempSync(join(tmpdir(), 'sde-fixture-')), 'sde.sqlite')
const db = new Database(path)

db.exec(`
    CREATE TABLE invCategories (categoryID INTEGER, categoryName TEXT);
    CREATE TABLE invGroups (groupID INTEGER, categoryID INTEGER, groupName TEXT, published INTEGER);
    CREATE TABLE invTypes (typeID INTEGER, groupID INTEGER, typeName TEXT, raceID INTEGER, published INTEGER, graphicID INTEGER);
    CREATE TABLE eveGraphics (graphicID INTEGER, graphicFile TEXT);
    CREATE TABLE chrRaces (raceID INTEGER, raceName TEXT);
    CREATE TABLE invMetaTypes (typeID INTEGER, metaGroupID INTEGER);
    CREATE TABLE invMetaGroups (metaGroupID INTEGER, metaGroupName TEXT);
    CREATE TABLE dgmAttributeTypes (attributeID INTEGER, attributeName TEXT, categoryID INTEGER, published INTEGER);
    CREATE TABLE dgmTypeAttributes (typeID INTEGER, attributeID INTEGER, valueInt INTEGER, valueFloat REAL);
    CREATE TABLE dgmEffects (effectID INTEGER, effectName TEXT, displayName TEXT);
    CREATE TABLE dgmTypeEffects (typeID INTEGER, effectID INTEGER);

    INSERT INTO invCategories VALUES (4,'Material'), (6,'Ship'), (7,'Module'), (65,'Structure'), (66,'Structure Module'), (87,'Fighter');
    INSERT INTO invGroups VALUES (25,6,'Frigate',1), (1657,65,'Citadel',1), (100,66,'Structure Weapon',1),
        (200,66,'Structure Rig',1), (300,66,'Structure Service Module',1), (400,87,'Structure Light Fighter',1),
        (500,4,'Fuel Block',1), (55,7,'Projectile Weapon',1);
    INSERT INTO invTypes (typeID, groupID, typeName, raceID, published) VALUES (${FORTIZAR},1657,'Fortizar',NULL,1), (${RIFTER},25,'Rifter',NULL,1),
        (${LAUNCHER},100,'Standup Anticapital Missile Launcher I',NULL,1),
        (${STRUCTURE_RIG},200,'Standup M-Set Ammunition Rig I',NULL,1),
        (${MARKET_HUB},300,'Standup Market Hub I',NULL,1), (${CLONING_CENTER},300,'Standup Cloning Center I',NULL,1),
        (${EINHERJI},400,'Standup Einherji I',NULL,1), (${FUEL},500,'Nitrogen Fuel Block',NULL,1),
        (${AUTOCANNON},55,'200mm AutoCannon II',NULL,1);
    INSERT INTO dgmAttributeTypes VALUES (14,'hiSlots',1,1), (13,'medSlots',1,1), (12,'lowSlots',1,1),
        (1137,'upgradeSlotsLeft',1,1), (2056,'serviceSlots',1,1);
    INSERT INTO dgmTypeAttributes VALUES (${FORTIZAR},14,NULL,6), (${FORTIZAR},13,NULL,5), (${FORTIZAR},12,NULL,4),
        (${FORTIZAR},1137,NULL,3), (${FORTIZAR},2056,NULL,5), (${RIFTER},14,NULL,4), (${RIFTER},13,NULL,3),
        (${RIFTER},12,NULL,3), (${RIFTER},1137,NULL,3);
    INSERT INTO dgmEffects VALUES (11,'loPower','Low power'), (12,'hiPower','High power'), (13,'medPower','Medium power'),
        (2663,'rigSlot','Rig Slot'), (3772,'subSystem','Sub System'), (6306,'serviceSlot','Service Slot');
    INSERT INTO dgmTypeEffects VALUES (${LAUNCHER},12), (${STRUCTURE_RIG},2663), (${MARKET_HUB},6306),
        (${CLONING_CENTER},6306), (${AUTOCANNON},12);
`)
db.exec(`
    INSERT INTO invCategories VALUES (8,'Charge'), (18,'Drone');
    INSERT INTO invGroups VALUES (600,18,'Combat Drone',1), (700,8,'Projectile Ammo',1);
    INSERT INTO invTypes (typeID, groupID, typeName, raceID, published) VALUES (${WARRIOR},600,'Warrior II',NULL,1),
        (${BARRAGE},700,'Barrage S',NULL,1), (${BARE_STRUCTURE},1657,'Bare Citadel',NULL,1);
    INSERT INTO dgmTypeAttributes VALUES (${BARE_STRUCTURE},14,NULL,3);
`)
db.close()

process.env.SDE_PATH = path

export const STRUCTURE_EFT = [
    '[Fortizar, Home staging]',
    '[Empty Low slot]',
    '',
    '[Empty Med slot]',
    '',
    'Standup Anticapital Missile Launcher I',
    '',
    'Standup M-Set Ammunition Rig I',
    '',
    'Standup Market Hub I',
    'Standup Cloning Center I',
    '[Empty Service slot]',
    '',
    '',
    'Standup Einherji I x6',
    'Nitrogen Fuel Block x500',
].join('\r\n')
