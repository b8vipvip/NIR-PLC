import pytest

from nir_plc.adaptive import AdaptiveRedundancyController


def test_adaptive_budget_is_deterministic_and_scales_with_erasure_rate() -> None:
    controller = AdaptiveRedundancyController(safety_margin=1.2, max_additional_symbols=100)
    clean = controller.plan(
        source_count=20,
        decoder_rank=15,
        observed_received=20,
        observed_erasures=0,
    )
    lossy = controller.plan(
        source_count=20,
        decoder_rank=15,
        observed_received=15,
        observed_erasures=5,
    )

    assert clean.additional_symbols == 6
    assert lossy.additional_symbols > clean.additional_symbols
    assert lossy == controller.plan(
        source_count=20,
        decoder_rank=15,
        observed_received=15,
        observed_erasures=5,
    )


def test_adaptive_budget_caps_extreme_loss_and_handles_complete_generation() -> None:
    controller = AdaptiveRedundancyController(
        max_erasure_rate=0.9,
        max_additional_symbols=17,
    )
    plan = controller.plan(
        source_count=100,
        decoder_rank=1,
        observed_received=1,
        observed_erasures=999,
    )
    complete = controller.plan(
        source_count=100,
        decoder_rank=100,
        observed_received=100,
        observed_erasures=50,
    )

    assert plan.additional_symbols == 17
    assert complete.additional_symbols == 0
    assert plan.estimated_erasure_rate > 0.9


@pytest.mark.parametrize(
    "kwargs",
    [
        {"safety_margin": 0.9},
        {"safety_margin": float("inf")},
        {"max_erasure_rate": 1.0},
        {"max_erasure_rate": float("nan")},
        {"max_additional_symbols": -1},
    ],
)
def test_adaptive_controller_rejects_invalid_configuration(kwargs) -> None:
    with pytest.raises(ValueError):
        AdaptiveRedundancyController(**kwargs)


def test_adaptive_controller_rejects_invalid_observation_counts() -> None:
    controller = AdaptiveRedundancyController()
    with pytest.raises(ValueError):
        controller.plan(
            source_count=4,
            decoder_rank=5,
            observed_received=1,
            observed_erasures=0,
        )
    with pytest.raises(ValueError):
        controller.plan(
            source_count=4,
            decoder_rank=2,
            observed_received=-1,
            observed_erasures=0,
        )
