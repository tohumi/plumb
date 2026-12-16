# Worksheets & Specialist Delegation Prompts

Load this reference when running a **Standard** or **Deep** investigation with a remaining budget miss, or when delegating work to specialist subagents.

## Lower-Bound Worksheet (Stage 1)

For each dominant stage of a remaining miss, record:
**necessary work | actual work | unit cost | optimistic lower bound | measured cost | confidence | cheapest falsifying experiment**.

| Resource | Estimate | Common hidden multiplier |
| --- | --- | --- |
| CPU | Necessary cycles ÷ effective cycles/s | Repeated parsing, dispatch, conversions |
| Memory bandwidth | Total bytes read/written ÷ sustained bandwidth | Copies, zeroing/init, write amplification |
| Cache / memory latency | Dependent miss-chain length × miss latency | Pointer chasing, sparse layouts, poor locality |
| Managed memory | Allocation rate, surviving bytes, scanned references, GC frequency | Temporary graphs, closures/options, retained storage |
| Manual ownership | Allocation/refcount traffic, fragmentation, reclamation delay | Shared owners, per-item malloc, deferred destruction |
| Database | Sequential RTTs + execution + transfer/decode | N+1 queries, over-fetching, locks, disk spills |
| Serialization | Required bytes ÷ measured processing rate | Intermediate AST/objects, libc format/scan, escaping |
| Synchronization | Arrival rate × serialized hold time | Queueing, lock convoys, retries |
| Build / pipeline | `max(critical path, total work ÷ effective workers)` | Broad invalidations, duplicated setup, nested parallelism |
| Frontend | Critical network chain + blocking main-thread work | Hydration, forced layout, redundant DOM writes |

**Combination rules:**
- Add sequential dependencies; take `max(...)` of overlapping bounds. Never add CPU time to elapsed wall time for the same work. Use measured sustainable rates, not peak spec numbers.
- **Amdahl bound:** accelerating a fraction `f` of runtime by factor `s` yields at most `1 / ((1 - f) + f / s)` end-to-end. A component taking 20% of total time cannot yield more than 1.25× overall even if reduced to zero.
- **External / out-of-scope floor (`1 - f`):** when an unmodifiable dependency, validator or interface boundary sits on the critical path, record it as its own row with the exact Amdahl ceiling it imposes and the minimal interface or scope change required to break that ceiling.
- State explicitly whether a proposal **removes work**, **moves work elsewhere**, **defers work** (shifting latency to first use), or **runs the same work faster**.
- Mark every estimate as an estimate; when an input is unknown, name the smallest measurement that resolves it.

---

## Specialist Prompts & Coordination (Stage 4)

Use one **Integration Owner** to maintain the shared contract, baseline and cross-cutting types. Partition implementation work only along clean boundaries; resolve conflicting proposals with the cheapest discriminating experiment.

- **Cost-model specialist (read-only):**
  > Read-only. Analyze `[operation, revision, workload, profile, limits]`. Default to rejection: which budget does the measured simple path miss? Bound the incremental end-to-end gain of `[candidate]` from unavoidable work, critical dependencies, data movement and peak live state. Reject disproportionate upkeep even if faster. Return a unit-checked cost table, realistic range, assumptions, dominant uncertainty, cheapest falsifying experiment and verdict.
- **Narrow hardware / runtime specialist (read-only):**
  > Read-only. Investigate only `[cache locality / allocator / GC / SQL RTT / synchronization / serialization / build scheduling]`. Trace the producer-to-consumer path. Quantify bytes, operations, waits, lifetimes or concurrency. Compare `[simple baseline]` and `[candidate]` under representative and adverse workloads. Return the crossover point, correctness risks, smallest discriminating experiment and source locations. Separate measurements from inference.
- **Implementation specialist:**
  > Own `[files and interfaces]`. Preserve `[observable behavior, security, resource and compatibility contracts]`. Do not change `[shared interfaces and non-goals]`. Address `[measured bottleneck]` within `[budget]`. Implement the smallest justified change and directly affected assertions. If the solution requires cross-owner changes or contradicts the cost model, report immediately. Return complexity before/after, affected consumers, remaining risks and checks required by the integration owner.
- **Independent adversarial auditor (fresh read-only context):**
  > Fresh read-only context. Review `[baseline -> integrated revision]` against `[contract and oracle]`. Trace changes from producers through persistence, dispatch and caches to consumers. Check agent-specific traps (unmeasured static claims, workload overfitting, cross-run caching, async ordering/error bugs). For each introduced defect give `file:line`, smallest failing input, sequence or interleaving, impact and minimal correction. Separately flag semantic disagreements and self-inflicted complexity: which failures and upkeep disappear with the layer, and what budget would removal break? Distinguish verified findings from open questions.
