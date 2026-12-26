import json

import pytest

from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder, XorSymbol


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
    systematic = encoder.systematic_symbols()
    for symbol in (
        systematic[0],
        systematic[2],
        systematic[4],
    ):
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
        decoder.add(XorSymbol(coefficient_mask=4, payload=b"aa"))
    with pytest.raises(ValueError):
        decoder.add(XorSymbol(coefficient_mask=1, payload=b"a"))


def test_decoder_rejects_inconsistent_equations() -> None:
    decoder = XorFountainDecoder(source_count=1, block_size=2)
    decoder.add(XorSymbol(coefficient_mask=1, payload=b"aa"))
    with pytest.raises(ValueError, match="inconsistent"):
        decoder.add(XorSymbol(coefficient_mask=1, payload=b"bb"))


def test_encoder_requires_equal_nonempty_blocks() -> None:
    with pytest.raises(ValueError):
        XorFountainEncoder(())
    with pytest.raises(ValueError):
        XorFountainEncoder((b"a", b"bb"))



def test_decoder_checkpoint_restores_partial_rank_and_resumes_recovery() -> None:
    blocks = (b"aaaa", b"bbbb", b"cccc", b"dddd")
    encoder = XorFountainEncoder(blocks, seed=71)
    decoder = XorFountainDecoder(source_count=4, block_size=4)
    decoder.add(encoder.systematic_symbols()[0])
    decoder.add(encoder.systematic_symbols()[2])
    checkpoint = json.loads(json.dumps(decoder.checkpoint()))

    restored = XorFountainDecoder.from_checkpoint(checkpoint)
    assert restored.rank == 2
    assert not restored.complete

    for symbol in encoder.systematic_symbols()[1:2] + encoder.systematic_symbols()[3:]:
        restored.add(symbol)

    assert restored.complete
    assert restored.recover() == blocks


@pytest.mark.parametrize(
    "mutate",
    [
        lambda state: state.update(checkpoint_version=2),
        lambda state: state.update(unexpected=True),
        lambda state: state.update(source_count=True),
        lambda state: state.update(
            basis=[{"pivot": 0, "coefficient_mask": 1, "payload_hex": "zz"}]
        ),
        lambda state: state.update(
            basis=[{"pivot": 0, "coefficient_mask": 1, "payload_hex": "00"}]
        ),
    ],
)
def test_decoder_checkpoint_rejects_malformed_or_unsupported_state(mutate) -> None:
    decoder = XorFountainDecoder(source_count=2, block_size=2)
    decoder.add(XorSymbol(coefficient_mask=1, payload=b"aa"))
    state = decoder.checkpoint()
    mutate(state)

    with pytest.raises(ValueError):
        XorFountainDecoder.from_checkpoint(state)


def test_decoder_checkpoint_rejects_duplicate_pivots_and_dependent_rows() -> None:
    decoder = XorFountainDecoder(source_count=2, block_size=2)
    state = decoder.checkpoint()
    state["basis"] = [
        {"pivot": 0, "coefficient_mask": 1, "payload_hex": "6161"},
        {"pivot": 0, "coefficient_mask": 1, "payload_hex": "6262"},
    ]

    with pytest.raises(ValueError, match="duplicate or invalid pivot"):
        XorFountainDecoder.from_checkpoint(state)



def test_decoder_checkpoint_rejects_oversized_dimensions() -> None:
    with pytest.raises(ValueError, match="dimensions exceed"):
        XorFountainDecoder.from_checkpoint(
            {
                "checkpoint_version": 1,
                "source_count": 65536,
                "block_size": 1,
                "basis": [],
            }
        )
