"""NIR-PLC research toolkit.

The initial implementation is a software-only protocol and channel simulator.
It does not control or connect to mains-powered hardware.
"""

from nir_plc.arq import (
    DeliveryError,
    DeliveryResult,
    SelectiveRepeatARQ,
    StopAndWaitARQ,
    WindowDeliveryResult,
)
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder, XorSymbol
from nir_plc.fountain_benchmark import FountainTrialResult, run_fountain_trial
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame
from nir_plc.metrics import TransferMetrics
from nir_plc.trace import TraceEvent, TraceReplayChannel

__all__ = [
    "ChannelConfig",
    "DeliveryError",
    "DeliveryResult",
    "FountainTrialResult",
    "Frame",
    "FrameError",
    "SelectiveRepeatARQ",
    "SimulatedChannel",
    "StopAndWaitARQ",
    "TraceEvent",
    "TraceReplayChannel",
    "TransferMetrics",
    "WindowDeliveryResult",
    "XorFountainDecoder",
    "XorFountainEncoder",
    "XorSymbol",
    "decode_frame",
    "encode_frame",
    "run_fountain_trial",
]

__version__ = "0.1.0"
