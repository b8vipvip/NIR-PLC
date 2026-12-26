import pytest

from nir_plc.fec import create_soft_combiner


class _UnsupportedDecoder:
    supports_soft_combining = False

    def add_soft_information(self, observation: bytes) -> bool:
        raise AssertionError("unsupported decoder must not receive soft information")


class _SupportedDecoder:
    supports_soft_combining = True

    def __init__(self) -> None:
        self.observations: list[bytes] = []

    def add_soft_information(self, observation: bytes) -> bool:
        self.observations.append(observation)
        return True


def test_soft_combiner_declines_unsupported_decoder_without_invoking_it() -> None:
    assert create_soft_combiner(_UnsupportedDecoder(), max_observations=2) is None
    assert create_soft_combiner(object(), max_observations=2) is None


def test_soft_combiner_forwards_supported_observations_with_hard_budget() -> None:
    decoder = _SupportedDecoder()
    combiner = create_soft_combiner(
        decoder,
        max_observations=2,
        max_observation_bytes=4,
    )

    assert combiner is not None
    assert combiner.add(b"llr1")
    assert combiner.add(b"llr2")
    assert not combiner.add(b"llr3")
    assert decoder.observations == [b"llr1", b"llr2"]
    assert combiner.observations_forwarded == 2
    assert combiner.bytes_forwarded == 8
    assert combiner.remaining_observations == 0


def test_soft_combiner_rejects_empty_and_oversized_observations() -> None:
    combiner = create_soft_combiner(
        _SupportedDecoder(), max_observations=2, max_observation_bytes=3
    )
    assert combiner is not None
    with pytest.raises(ValueError, match="non-empty"):
        combiner.add(b"")
    with pytest.raises(ValueError, match="byte limit"):
        combiner.add(b"four")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_observations": 0},
        {"max_observations": True},
        {"max_observation_bytes": 0},
        {"max_observation_bytes": 16 * 1024 * 1024 + 1},
    ],
)
def test_soft_combiner_rejects_unbounded_or_invalid_limits(kwargs) -> None:
    values = {"max_observations": 2, **kwargs}
    with pytest.raises(ValueError):
        create_soft_combiner(_SupportedDecoder(), **values)
