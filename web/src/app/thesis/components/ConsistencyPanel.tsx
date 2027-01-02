"use client";

import { useEffect, useState } from "react";
import { realApiClient, RealApiError } from "@/services/realApiClient";
import { getApiErrorMessage } from "@/services/apiErrorMessages";
import type { BackendAnalysisJob, BackendConsistencyIssue } from "@/types/api";

interface ConsistencyPanelProps {
  bookId: string;
  conflictMeaning: string;
}

export function ConsistencyPanel({ bookId, conflictMeaning }: ConsistencyPanelProps) {
  const [issues, setIssues] = useState<BackendConsistencyIssue[]>([]);
  const [job, setJob] = useState<BackendAnalysisJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void realApiClient.listConsistencyIssues(bookId).then((existing) => {
      if (!cancelled) setIssues(existing);
    }).catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [bookId]);

  useEffect(() => {
    if (!job || (job.status !== "queued" && job.status !== "running")) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const next = await realApiClient.getConsistencyAnalysis(bookId, job.job_id);
        if (cancelled) return;
        setJob(next);
        if (next.status === "succeeded") {
          setIssues(next.result?.issues ?? []);
          setJob(null);
        } else if (next.status === "failed" || next.status === "cancelled") {
          setJob(null);
          setError(next.error_message || "L'analyse de cohérence a échoué.");
        }
      } catch (err) {
        if (cancelled) return;
        setJob(null);
        setError(err instanceof RealApiError ? getApiErrorMessage(err, err.message) : "Le suivi de l'analyse a échoué.");
      }
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [job, bookId]);

  const analyze = async () => {
    setError(null);
    try {
      setJob(await realApiClient.startConsistencyAnalysis(bookId));
    } catch (err) {
      setError(err instanceof RealApiError ? getApiErrorMessage(err, err.message) : "L'analyse n'a pas pu démarrer.");
    }
  };

  return (
    <section className="bg-white rounded-2xl border border-[#c6c6cd]/40 p-6 space-y-3">
      <h2 className="font-playfair text-lg font-bold text-[#0b1c30]">Cohérence du corpus</h2>
      <p className="text-xs text-[#76777d]">{conflictMeaning}</p>
      <button
        type="button"
        onClick={() => void analyze()}
        disabled={job !== null}
        className="px-4 py-2 bg-[#0b1c30] text-white rounded text-xs font-semibold disabled:opacity-40"
      >
        {job ? `Analyse en cours${job.progress ? ` — ${job.progress}%` : "…"}` : "Analyser la cohérence"}
      </button>
      {issues.length > 0 && (
        <ul className="space-y-2">
          {issues.map((issue) => (
            <li key={issue.id} className="rounded-lg border border-[#b87500]/40 bg-[#ffddb8]/20 p-3 space-y-1">
              <p className="text-xs font-semibold text-[#0b1c30]">{issue.message}</p>
              <p className="text-[11px] text-[#45464d]">{issue.left_statement}</p>
              <p className="text-[11px] text-[#45464d]">{issue.right_statement}</p>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
    </section>
  );
}
