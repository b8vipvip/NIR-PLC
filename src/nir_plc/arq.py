"""Bounded stop-and-wait ARQ baseline for simulator and test use."""

from __future__ import annotations

from dataclasses import dataclass

from nir_plc.channel import SimulatedChannel
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame


class DeliveryError(RuntimeError):
    """Raised when a frame cannot be delivered within the configured retry budget."""


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    sequence: int
    payload: bytes
    attempts: int
    retransmissions: int


class StopAndWaitARQ:
    """Minimal bounded ARQ sender.

    The receiver accepts only CRC-valid frames with the expected sequence number.
    This is a simulator baseline, not a complete duplex wire protocol: ACK timing,
    timers, congestion control and concurrent sessions are future milestones.
    """

    def __init__(self, *, max_retries: int = 3, first_sequence: int = 0) -> None:
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        if not 0 <= first_sequence <= 0xFFFFFFFF:
            raise ValueError("first_sequence must fit in an unsigned 32-bit integer")
        self.max_retries = max_retries
        self._next_sequence = first_sequence

    def send(self, payload: bytes, channel: SimulatedChannel) -> DeliveryResult:
        sequence = self._next_sequence
        frame = encode_frame(Frame(sequence=sequence, payload=payload))

        for attempt in range(1, self.max_retries + 2):
            received = channel.transmit(frame)
            if received is None:
                continue
            try:
                decoded = decode_frame(received)
            except FrameError:
                continue
            if decoded.sequence != sequence:
                continue

            self._next_sequence = (sequence + 1) & 0xFFFFFFFF
            return DeliveryResult(
                sequence=sequence,
                payload=decoded.payload,
                attempts=attempt,
                retransmissions=attempt - 1,
            )

        raise DeliveryError(
            f"sequence {sequence} not delivered after {self.max_retries + 1} attempts"
        )
