# ADR 0001: Python software baseline with hardware-neutral PHY boundary

- Status: Accepted for the initial research prototype; subject to hardware SDK review.
- Date: 2026-12-26

## Context

The first milestone needs fast iteration on packet framing, deterministic impairment simulation, coding experiments, benchmark calculations, and test automation. The eventual high-throughput data plane may require native code, vendor modem SDKs, FPGA logic, or a dedicated SoC. Choosing a single implementation language for every layer before evaluating hardware would create avoidable lock-in.

## Decision

1. Use Python 3.11+ for the initial software simulator, protocol experiments, test harness, CLI/orchestration, and machine-readable benchmark analysis.
2. Keep the PHY behind a narrow adapter interface. Do not bind core protocol logic to a specific modem vendor.
3. Do not use Python as a presumed final high-rate real-time PHY implementation.
4. After measuring actual CPU, memory-copy, scheduling, and latency bottlenecks, evaluate Rust/C/C++ for the data plane and FPGA/SoC acceleration for proven hardware bottlenecks.
5. Keep all initial tests software-only. Physical PLC integration must use certified isolated evaluation hardware and approved procedures.

## Consequences

- Fast and accessible algorithm experiments with a mature test ecosystem.
- Python performance is not evidence of achievable PLC line rate.
- The final high-throughput architecture may be hybrid-language and hardware accelerated.
- The adapter boundary and benchmark contract become long-lived interfaces.

## Revisit when

A supported PLC SDK is selected, a hardware-in-loop prototype exists, or profiling shows that Python is the limiting factor for the target workload.
