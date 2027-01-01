/** The pages under Universe: who may open each one, and the tabs they used to be. */
import { can, type GateContext } from '@helpers/gates'
import { JUMP_PLANNER_PATH } from '@helpers/jump_planner'

export interface UniverseAccess {
    structures?:    boolean;
    timers?:        boolean;
    moons?:         boolean;
    affiliations?:  boolean;
}

export const universe_access = (gates: GateContext): UniverseAccess => ({
    structures: can(gates, 'universe.structures'),
    timers: can(gates, 'structures.timers.view'),
    moons: can(gates, 'moons.view'),
    affiliations: can(gates, 'intel.standings') || can(gates, 'intel.affiliations'),
})

/** Until January 2027 these were hash tabs of /universe/. */
export const OLD_UNIVERSE_TABS = {
    locations: '/universe/locations/',
    structures: '/universe/structures/',
    timers: '/universe/timers/',
    moons: '/universe/moons/',
    jumps: JUMP_PLANNER_PATH,
}
