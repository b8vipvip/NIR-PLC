import pytest

from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame


def test_round_trip_preserves_sequence_flags_and_payload() -> None:
    original = Frame(sequence=42, payload=b"nir-plc\x00payload", flags=3)
    assert decode_frame(encode_frame(original)) == original


@pytest.mark.parametrize(
    "frame",
    [
        Frame(sequence=-1, payload=b"x"),
        Frame(sequence=1 << 32, payload=b"x"),
        Frame(sequence=0, payload=b"x", flags=256),
        Frame(sequence=0, payload=b"x" * 8),
    ],
)
def test_encoder_rejects_out_of_range_fields(frame: Frame) -> None:
    with pytest.raises(FrameError):
        encode_frame(frame, max_payload=7)


def test_decoder_rejects_truncation_and_trailing_bytes() -> None:
    encoded = encode_frame(Frame(sequence=1, payload=b"abc"))
    with pytest.raises(FrameError):
        decode_frame(encoded[:-1])
    with pytest.raises(FrameError):
        decode_frame(encoded + b"extra")


def test_decoder_rejects_corrupted_payload() -> None:
    encoded = bytearray(encode_frame(Frame(sequence=1, payload=b"abc")))
    encoded[-5] ^= 0x04
    with pytest.raises(FrameError, match="CRC32"):
        decode_frame(bytes(encoded))


def test_decoder_rejects_unknown_version() -> None:
    encoded = bytearray(encode_frame(Frame(sequence=1, payload=b"x")))
    encoded[4] = 99
    with pytest.raises(FrameError, match="version"):
        decode_frame(bytes(encoded))
