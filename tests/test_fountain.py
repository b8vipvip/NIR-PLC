import pytest

from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder


def test_systematic_symbols_recover_original_generation() -> None:
    blocks = (b"aaaa", b"bbbb", b"cccc", b"dddd")
    encoder = XorFountainEncoder(blocks, seed=10)
    decoder = XorFountainDecoder(source_count=4, block_size=4)
    for symbol in encoder.systematic_symbols():
        decoder.add(symbol)
    assert decoder.complete
    assert decoder.recover() == blocks


def test_random_linear_symbols_recover_without_all_systematic_packets() -> None:
    blocks = (b"ABCD", b"wxyz", b"1234", b"!@#$", b"mnop")
    encoder = XorFountainEncoder(blocks, seed=2026)
    decoder = XorFountainDecoder(source_count=len(blocks), block_size=4)
    # Skip systematic symbols 1 and 3; add enough seeded equations to reach full rank.
    for symbol in (encoder.systematic_symbols()[0], encoder.systematic_symbols()[2],
                   encoder.systematic_symbols()[4]):
        decoder.add(symbol)
    for _ in range(30):
        if decoder.complete:
            break
        decoder.add(encoder.next_symbol())
    assert decoder.complete
    assert decoder.recover() == blocks


def test_decoder_rejects_invalid_symbols_and_incomplete_recovery() -> None:
    decoder = XorFountainDecoder(source_count=2, block_size=2)
    with pytest.raises(RuntimeError):
        decoder.recover()
    with pytest.raises(ValueError):
        decoder.add(type("Symbol", (), {"coefficient_mask": 4, "payload": b"aa"})())
    with pytest.raises(ValueError):
        decoder.add(type("Symbol", (), {"coefficient_mask": 1, "payload": b"a"})())


def test_encoder_requires_equal_nonempty_blocks() -> None:
    with pytest.raises(ValueError):
        XorFountainEncoder(())
    with pytest.raises(ValueError):
        XorFountainEncoder((b"a", b"bb"))
