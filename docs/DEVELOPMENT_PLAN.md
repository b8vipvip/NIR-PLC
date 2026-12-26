# NIR-PLC Development Plan

This is the implementation roadmap tracked by the main progress issue. Work should be delivered in small batches of 3-5 related engineering items, each with tests and evidence. Update the main issue after each batch; split substantial work into focused issues and link them back to the main issue.

## Milestone 0 — Project foundation and requirements

**Goal:** Establish reproducible engineering practices before protocol implementation.

Work packages:
1. Define glossary and measurement contract: PHY rate, link throughput, application goodput, one-way latency, RTT, jitter, availability, deadline miss, repair overhead.
2. Define supported OS/runtime and repository layout after evaluating SDK/toolchain constraints.
3. Add CI for formatting, static analysis, unit tests, type checks, dependency/security scanning where practical; pin build/test tools and publish deterministic source/build provenance.
4. Add versioned configuration and deterministic test seeds.
5. Create architecture decision records (ADRs) for PHY selection, language/runtime, packet format, and reliability strategy.

Acceptance:
- Clean checkout builds and runs tests.
- Benchmark output has machine-readable JSON plus human-readable summary.
- No performance claim lacks a reproducible test definition.
- Each CI build publishes a manifest identifying its source revision and hashed inputs.
- CI compares two clean wheel builds within each supported Python environment; cross-platform reproducibility and a full transitive lock remain open.

## Milestone 1 — Channel simulator and coding baseline

**Goal:** Compare reliability strategies without hardware safety or availability constraints.

Work packages:
1. Implement channel interface and deterministic seeded channel simulator.
2. Implement packet framing, sequence/generation IDs, CRC, duplicate detection, bounded buffers.
3. Implement baseline selective ARQ with bounded retries and timeout.
4. Integrate or prototype fountain coding (RaptorQ/LT) behind a common FEC interface.
5. Implement trace format and burst-loss/impulsive-noise replay, seeded correlated-loss and time-varying frequency-selective packet abstractions.
6. Add benchmark harness for goodput, recovery probability, decode CPU/memory, latency, and overhead; retain every seed/outcome and report repeated-run distributions with deterministic confidence intervals.
7. Add property-based and fuzz tests for malformed frames, decoder state, and loss/reordering.

Acceptance:
- Same seed and configuration produce reproducible results.
- Baseline ARQ and rateless strategies can be compared on identical channel traces.
- Decoder never emits data that fails integrity checks.
- Reports include confidence intervals and repeated-run distributions, not only a best run; failed/incomplete runs remain explicit.
- Resource measurements distinguish process CPU time and Python traced allocations from total RSS or PHY performance.

## Milestone 2 — PLC PHY survey and Home-100 baseline

**Goal:** Establish what the physical medium and available modems can actually deliver.

Work packages:
1. Build a capability matrix for available G.hn and HomePlug AV2 evaluation platforms.
2. Document SDK/API access, diagnostics, supported bands, MIMO, FEC, MAC behavior, and certification.
3. Implement the first `nir_phy` adapter against a supported development kit.
4. Capture PHY counters and channel diagnostics where the platform exposes them.
5. Define and document safe Home-100 topology and repeatable load profiles.
6. Measure unmodified baseline throughput, simultaneous bidirectional throughput, latency distributions, outages, and stability.
7. Store anonymized trace metadata and raw measurement provenance.

Acceptance:
- Two endpoints establish a bidirectional link through the approved test setup.
- Baseline reports distinguish PHY rate from application goodput.
- At least quiet, typical-load, and mixed-load scenarios are repeated and documented.
- Electrical safety and applicable compliance review are complete before physical tests.

## Milestone 3 — NIR reliability and adaptive link

**Goal:** Demonstrate whether the NIR layer improves delivered data under measured channel conditions.

Work packages:
1. Integrate end-to-end integrity and bounded transfer windows.
2. Add link feedback, selective repair, and adaptive redundancy controller.
3. Benchmark fountain coding against selective ARQ and modem-native FEC.
4. Add capability-gated incremental redundancy/soft-combining interface; forward soft information only when the decoder explicitly supports it.
5. Add session resume, checkpointing, duplicate suppression, and bounded reconnect.
6. Add telemetry for coding overhead, decode time, repair count, deadline misses, and corruption rejection.
7. Run A/B tests using identical captured channel traces and then hardware-in-loop tests.

Acceptance:
- Zero corrupted payloads are delivered in the test suite.
- NIR's benefit is demonstrated on a declared channel profile with raw data and reproducible commands.
- No universal improvement claim is made if a scheme loses on some profiles.
- Retry and decode resource budgets are bounded.

## Milestone 4 — High-throughput PHY, MIMO and acceleration feasibility

**Goal:** Determine whether the medium and hardware can approach the chosen optical reference.

Work packages:
1. Profile PHY, MAC, host CPU, memory copies, queues, and coding bottlenecks.
2. Quantify available spectrum, channel transfer function, noise floor, and achievable capacity under permitted emission limits.
3. Evaluate modem platforms with wider bandwidth, MIMO/spatial diversity, and higher supported PHY rates.
4. Prototype FPGA/SoC acceleration only for measured bottlenecks.
5. Evaluate synchronization, adaptive bit loading, multicarrier allocation, and impulse-noise mitigation.
6. Compare actual simultaneous bidirectional goodput against a 1GbE optical reference; investigate 10GbE only if capacity evidence supports it.
7. Publish a feasibility report with explicit go/no-go decision.

Acceptance:
- The link's capacity budget supports the target before implementation claims are made.
- Simultaneous bidirectional application goodput is measured, not inferred from a single-direction test.
- FPGA/PHY changes show measured improvement over a documented baseline.
- Regulatory and coexistence constraints remain satisfied.

## Milestone 5 — Integrated Home-100 prototype

**Goal:** Deliver a reproducible end-to-end two-node prototype.

Work packages:
1. Integrate PHY adapter, link controller, NIR reliability, transport, security, and CLI.
2. Add install/configuration/diagnostics and safe failure states.
3. Add long-duration and restart/reconnect tests.
4. Add simultaneous bidirectional traffic and mixed application workloads.
5. Run 24-hour soak tests and repeated topology/load profiles.
6. Produce a versioned benchmark report and known-limitations document.
7. Prepare release artifacts and operator documentation.

Acceptance:
- All release tests pass on clean environments.
- No unverified data is delivered.
- Sustained throughput, latency, availability, and resource use meet the declared release profile.
- Safety/compliance prerequisites are documented and satisfied for the test hardware.

## Milestone 6 — Scale-up and multi-hop feasibility

**Goal:** Evaluate whether results generalize beyond the initial 100 m scenario.

Work packages:
1. Test longer cable paths and additional branches in a controlled lab.
2. Characterize repeaters/bridges and multi-hop scheduling.
3. Measure cumulative latency, capacity sharing, and reliability per hop.
4. Evaluate cross-phase coupling only with certified equipment and qualified procedures.
5. Develop topology discovery and link-quality maps.
6. Publish distance/topology envelope and go/no-go criteria.

Acceptance:
- Each scale-up claim is tied to a documented topology and test method.
- No extrapolation from Home-100 to kilometers without measurements.

## Delivery rules

- Each implementation batch contains 3-5 related items.
- Each batch includes unit/integration tests and updates this roadmap/checklist.
- CI failures must be fixed before merge; do not bypass required checks.
- Prefer small PRs based on the latest `main`; resolve conflicts and preserve existing work.
- Update the main progress issue with completed items, commits/PRs, CI status, evidence, blockers, and next batch.
- Close a task issue only when acceptance criteria and evidence are linked.
- Hardware field validation is a later gate; software simulation and CI should progress independently.
