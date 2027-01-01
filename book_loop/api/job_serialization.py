from __future__ import annotations

from typing import Any

from book_loop.domain.analysis_job import AnalysisJob, AnalysisJobStatus


def serialize_analysis_job(job: AnalysisJob) -> dict[str, Any]:
    return {
        "job_id": job.id,
        "book_id": job.book_id,
        "analysis_type": job.analysis_type,
        "status": job.status.value,
        "progress": job.progress,
        "current_step": job.current_step,
        "attempt": job.attempt,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "failed_at": job.failed_at,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "result": job.result if job.status == AnalysisJobStatus.SUCCEEDED else None,
    }
