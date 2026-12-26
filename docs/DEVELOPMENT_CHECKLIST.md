# NIR-PLC Development Checklist

Use this checklist in implementation issues and pull requests. Check an item only when code, tests, and evidence are committed. The merged software baseline passed Ruff lint, Ruff format, and pytest on Python 3.11 and 3.12; subsequent branch changes still require their own CI run.

## Repository and engineering foundation
- [x] Record provisional Python software-baseline and hardware-neutral PHY decision in ADR 0001.
- [x] Establish initial Python package layout and public module interfaces (provisional; hardware SDK review remains open).
- [x] Add Ruff formatter/linter, pytest runner, and GitHub Actions CI workflow (merged baseline passed Python 3.11/3.12).
- [x] Pin pytest and Ruff development-tool versions.
- [x] Pin the PEP 517 setuptools backend and checked-in build/development tool requirements.
- [x] Generate deterministic source/config SHA-256 provenance and upload it from CI.
- [ ] Add a complete transitive dependency lock across supported platforms; current requirements files pin project build/test tools only.
- [x] Compare two clean wheel builds from the same source revision with a fixed SOURCE_DATE_EPOCH and publish matching SHA-256 evidence per Python CI job.
- [x] Add strict versioned ProtocolConfig parsing, JSON Schema v1, deterministic serialization, and validated reassembler/ARQ factories.
- [x] Add structured JSON event logging with recursive sensitive-key, token-pattern, and payload redaction.
- [x] Add versioned JSON benchmark report with per-run seed/configuration, repeated-run distributions, deterministic bootstrap confidence intervals, and resource provenance.

## Protocol core
- [x] Define initial versioned frame header and payload format.
- [x] Add a 64-bit transport session identifier and bind each reassembler to one expected session.
- [x] Add a 32-bit FEC generation identifier to symbol envelopes and reject stale-generation symbols.
- [x] Define/test StopAndWaitARQ unsigned 32-bit sequence wrap from 0xffffffff to 0.
- [x] Implement bounded MTU-sized message fragmentation and out-of-order reassembly.
- [x] Bound message size, fragment count, in-flight messages and aggregate reassembly memory.
- [x] Implement frame CRC32 validation.
- [x] Add initial sequence-based duplicate suppression in the windowed ARQ simulator.
- [x] Reject conflicting duplicate fragments and inconsistent fragment metadata.
- [x] Expire incomplete assemblies after a configurable monotonic deadline and release all buffered memory.
- [x] Ensure duplicate fragments do not refresh the assembly lifetime.
- [x] Reject cross-session fragments before reserving reassembly state; scope replay suppression to the receiver session.
- [x] Reject stale FEC generation symbols before decoder delivery.
- [x] Add malformed-frame, expiry, replay and resource-boundary unit tests.
- [x] Add deterministic seeded randomized/property-style tests for frame round-trips, bit corruption, truncation, fragment permutations/duplicates, and generation envelopes; coverage is bounded and reproducible (no external property-testing dependency).

## Reliability and coding
- [x] Define structural FEC encoder/decoder/strategy contracts with wire-ready symbol bytes.
- [x] Implement bounded stop-and-wait ARQ software baseline.
- [x] Implement bounded windowed selective-repeat ARQ simulation with separate forward/reverse channels and ACK-loss retry.
- [x] Prototype experimental GF(2) XOR random-linear encoder/decoder (not RaptorQ and not production FEC).
- [x] Add a finite-symbol-budget fountain recovery experiment over the packet impairment simulator.
- [x] Add initial application goodput, delivery-ratio, attempt success ratio and latency percentile calculations.
- [x] Add deterministic strategy identity, decode outcome, symbol overhead and seeded ARQ/FEC recovery comparison; CPU/memory microbenchmarks remain open.
- [x] Add seeded burst-loss and corruption test cases.
- [x] Add deterministic adaptive redundancy budgeting from decoder rank and observed erasure ratio, with a hard repair-symbol cap.
- [x] Define optional soft-information decoder capability and bounded incremental-observation adapter; no modem support is assumed.
- [x] Test that corrupted frames are rejected and incomplete generations are not delivered.
- [x] Add versioned JSON-compatible XOR decoder checkpoint/restore with strict untrusted-state validation and bounded dimensions.

## Simulator and trace replay
- [x] Define versioned packet-outcome JSONL trace format and metadata version.
- [x] Implement deterministic seeded packet-level loss/corruption channel.
- [x] Implement packet burst-loss model.
- [x] Add seeded Gilbert–Elliott correlated-loss and bounded impulsive-noise packet models; measured hardware traces remain open.
- [x] Add explicit packet-level frequency-selective/time-varying attenuation abstraction; waveform calibration and measured PLC channel response remain open.
- [x] Implement deterministic packet outcome trace replay.
- [x] Enforce strict, byte/event-bounded JSONL trace import and trace-digest-bound replay checkpoint/restore.
- [x] Publish simulator assumptions and limitations in module documentation.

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
