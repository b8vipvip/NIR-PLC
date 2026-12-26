"""NIR-PLC research toolkit.

The initial implementation is a software-only protocol and channel simulator.
It does not control or connect to mains-powered hardware.
"""

from nir_plc.adaptive import AdaptiveRedundancyController, RedundancyPlan
from nir_plc.arq import (
    DeliveryError,
    DeliveryResult,
    SelectiveRepeatARQ,
    StopAndWaitARQ,
    WindowDeliveryResult,
)
from nir_plc.benchmark_report import (
    BenchmarkCase,
    build_benchmark_report,
    render_benchmark_report,
)
from nir_plc.benchmark_statistics import (
    RepeatedRunSummary,
    SampleDistribution,
    bootstrap_mean_confidence_interval,
    summarize_repeated_runs,
    summarize_samples,
)
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.config import ProtocolConfig
from nir_plc.fec import (
    BoundedSoftCombiner,
    FecDecoder,
    FecEncoder,
    FecStrategy,
    SoftInformationDecoder,
    XorFountainStrategy,
    create_soft_combiner,
    decode_generation_symbol,
    encode_generation_symbol,
)
from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder, XorSymbol
from nir_plc.impairments import (
    FrequencySelectiveChannel,
    FrequencySelectiveConfig,
    GilbertElliottChannel,
    GilbertElliottConfig,
    ImpulseNoiseChannel,
    ImpulseNoiseConfig,
)
from nir_plc.fountain_benchmark import FountainTrialResult, run_fountain_trial
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame
from nir_plc.metrics import TransferMetrics
from nir_plc.observability import log_event, sanitize_event_value
from nir_plc.resource_measurement import ResourceMeasurement, measure_call
from nir_plc.trace import TraceEvent, TraceReplayChannel
from nir_plc.transport import (
    Fragment,
    MessageReassembler,
    ReassemblyError,
    decode_fragment,
    encode_fragment,
    fragment_message,
)

__all__ = [
    "AdaptiveRedundancyController",
    "BenchmarkCase",
    "BoundedSoftCombiner",
    "ChannelConfig",
    "DeliveryError",
    "DeliveryResult",
    "FecDecoder",
    "FecEncoder",
    "FecStrategy",
    "FountainTrialResult",
    "ProtocolConfig",
    "RepeatedRunSummary",
    "ResourceMeasurement",
    "SampleDistribution",
    "Fragment",
    "FrequencySelectiveChannel",
    "FrequencySelectiveConfig",
    "Frame",
    "FrameError",
    "GilbertElliottChannel",
    "GilbertElliottConfig",
    "MessageReassembler",
    "ImpulseNoiseChannel",
    "ImpulseNoiseConfig",
    "ReassemblyError",
    "RedundancyPlan",
    "SelectiveRepeatARQ",
    "SoftInformationDecoder",
    "SimulatedChannel",
    "StopAndWaitARQ",
    "TraceEvent",
    "TraceReplayChannel",
    "TransferMetrics",
    "WindowDeliveryResult",
    "XorFountainDecoder",
    "XorFountainEncoder",
    "XorFountainStrategy",
    "XorSymbol",
    "bootstrap_mean_confidence_interval",
    "build_benchmark_report",
    "create_soft_combiner",
    "decode_fragment",
    "decode_generation_symbol",
    "decode_frame",
    "encode_fragment",
    "encode_generation_symbol",
    "encode_frame",
    "fragment_message",
    "log_event",
    "measure_call",
    "sanitize_event_value",
    "summarize_repeated_runs",
    "summarize_samples",
    "render_benchmark_report",
    "run_fountain_trial",
]

__version__ = "0.1.0"
