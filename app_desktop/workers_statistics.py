"""Advanced statistics workflow jobs, executed off the GUI thread by StatisticsWorkflowWorker."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass

from datalab_core.jobs import ComputeJobRequest
from datalab_core.results import ResultStatus
from datalab_core.service_factory import create_core_session_service

from .workers_core import CalcResult, _mp_precision_guard

STATISTICS_WORKFLOW_RESULT_MODE = "statistics_workflow"


@dataclass(frozen=True)
class StatisticsWorkflowJob:
    """Core requests collected on the GUI thread for one advanced statistics workflow run."""

    workflow_mode: str
    requests: tuple[ComputeJobRequest, ...]
    failure_message: str
    precision: int
    generate_latex: bool
    output_path: str


def execute_statistics_workflow_job(
    job: StatisticsWorkflowJob,
    *,
    stop_checker: Callable[[], None] | None = None,
) -> CalcResult:
    """Submit the job's requests in order; ``stop_checker`` raises to cancel cooperatively."""

    def _check_cancelled() -> None:
        if stop_checker is not None:
            stop_checker()

    def _service_cancel_requested() -> bool:
        try:
            _check_cancelled()
        except Exception:
            return True
        return False

    payloads: list[dict[str, object]] = []
    with _mp_precision_guard(job.precision):
        service = create_core_session_service(cancellation_checker=_service_cancel_requested)
        for request in job.requests:
            _check_cancelled()
            envelope = service.submit(request)
            _check_cancelled()
            if envelope.status is not ResultStatus.SUCCEEDED:
                payload = envelope.payload if isinstance(envelope.payload, Mapping) else {}
                raise ValueError(str(payload.get("message") or job.failure_message))
            payloads.append(dict(deepcopy(envelope.payload)))
    return CalcResult(
        mode=STATISTICS_WORKFLOW_RESULT_MODE,
        logs=[],
        warnings=[],
        payload={"job": job, "payloads": payloads},
    )


__all__ = [
    "STATISTICS_WORKFLOW_RESULT_MODE",
    "StatisticsWorkflowJob",
    "execute_statistics_workflow_job",
]
