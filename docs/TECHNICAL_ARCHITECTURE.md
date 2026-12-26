# NIR-PLC Technical Architecture

## 1. Mission and measurable meaning of "fiber-class"

The long-term goal is a power-line communication system whose **measured application experience** can be compared with an explicitly named optical Ethernet reference. "Fiber-class" is not a single number and must not be claimed from PHY headline rates.

Every benchmark must report:
- Application goodput in each direction and aggregate, both one-way and simultaneous bidirectional.
- PHY rate, MAC/link throughput, protocol overhead, FEC overhead, retransmission/repair overhead, and application goodput separately.
- RTT and one-way latency where clock synchronization permits: median, p95, p99, p99.9, maximum, and sample count.
- Jitter, packet loss, deadline miss ratio, outage duration, recovery time, and availability.
- Bit/frame error statistics, integrity failures, and delivered-corrupt-data count (release target: zero).
- CPU/FPGA utilization, memory, power consumption, temperature, spectrum occupancy, and test topology.

The reference profile must be named in each report, e.g. 1GbE full-duplex optical Ethernet or 10GbE optical Ethernet. Compare equivalent MTU, traffic direction, endpoint load, measurement interval, and application layer. A 1Gbps PHY rate is not 1Gbps application goodput.

### Provisional performance gates (to validate, not promises)

| Gate | Home-100 engineering objective | Evidence required |
|---|---|---|
| Baseline | Reproducible stable link and complete telemetry | Repeated tests across quiet and loaded channel conditions |
| H1 | >=100 Mbps sustained application goodput in each direction under the declared reference load | 30-minute simultaneous bidirectional test; publish p50/p95/p99 |
| H2 | >=1 Gbps aggregate application goodput, then investigate >=1 Gbps per direction | Demonstrate without excluding difficult but valid household channel conditions |
| H3 | Latency/jitter and availability comparable to the selected optical Ethernet reference under the same traffic profile | Side-by-side test with synchronized endpoints |
| Stretch | 10GbE-class application throughput | Requires a demonstrated channel capacity and implementation budget; no assumption that household wiring can support it |

Targets must be revised based on channel measurements, available spectrum, regulatory limits, and hardware capabilities. Failure to meet a gate must be reported, not hidden by changing the measurement definition.

## 2. Scope and safety boundary

Initial scenario: two symmetric endpoints communicating over an approximately 100 m household wiring path, with documented topology, branch lengths, cable type where known, breaker/RCD configuration, and connected loads.

All mains-connected experiments must use certified, appropriately isolated PLC evaluation hardware and an electrically safe test arrangement operated by qualified personnel. Do not build exposed mains coupling circuits, bypass breakers/RCDs, alter protective earth, defeat safety interlocks, or modify household wiring for convenience. The software simulator must be the default development environment.

EMC, conducted/radiated emissions, coexistence with radio services, electrical safety, thermal behavior, and applicable local regulations are release gates.

## 3. Layered architecture

### A. Physical layer (PHY)
- First evaluate established PLC PHY options and development kits, including ITU-T G.hn and HomePlug AV2-class platforms where available.
- Record supported bands, channel bandwidth, modulation/coding, MIMO support, transmit power controls, coexistence behavior, vendor SDK access, diagnostics, and regulatory certifications.
- Do not assume PHY interoperability between standards or vendors.
- Long-term research: multicarrier modulation, adaptive bit loading, channel estimation, robust synchronization, impulse-noise handling, MIMO/spatial diversity where wiring topology supports it, and FPGA/SoC acceleration.
- A custom PHY is a later research branch, only after measured evidence shows a material limitation in available platforms.

### B. Link adaptation and MAC
- Expose channel quality and modem counters through a stable adapter interface.
- Implement rate adaptation, robust-mode fallback, bounded retry, queue management, scheduling, and fairness.
- Evaluate coexistence and medium access before claiming simultaneous full-duplex operation; the system may be bidirectional without being physically full-duplex at the same instant.
- Keep vendor-specific control behind adapters.

### C. Reliability enhancement (NIR)
- Compare baseline modem FEC with link ARQ, selective retransmission, incremental redundancy/HARQ-like operation where supported, and cross-packet rateless coding.
- Evaluate LDPC only where supported by the PHY or a feasible custom implementation. Avoid blindly stacking application-level LDPC on top of modem FEC.
- Benchmark RaptorQ/LT-style fountain coding for burst loss and multi-packet recovery against simpler selective ARQ and hybrid schemes. Rateless coding is optional and must justify its throughput/latency cost.
- Use soft information/LLR combining only when the modem exposes calibrated soft bits or the custom receiver owns the PHY.
- Use bounded decoding windows, explicit memory/CPU budgets, 64-bit transport session identifiers, 32-bit FEC generation identifiers, duplicate suppression, and expiry. FEC symbols carry their generation ID; stale-generation symbols are rejected before decoder delivery.
- Adapt redundancy from measured delivery feedback, not prediction of future interference.
- Never promise recovery when information is insufficient or the channel is unavailable.

### D. Integrity and security
- Frame-level CRC for rapid error detection; end-to-end cryptographic hash (e.g. SHA-256) for object/file integrity.
- Authenticated session establishment, replay protection, key rotation, and encrypted payloads before production use.
- Integrity failure means reject and request repair; never pass unverified bytes to the application.
- Define threat model and secure update process before field deployment.

### E. Transport and application
- Provide a stable bidirectional endpoint API independent of modem vendor.
- Scope fragment reassembly and replay suppression to a 64-bit session identifier carried in fragment metadata; reject frames from any other session before allocating state.
- FEC symbol envelopes carry a 32-bit generation identifier, independent of the 32-bit frame sequence number, so delayed symbols cannot be mixed across generations.
- Stop-and-wait sequence numbers use unsigned 32-bit wraparound; retries retain the same sequence until delivery succeeds.
- Support reliable streams and datagrams with explicit deadlines/QoS classes.
- Separate delivery success from deadline success; bound retries and expose timeout/outage status.
- Include flow control, congestion/backpressure, reconnect/session resumption, and durable transfer checkpoints.

## 4. Versioned runtime configuration

`ProtocolConfig` is the validated software-runtime boundary. Schema version 1 covers the transport session, frame/message/reassembly bounds, monotonic assembly deadline, and ARQ retry/window limits. Parsing rejects unknown fields, unsupported schema versions, booleans masquerading as integers, and out-of-range values. Runtime factories construct the configured reassembler and selective-repeat simulator. This configuration is for reproducible research and is not a production security policy.

## 5. Proposed module boundaries

- `nir_core`: packet/generation model, framing, sequence numbers, checksums.
- `nir_fec`: structural encoder/decoder/strategy contracts using opaque wire-ready symbols; adapters isolate algorithm-specific symbol formats. Benchmarks report strategy identity, decode outcome, and redundancy separately from PHY metrics.
- `nir_link`: link state, adaptation, retransmission policy, queueing and scheduling.
- `nir_phy`: hardware abstraction, vendor adapters, modem counters and capability discovery.
- `nir_transport`: reliable stream/datagram APIs, sessions, deadlines and reconnect.
- `nir_security`: authenticated sessions, replay protection, key handling.
- `nir_sim`: reproducible channel/noise/loss models and trace replay.
- `nir_bench`: goodput, latency, jitter, loss, availability, CPU and power reports.
- `nir_tools`: endpoint CLI, diagnostics, trace capture and report export.

Language and runtime choices should be finalized after the first simulator and hardware SDK survey. Prefer a portable core with a narrow C ABI or well-defined IPC boundary if Python is used for orchestration.

## 5. Channel model and Home-100 characterization

The simulator must support deterministic seeded scenarios and trace replay:
- Frequency-selective attenuation and notches.
- Time-varying channel response and impedance changes.
- Background colored noise.
- Narrowband interferers.
- Impulsive/burst noise with configurable amplitude, duration, and arrival distribution.
- Packet erasures, burst losses, bit errors, and correlated errors.
- Branches and topology changes represented as parameterized channel profiles.

Simulated channel models are for controlled comparisons only. They are not substitutes for measured traces from real PLC hardware. Every real trace needs timestamp, sampling/measurement method, device/firmware version, topology, connected-load notes, and privacy/safety review.

## 6. Hardware strategy

1. Begin with certified PLC evaluation kits and their supported SDKs; do not design mains coupling hardware in the first software milestone.
2. Use Linux SBC/PC endpoints for orchestration, storage, transport, and benchmarks.
3. Add FPGA/SoC acceleration only after profiling identifies a compute bottleneck or custom PHY requirement.
4. Keep endpoint hardware replaceable through `nir_phy` adapters.
5. Validate clocks, timestamp accuracy, thermal limits, power budgets, and long-duration stability.

## 7. Key technical risks

| Risk | Why it matters | Mitigation / evidence |
|---|---|---|
| Insufficient channel capacity | Coding cannot exceed physical channel capacity | Measure transfer function/noise and achievable goodput first |
| Excessive FEC overhead | Reliability may reduce throughput | Compare net goodput and deadline success across schemes |
| Correlated impulsive noise | Random-loss simulations can overstate recovery | Capture/replay real traces; burst-aware tests |
| Hidden half-duplex scheduling | Bidirectional headline rates can mislead | Measure both directions simultaneously |
| Vendor lock-in | PHY diagnostics/control may be inaccessible | Capability matrix and adapter abstraction |
| EMC/regulatory limits | Higher transmit power/bandwidth may be impermissible | Certified platforms and compliance testing |
| Unsafe mains experimentation | Risk of shock/fire and protective-system impairment | Certified isolated equipment and qualified lab procedures |
| Security/replay | Shared wiring is not a trusted private medium | Authenticated encryption and replay protection |

## 8. Architecture decision gates

- Do not choose a custom PHY until existing G.hn/HomePlug-class options have been measured.
- Do not enable fountain coding by default until it beats selective ARQ on real trace replay and hardware tests.
- Do not claim fiber-class performance until the same test profile is run against the optical reference.
- Do not scale beyond Home-100 until topology, branch, noise, coexistence, and recovery behavior are repeatable.


## Software recovery and observability contracts

- XOR decoder checkpoints use an explicit versioned JSON-compatible structure. Restore rejects unknown/missing fields, unsupported versions, oversized dimensions, invalid masks/pivots, malformed payload hex, and dependent or inconsistent rows. Never deserialize executable objects or use pickle for persisted protocol state.
- Adaptive redundancy estimates a deterministic repair-symbol budget from current decoder rank and observed erasure ratio. The estimate is clamped by a configured maximum; it is a software baseline and is not a PHY-aware congestion or channel controller.
- Structured event logging emits deterministic JSON. Sensitive field names, bearer/API-token patterns, bytes, payload/body/raw-data fields, and non-finite values are redacted or normalized before serialization. Callers should log identifiers/counters, not application content.


## Build and provenance boundary

The build backend is pinned to an exact setuptools version, and direct build/test tools are pinned in checked-in requirements files. CI creates a deterministic JSON provenance manifest with the Git source revision, sorted relative file SHA-256 digests, Python implementation/version, and installed tool versions. The manifest intentionally omits timestamps, absolute paths, and secrets. These direct pins are not a complete transitive lock, and provenance does not imply bit-for-bit reproducible wheel output; both remain explicit follow-up gates.


## Packet impairment model boundary

The software simulator offers independent and burst loss plus seeded Gilbert–Elliott correlated loss, bounded impulsive-noise events, and a time-varying frequency-selective packet abstraction. The frequency-selective model requires callers to identify abstract occupied bands and erases packets when the configured attenuation threshold is crossed. These are repeatable packet-level research abstractions, not waveform/OFDM, impedance, or calibrated PLC channel models.

## Optional soft-information contract

Incremental redundancy is exposed through an optional decoder capability. A decoder must explicitly advertise support and accept opaque soft-information observations. The adapter enforces observation-count and byte limits and declines unsupported decoders. It does not define a modem LLR representation or claim that any current hardware supports soft combining.


## Transport restart and checkpoint safety

The message reassembler can checkpoint incomplete assemblies and the bounded completed-ID replay cache as JSON-compatible primitives. A checkpoint records remaining assembly TTL, not a monotonic timestamp. Restore rebases that remaining duration onto the new process's monotonic clock and uses the newly constructed receiver's session and resource limits. Restore is transactional: all fields, payload encodings, fragment indexes, TTLs, and aggregate resource limits are validated before state mutation. Checkpoints are untrusted data and are never deserialized as executable objects.


## Trace import and replay-resume boundary

Trace version 1 remains a JSONL packet-outcome format. The parser requires exact schemas, rejects duplicate keys and non-finite JSON values, and bounds UTF-8 input bytes and event count before event construction. A replay checkpoint stores only the version, canonical trace digest, and cursor. Restore requires the same trace digest and validates the cursor transactionally. Packet-level traces are not waveform captures; they cannot substantiate physical PLC channel claims.
