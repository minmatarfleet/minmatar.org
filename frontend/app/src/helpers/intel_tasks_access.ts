import { can, type GateContext } from '@helpers/gates'

/** Who marks target structures: fleet commanders, and Strategic FCs. */
export const can_manage_intel_tasks = (gates: GateContext) =>
    can(gates, 'intel.tasks.manage') || can(gates, 'fleets.manage_any')
