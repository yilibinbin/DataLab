from __future__ import annotations

from pathlib import Path

import pytest
from mpmath import mp


def test_scan_rejects_scaled_false_local_minimum_and_keeps_exact_root() -> None:
    from root_solving.models import RootProblem, RootScanConfig, RootUnknown
    from root_solving.solver import solve_root_problem

    result = solve_root_problem(
        RootProblem(
            equations=("1e30*(x-0.25)*((x-0.75)^2+1e-30)",),
            unknowns=(RootUnknown("x", lower="0", upper="1"),),
            mode="scan_multiple",
            precision=40,
            scan_config=RootScanConfig(sample_count=4),
        )
    )

    with mp.workdps(40):
        roots = sorted(mp.mpf(root.value) for root in result.roots)
        assert len(roots) == 1
        assert abs(roots[0] - mp.mpf("0.25")) < mp.mpf("1e-30")


def test_scan_refines_a_tiny_interval_minimum_to_residual_tolerance() -> None:
    from root_solving.models import RootProblem, RootScanConfig, RootUnknown
    from root_solving.solver import solve_root_problem

    result = solve_root_problem(
        RootProblem(
            equations=("(x-1.414213562373095e-21)^2",),
            unknowns=(RootUnknown("x", lower="0", upper="1e-20"),),
            mode="scan_multiple",
            precision=40,
            scan_config=RootScanConfig(sample_count=100),
        )
    )

    with mp.workdps(40):
        assert len(result.roots) == 1
        root = mp.mpf(result.roots[0].value)
        expected = mp.mpf("1.414213562373095e-21")
        assert abs(root - expected) < mp.mpf("1e-32")


def test_web_bootstrap_seed_accepts_signed_64_bit_maximum() -> None:
    from app_web.logic.statistics_advanced import _advanced_options

    options = _advanced_options(
        {"stats_bootstrap_seed": "9223372036854775807"},
        "bootstrap_confidence_intervals",
        30,
        2,
    )

    assert options.seed == 9223372036854775807


def test_web_bootstrap_seed_rejects_scientific_notation_with_bilingual_error() -> None:
    from app_web.logic.statistics_advanced import _advanced_options

    with pytest.raises(ValueError) as exc_info:
        _advanced_options(
            {"stats_bootstrap_seed": "1e100000000"},
            "bootstrap_confidence_intervals",
            30,
            2,
        )

    message = str(exc_info.value)
    assert " / " in message
    assert "种子" in message
    assert "seed" in message.lower()


@pytest.mark.parametrize(
    ("raw", "kwargs"),
    [
        (None, {"maximum": 1000}),
        ("", {"maximum": 1000}),
        (None, {"default": 100001}),
    ],
)
def test_bootstrap_resample_count_validates_effective_default(raw: object, kwargs: dict[str, int]) -> None:
    from shared.statistics_workflow_specs import parse_bootstrap_resample_count

    with pytest.raises(ValueError):
        parse_bootstrap_resample_count(raw, **kwargs)


def test_power_law_domain_warning_splits_bilingual_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    import shared.extrapolation_engine as engine
    from extrapolation_methods.power_law import PowerLawConfig, PowerLawDomainError
    from shared.extrapolation_engine import ExtrapolationOptions, process_extrapolation_rows

    actual = engine.extrapolate_power_law

    def one_bad_row(config, energies):
        if energies[0] == 1:
            raise PowerLawDomainError("幂律定义域错误 / power-law domain error")
        return actual(config, energies)

    monkeypatch.setattr(engine, "extrapolate_power_law", one_bad_row)
    warnings: list[str] = []
    options = ExtrapolationOptions(
        method="power_law",
        power_law_config=PowerLawConfig(x_values=("1", "2", "3"), precision=30, exponent_override=2),
        mp_precision=30,
        warnings=warnings,
    )

    process_extrapolation_rows(
        ("E1", "E2", "E3"), ((1, 0, -1), (2, 1, 0)), options=options
    )

    assert len(warnings) == 1
    chinese, english = warnings[0].split(" / ", 1)
    assert "幂律定义域错误" in chinese
    assert "power-law domain error" not in chinese
    assert "power-law domain error" in english
    assert "幂律定义域错误" not in english


def test_manifest_version_is_passed_through_environment() -> None:
    workflow = Path(".github/workflows/update-manifest.yml").read_text(encoding="utf-8")
    verification_step = workflow.split("- name: Verify downloaded assets match signed files", 1)[1]
    verification_run = verification_step.split("- name:", 1)[0]
    verification_script = verification_run.split("run: |", 1)[1]

    assert 'DATALAB_RELEASE_VERSION: ${{ inputs.version }}' in workflow
    assert '"../verified-sha/DataLab-${DATALAB_RELEASE_VERSION}-macOS' in verification_script
    assert '"../verified-sha/DataLab-${DATALAB_RELEASE_VERSION}-Windows' in verification_script
    assert "${{" not in verification_script
