# NIR-PLC Development Checklist

Use this checklist in implementation issues and pull requests. Check an item only when code, tests, and evidence are committed.

## Repository and engineering foundation
- [ ] Select language/runtime based on PLC SDK and performance constraints; record ADR.
- [ ] Establish package layout and public module interfaces.
- [ ] Add formatter, linter, static/type checks, unit-test runner, and CI workflow.
- [ ] Add dependency pinning and reproducible build instructions.
- [ ] Add configuration schema, versioning, and validation.
- [ ] Add structured logging with secrets/data redaction.
- [ ] Add benchmark result schema (JSON) and report renderer.

## Protocol core
- [ ] Define versioned frame header and payload format.
- [ ] Define endpoint/session/generation identifiers and sequence number rules.
- [ ] Implement MTU/fragmentation/reassembly and bounded buffers.
- [ ] Implement CRC checks and duplicate/reorder handling.
- [ ] Implement explicit delivery/deadline status and timeout semantics.
- [ ] Add malformed-frame, boundary, fuzz, and property-based tests.

## Reliability and coding
- [ ] Define common FEC/reliability interface.
- [ ] Implement selective ARQ baseline with bounded retries.
- [ ] Prototype fountain-code encoder/decoder behind the interface.
- [ ] Benchmark code rate, overhead, decode success, CPU, memory, and latency.
- [ ] Add burst-loss and correlated-error test cases.
- [ ] Add adaptive redundancy from receiver feedback.
- [ ] Add optional incremental redundancy/soft combining only when supported.
- [ ] Prove that corrupted or incomplete payloads are never delivered.
- [ ] Add checkpoint/resume and bounded recovery after endpoint restart.

## Simulator and trace replay
- [ ] Define versioned channel trace format and metadata requirements.
- [ ] Implement deterministic seeded loss/error channel.
- [ ] Implement burst/impulsive noise and correlated-loss models.
- [ ] Implement frequency-selective/time-varying channel abstraction.
- [ ] Implement trace replay and deterministic regression fixtures.
- [ ] Publish simulator assumptions and limitations.

## PHY integration
- [ ] Compare G.hn and HomePlug AV2-class development platforms.
- [ ] Record bands, bandwidth, PHY rate, MIMO, FEC, MAC, diagnostics, SDK and certification.
- [ ] Define narrow PHY adapter/capability discovery API.
- [ ] Implement first vendor adapter using supported SDK only.
- [ ] Collect PHY/link counters and channel quality telemetry.
- [ ] Keep modem-native FEC distinct from application reliability coding.
- [ ] Document bidirectional/duplex scheduling behavior.

## Home-100 hardware validation
- [ ] Approve a safe, isolated, certified test setup and qualified operating procedure.
- [ ] Document the actual cable path, branches, topology, and test loads.
- [ ] Define quiet, typical, and mixed-load test profiles.
- [ ] Establish unmodified PLC baseline.
- [ ] Measure one-way and simultaneous bidirectional application goodput.
- [ ] Measure latency percentiles, jitter, loss, outage duration, recovery time, and availability.
- [ ] Repeat tests and retain provenance/raw data.
- [ ] Verify end-to-end hashes and zero corrupt delivery.
- [ ] Run long-duration/thermal/resource tests.
- [ ] Review EMC, coexistence, electrical safety, and local regulatory requirements.

## High-throughput research
- [ ] Quantify channel capacity and permitted spectrum before choosing a rate target.
- [ ] Compare against a named optical Ethernet reference under equivalent load.
- [ ] Profile CPU, memory, queueing, PHY, and coding bottlenecks.
- [ ] Evaluate wider-band PHY and MIMO where topology supports it.
- [ ] Prototype FPGA/SoC acceleration only with profiling evidence.
- [ ] Measure net gain after all overhead and power costs.
- [ ] Publish go/no-go decision for 1GbE-class and 10GbE-class targets.

## Release readiness
- [ ] Clean build and all CI checks pass.
- [ ] Protocol compatibility/versioning documented.
- [ ] Security: authenticated encryption, replay protection, key lifecycle and secure update reviewed.
- [ ] Failure behavior, retry limits, reconnect and data integrity tested.
- [ ] Benchmark report includes distributions and limitations.
- [ ] Safety/compliance status and approved hardware setup documented.
- [ ] Release notes, known issues, and reproducible test instructions published.
