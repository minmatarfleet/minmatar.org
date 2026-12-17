import { can, type GateContext } from '@helpers/gates'

/** Who posts and cancels intel tasks and marks targets: fleet commanders, and Strategic FCs. */
export const can_manage_intel_tasks = (gates: GateContext) =>
    can(gates, 'intel.tasks.manage') || can(gates, 'fleets.manage_any')
