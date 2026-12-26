"""NIR-PLC research toolkit.

The initial implementation is a software-only protocol and channel simulator.
It does not control or connect to mains-powered hardware.
"""

from nir_plc.arq import DeliveryError, DeliveryResult, StopAndWaitARQ
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder, XorSymbol
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame
from nir_plc.metrics import TransferMetrics

__all__ = [
    "ChannelConfig",
    "DeliveryError",
    "DeliveryResult",
    "Frame",
    "FrameError",
    "SimulatedChannel",
    "StopAndWaitARQ",
    "TransferMetrics",
    "XorFountainDecoder",
    "XorFountainEncoder",
    "XorSymbol",
    "decode_frame",
    "encode_frame",
]

__version__ = "0.1.0"
