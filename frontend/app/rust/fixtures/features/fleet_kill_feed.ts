import type { FleetKillmail, FleetKills } from '@helpers/api.minmatar.org/fleets'

const killmail = (id: number, outcome: FleetKillmail['outcome'], ship: string, type_id: number, pilot: string, isk: number): FleetKillmail => ({
    killmail_id: id,
    killmail_time: `2026-12-22T19:2${id % 10}:00Z`,
    outcome,
    solar_system_id: 30003069,
    solar_system_name: 'Siseide',
    victim_ship_type_id: type_id,
    victim_ship_name: ship,
    victim_character_id: null,
    victim_character_name: pilot,
    isk_value: isk,
    fleet_pilots: 6,
    is_capsule: false,
})

/** Two kills and a loss in Siseide; every pilot is invented. */
export const fleet_kills: FleetKills = {
    fleet_id: 501,
    tracked: true,
    isk_destroyed: 310_000_000,
    isk_lost: 42_000_000,
    ships_destroyed: 2,
    pods_destroyed: 0,
    ships_lost: 1,
    pods_lost: 0,
    killmails: [
        killmail(9001, 'kill', 'Omen', 2006, 'Varen Dass', 60_000_000),
        killmail(9002, 'loss', 'Rupture', 629, 'Mara Kesh', 42_000_000),
        killmail(9003, 'kill', 'Zealot', 12003, 'Ilen Torv', 250_000_000),
    ],
}
