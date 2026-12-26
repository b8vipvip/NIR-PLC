# Test and Benchmark Plan

## 1. Measurement contract

Every run records:
- Run ID, timestamp, software commit, firmware/modem model and version.
- Endpoint hardware/OS, CPU load, memory, temperature and power where measurable.
- Cable path length, topology/branches, wiring information where known, test equipment and connected-load profile.
- PHY rate/counters, link throughput, application bytes delivered, coding and retransmission overhead.
- Traffic direction, packet size/MTU, concurrency, duration, warm-up, and offered load.
- Goodput per direction and aggregate; latency distribution; jitter; packet loss; deadline misses; outage and recovery data.
- Integrity failures and delivered-corrupt-data count.

Use monotonic clocks for local durations. For one-way latency, document clock synchronization accuracy; otherwise report RTT and avoid false precision.

## 2. Comparison groups

Run the same traffic and channel trace through:
A. Native PLC modem behavior without NIR enhancement.
B. Native modem FEC plus baseline selective ARQ.
C. Native modem FEC plus fountain/rateless coding.
D. Native modem FEC plus adaptive hybrid repair (selective ARQ and incremental redundancy where available).

A separate LDPC experiment is valid only when the implementation layer is clear: modem-native LDPC, custom PHY LDPC, or an explicitly experimental software code. Do not count the same FEC twice.

## 3. Simulator matrix

- Clean channel and random independent loss.
- Burst loss with varied burst length and inter-arrival time.
- Correlated errors and reordering.
- Time-varying attenuation/notches.
- Narrowband interference and impulsive-noise traces.
- Endpoint restart, link interruption, queue saturation, and delayed feedback.

Use fixed seeds for regression and multiple independent seeds for statistical comparisons. Report confidence intervals and resource use.

## 4. Home-100 physical matrix

Only use certified isolated PLC equipment and an approved safe setup. Do not modify protective devices or expose mains circuitry.

Profiles:
1. Quiet baseline (minimal connected loads).
2. Typical household load.
3. Mixed switching power-supply loads.
4. Variable-speed appliance load where safe and available.
5. Multiple branch/topology profile.
6. Load transitions during an active transfer.

For each profile:
- Record the wiring topology and exact test arrangement.
- Run one-way A-to-B and B-to-A tests.
- Run simultaneous bidirectional tests.
- Run latency under idle, loaded, and saturated conditions.
- Run file transfers with cryptographic end-to-end verification.
- Repeat runs at different times and after reconnect/restart.
- Capture raw traces/counters where the hardware exposes them.

## 5. Optical reference comparison

Use a direct optical Ethernet link with a named speed profile (initially 1GbE; 10GbE only if relevant). Match:
- Endpoint CPU and software path as closely as practical.
- MTU, packet sizes, offered load, traffic direction and test duration.
- Application protocol and measurement points.
- Simultaneous bidirectional traffic.
- Latency instrumentation and clock method.

Publish the difference between PLC and optical reference. Do not call the result "fiber-class" unless the declared metrics meet the declared tolerance.

## 6. Acceptance and reporting

- Zero corrupted payloads delivered to applications.
- Any failed/incomplete transfer is reported as failure, not silently excluded.
- Retry count, decoding time and memory are bounded.
- Report p50/p95/p99/p99.9 latency, goodput distribution, outage duration and recovery time.
- Report both successful-throughput and deadline-success metrics.
- Include raw machine-readable results and reproducible commands/configurations.
- Document all excluded runs with reasons; never remove outliers without a declared statistical rule.


## Deterministic randomized protocol regression

The software CI suite includes seeded generated cases for:
- Frame round-trips across sequence values, flags, and varied payload lengths.
- Single-bit corruption and truncation rejection.
- Fragment reassembly across randomized chunk sizes, ordering, duplicate delivery, message IDs, and session IDs.
- FEC generation envelope round-trips.

Seeds and iteration bounds are fixed in tests so failures are reproducible. These tests complement, but do not replace, later coverage-guided fuzzing and hardware-derived trace replay.


## Restart, adaptive repair, and observability regression

- Serialize a partial XOR decoder checkpoint through JSON, restore it, then continue decoding to exact source blocks.
- Reject malformed, oversized, unsupported, and non-canonical checkpoint state before accepting it.
- Exercise adaptive repair budgeting using deterministic observations; verify erasure-aware estimates and hard symbol caps in the fountain trial runner.
- Verify structured JSON events redact nested secret fields, bearer/API token patterns, byte buffers, and payload-like fields.
- Checkpoint formats and logs remain software-only research primitives; do not treat them as a security-reviewed persistence or telemetry standard.


## Repeated-run distributions and resource provenance

- Keep one machine-readable case record per seed, including channel configuration and explicit failure reason when a run does not complete.
- Aggregate all run slots; failed/incomplete runs remain counted and are never silently omitted.
- Report sample count, mean, median, p95, minimum and maximum for goodput, delivery ratio, attempt-success ratio, and available per-run p95 latency.
- Report a deterministic percentile-bootstrap 95% confidence interval for mean application goodput, with the bootstrap seed and resample count fixed by the caller.
- Measure wall time, process CPU time and Python traced peak allocations separately. Traced memory is not RSS and does not include native allocations.
- Benchmark report schema version 2 includes per-run resource measurements and named aggregate summaries.


## Build provenance and dependency inputs

- The PEP 517 backend and project build/test tools are pinned in `pyproject.toml`, `requirements-build.txt`, and `requirements-dev.txt`.
- CI emits a deterministic provenance manifest containing the source revision, sorted relative file SHA-256 digests, Python implementation/version, and installed build/test tool versions.
- The manifest excludes timestamps, absolute paths, and environment secrets; CI regenerates it twice and byte-compares the JSON before upload.
- The checked-in requirements files pin the direct project tools; they are not a complete transitive, platform-specific dependency lock.
- Provenance makes inputs traceable but does not prove bit-for-bit reproducible wheel artifacts. That requires separate clean-build hash comparison.


## Clean wheel reproducibility gate

For each supported Python CI job:
- Create two independent source archives from the exact checked-out revision.
- Build each wheel in a separate clean source/output directory using pinned setuptools/wheel versions and a fixed `SOURCE_DATE_EPOCH`.
- Compare SHA-256 digests and fail CI on any difference.
- Upload the matching digest as a separate artifact.

This validates repeatability within the same runner/Python environment only. It does not establish cross-Python, cross-platform, transitive dependency lock, or future toolchain reproducibility.


## Correlated, impulsive, frequency-selective channel regression

- Gilbert–Elliott loss uses a seeded two-state Markov process with separately configured transition and state-conditioned erasure probabilities.
- Impulsive noise uses seeded packet-arrival events, a hard maximum duration in packets, and independently configured drop/corrupt outcomes.
- Frequency-selective/time-varying abstraction requires explicit occupied abstract band indices and applies deterministic per-band periodic attenuation drift against a declared packet-erasure threshold.
- These models operate on packets and abstract bands only. They are not waveform, OFDM, impedance, or calibrated PLC channel models; hardware-derived traces and channel measurements remain required.

## Capability-gated incremental redundancy

- A decoder must explicitly advertise `supports_soft_combining = True` and implement `add_soft_information(bytes)` before the adapter is created.
- Unsupported decoders receive no soft observations.
- The adapter enforces both observation-count and per-observation byte limits.
- The adapter delegates combining semantics to the hardware/decoder implementation; it does not invent LLRs or imply modem-native HARQ support.


## Transport restart and reassembly checkpoint regression

- Checkpoint only incomplete message fragments, session identity, bounded completed-message replay cache, and remaining TTL.
- Never persist monotonic timestamps. Restore rebases remaining TTL onto the new process monotonic clock, so restart cannot extend an incomplete message's original lifetime.
- Restore into a newly constructed empty reassembler. All resource limits and expected session identity come from that receiver instance, not from checkpoint data.
- Validate exact schema/version, IDs, fragment counts/indexes, canonical hex payloads, aggregate message/buffer/in-flight/cache limits, and remaining TTL before committing any state.
- Exercise JSON serialization round-trips, continuation to exact message bytes, duplicate suppression, completion replay suppression, TTL expiry after restart, and transactional rejection of malformed/oversized state.
- Persisted state is untrusted input; use JSON-compatible primitives only and never pickle or executable deserialization.


## Strict trace import and replay-resume regression

- Preserve JSONL trace version 1 while requiring exact header/event fields and contiguous integer indexes (booleans are not integers for protocol metadata).
- Reject duplicate JSON object keys, non-finite JSON constants, unknown fields, malformed corruption metadata, and non-object lines.
- Enforce configurable maximum UTF-8 input bytes and event count before allocating the event list.
- Replay checkpoints contain a version, canonical trace SHA-256 digest, and cursor position. Restore validates all fields and exact trace identity before changing the cursor.
- Exercise resume from a JSON checkpoint, rejection of cross-trace checkpoints, malformed positions/versions, byte/event ceilings, duplicate keys, non-finite metadata, and transactional corruption validation.
- An out-of-range corruption event must not advance the replay cursor, allowing the caller to retry with a compatible packet or reject the trace without losing position.
