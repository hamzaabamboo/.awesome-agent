# Work tick scope and availability

The policy is `shared/work-ticks.local.json`, which is machine-local and ignored by git. Only its two task IDs belong to work-hours scheduling. The task IDs, work project and environment must all match. Personal maintenance, discovery, archival jobs and other machines retain their own schedules.

Conductor and unified Operations retain their existing interval schedules and stay enabled. Each invocation runs `meta/work_ticks.py` with its exact task, project and environment IDs before its original procedure. A zero exit and `allow=true` permit that invocation. `allow=false` skips work without editing schedules. A command failure or malformed result is an incident to report with the exact error, while leaving other work intact. The marker is read only.

The gate uses Japan time, the retained per-task hours, weekends, the clocked-off marker and the official Cabinet Office calendar in `shared/work-holidays.json`. The calendar contains 2026 and 2027, including substitute holidays. Its dates must match the digest in `shared/work-ticks.local.json`. Refresh the data and digest from the recorded official source before coverage expires. An uncovered year, changed dates or unreadable calendar produces an explicit error and denies the invocation.

The former 09:00 ON, 09:30 retry and 20:00 OFF controllers are disabled. Their retired prompts perform no schedule or thread changes. Their former target lists must not be reused. A provider outage may lose the affected invocation, but the next interval remains scheduled and independently checks eligibility. Outside working hours these intervals still incur an agent invocation before skipping work. The gate does not provide provider failover or guarantee a successful worker run.

Work ticks do not reconfigure, interrupt, settle or send messages to unrelated threads as part of time gating. The original worker bodies and their permissions remain authoritative after the gate permits execution. Conductor remains responsible for assignments, while Operations retains its existing read-only and dashboard-specific boundaries.

Verification requires readback of the two enabled interval workers, all three disabled controllers, and unchanged metadata for every other schedule in the inspected projects. Test the gate across work hours, both boundaries, weekends, holidays, clocked-off state, invalid scope, unavailable calendar and recovery. A schedule save alone establishes no completed work.
