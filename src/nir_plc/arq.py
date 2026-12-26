"""Bounded ARQ baselines for simulator and test use."""

from __future__ import annotations

from dataclasses import dataclass

from nir_plc.channel import SimulatedChannel
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame

_DATA_FLAG = 0x01
_ACK_FLAG = 0x02


class DeliveryError(RuntimeError):
    """Raised when a frame cannot be delivered within the configured retry budget."""


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    sequence: int
    payload: bytes
    attempts: int
    retransmissions: int


@dataclass(frozen=True, slots=True)
class WindowDeliveryResult:
    payloads: tuple[bytes, ...]
    attempts: int
    retransmissions: int
    acknowledgement_attempts: int
    duplicate_frames: int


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


class SelectiveRepeatARQ:
    """Windowed ARQ simulator baseline with separate forward and reverse channels.

    Data frames are pipelined within a bounded window, then ACKs are returned.
    The receiver deduplicates already-delivered sequence numbers and re-ACKs
    duplicates. This models loss/reordering-independent retry behavior, but is
    not a production timer, congestion-control, or full-duplex MAC implementation.
    """

    def __init__(self, *, window_size: int = 16, max_retries: int = 5) -> None:
        if window_size < 1:
            raise ValueError("window_size must be positive")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        self.window_size = window_size
        self.max_retries = max_retries

    def send_many(
        self,
        payloads: tuple[bytes, ...],
        forward_channel: SimulatedChannel,
        reverse_channel: SimulatedChannel,
    ) -> WindowDeliveryResult:
        if len(payloads) > 0xFFFFFFFF:
            raise ValueError("payload count exceeds the sequence space")

        delivered: dict[int, bytes] = {}
        acknowledged: set[int] = set()
        attempts_by_sequence = [0] * len(payloads)
        acknowledgement_attempts = 0
        duplicate_frames = 0

        for window_start in range(0, len(payloads), self.window_size):
            window_end = min(window_start + self.window_size, len(payloads))
            window_sequences = range(window_start, window_end)

            for _round in range(self.max_retries + 1):
                received_this_round: list[int] = []

                # Send all outstanding data frames in this window before ACKs.
                for sequence in window_sequences:
                    if sequence in acknowledged:
                        continue
                    attempts_by_sequence[sequence] += 1
                    frame = encode_frame(
                        Frame(sequence=sequence, payload=payloads[sequence], flags=_DATA_FLAG)
                    )
                    candidate = forward_channel.transmit(frame)
                    if candidate is None:
                        continue
                    try:
                        decoded = decode_frame(candidate)
                    except FrameError:
                        continue
                    if decoded.sequence != sequence or decoded.flags != _DATA_FLAG:
                        continue

                    if sequence in delivered:
                        duplicate_frames += 1
                    else:
                        delivered[sequence] = decoded.payload
                    received_this_round.append(sequence)

                # ACK each valid data frame, including duplicates, so a lost ACK
                # causes a harmless retransmission rather than duplicate delivery.
                for sequence in received_this_round:
                    acknowledgement_attempts += 1
                    ack = encode_frame(Frame(sequence=sequence, payload=b"", flags=_ACK_FLAG))
                    candidate = reverse_channel.transmit(ack)
                    if candidate is None:
                        continue
                    try:
                        decoded_ack = decode_frame(candidate)
                    except FrameError:
                        continue
                    if (
                        decoded_ack.sequence == sequence
                        and decoded_ack.flags == _ACK_FLAG
                        and decoded_ack.payload == b""
                    ):
                        acknowledged.add(sequence)

                if all(sequence in acknowledged for sequence in window_sequences):
                    break

            missing = [
                sequence
                for sequence in window_sequences
                if sequence not in acknowledged
            ]
            if missing:
                raise DeliveryError(
                    f"window delivery incomplete; unacknowledged sequences: {missing}"
                )

        return WindowDeliveryResult(
            payloads=tuple(delivered[index] for index in range(len(payloads))),
            attempts=sum(attempts_by_sequence),
            retransmissions=sum(max(0, count - 1) for count in attempts_by_sequence),
            acknowledgement_attempts=acknowledgement_attempts,
            duplicate_frames=duplicate_frames,
        )
