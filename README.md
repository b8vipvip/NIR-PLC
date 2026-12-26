# NIR-PLC

NIR-PLC is a research and engineering project for high-reliability, high-throughput bidirectional communication over existing power-line wiring.

## Product vision

The long-term objective is **fiber-class user experience over power lines**: high sustained useful throughput, full-duplex operation, low latency and jitter, strict end-to-end integrity, and predictable recovery under realistic channel variation.

"Fiber-class" is a research target, not a demonstrated capability or a guarantee. The project must report measured application goodput, latency distributions, availability, retransmission/repair overhead, and energy/spectral constraints. PHY line rate must never be presented as application throughput.

## First implementation scenario: Home-100

The first physical validation scenario is a 100 m household power-line path with two symmetric endpoints. Tests must use appropriately certified, isolated PLC evaluation hardware and a safe test setup. No exposed mains coupling circuits, bypassing protective devices, or unsafe household wiring modifications are in scope.

## Core engineering principles

1. Measure the channel and establish a reproducible baseline before claiming improvements.
2. Separate PHY capacity from link-layer throughput and application goodput.
3. Keep PHY, link adaptation, reliability coding, transport, and application interfaces modular.
4. Use mature PLC PHY implementations as baselines before attempting a custom PHY.
5. Treat fountain/rateless coding, LDPC, incremental redundancy, and soft combining as hypotheses to benchmark, not guaranteed gains.
6. Never deliver unverified data: CRC at appropriate framing layers and end-to-end cryptographic hashes are required.
7. Report performance distributions and failure cases; do not hide outages behind unlimited retries.
8. Keep electrical safety, EMC/regulatory compliance, coexistence, and thermal constraints as release gates.

## Documentation

- [Technical architecture and research plan](docs/TECHNICAL_ARCHITECTURE.md)
- [Development roadmap](docs/DEVELOPMENT_PLAN.md)
- [Development checklist](docs/DEVELOPMENT_CHECKLIST.md)
- [Test and benchmark plan](docs/TEST_AND_BENCHMARK_PLAN.md)
- [ADR 0001: Python software baseline and hardware-neutral PHY boundary](docs/adr/0001-python-software-baseline.md)
- [Protocol configuration example](config/protocol.example.json)
- [Protocol configuration JSON Schema v1](schemas/protocol-config.v1.schema.json)

## Trace replay restart

Packet-outcome JSONL import is strict and bounded by UTF-8 byte and event-count limits. Replay cursors can be checkpointed as versioned JSON and are bound to the canonical trace SHA-256 digest; restoring against another trace or an invalid cursor is rejected without changing replay state. A malformed corruption event does not consume a cursor position.

## Transport restart

The bounded message reassembler supports versioned JSON-compatible checkpoint/restore of incomplete fragments and the completed-message replay cache. It stores remaining TTL rather than process-local monotonic timestamps and restores only into an empty receiver whose session and resource limits are explicitly configured. Restore validates all persisted fields before mutating state.

## Software channel research

The simulator includes seeded Gilbert–Elliott correlated loss, bounded impulsive-noise events, and a time-varying frequency-selective packet abstraction. The latter requires explicit abstract occupied-band indices and is not a waveform or calibrated PLC model. Optional soft-information forwarding is exposed only when a decoder explicitly advertises support and is protected by observation and byte budgets.

## Build provenance

CI also builds two clean wheels from the same source revision with a fixed archive epoch and compares their SHA-256 digests. The comparison is scoped to the same runner and Python version; cross-platform and cross-Python reproducibility remain unproven.

CI uploads a deterministic `build-provenance.json` artifact for each supported Python version. It records source revision, relative source/config hashes, and tool/runtime versions. The direct build/test tool pins are in `requirements-build.txt` and `requirements-dev.txt`; a complete transitive lock and bit-for-bit wheel reproducibility remain separate engineering gates.

## Initial milestone sequence

- M0: Requirements, threat/safety model, measurement definitions, repository/CI baseline.
- M1: Software channel simulator and reproducible coding benchmarks.
- M2: Mature PLC PHY evaluation and Home-100 baseline measurements.
- M3: Reliability adaptation over a real PLC link.
- M4: High-throughput PHY/MIMO/FPGA feasibility experiments.
- M5: Integrated Home-100 prototype and independent repeatability validation.
- M6: Scale-up feasibility study for longer wiring, branches, and multi-hop networks.

## Current software baseline

The initial branch contains CRC-protected framing, deterministic packet impairment simulation, bounded stop-and-wait and selective-repeat ARQ simulation, session-scoped bounded message fragmentation/reassembly with duplicate/conflict handling, session-scoped transport, generation-tagged pluggable FEC strategy contracts with a GF(2) XOR fountain adapter, JSONL packet-outcome trace replay, application-level metrics, and version 2 JSON benchmark reports with repeated-run distributions and confidence intervals, wall/CPU/traced-memory provenance, resumable validated FEC decoder checkpoints, bounded adaptive repair budgeting, and structured redacted JSON events. These are software research primitives, not a physical PLC implementation.

## Status

Research plan and first software baseline are in progress. No optical-fiber-class performance has yet been demonstrated. All numerical targets in the roadmap are engineering gates to validate or revise with measured evidence.
