"use client";

import { useEffect, useState } from "react";
import { realApiClient, RealApiError } from "@/services/realApiClient";
import { getApiErrorMessage } from "@/services/apiErrorMessages";
import type { BackendAnalysisJob } from "@/types/api";

interface CorpusPanelProps {
  bookId: string;
  onIngested: () => Promise<void>;
}

export function CorpusPanel({ bookId, onIngested }: CorpusPanelProps) {
  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [job, setJob] = useState<BackendAnalysisJob | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!job || (job.status !== "queued" && job.status !== "running")) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const next = await realApiClient.getIngestionJob(bookId, job.job_id);
        if (cancelled) return;
        setJob(next);
        if (next.status === "succeeded") {
          setJob(null);
          setSubmitting(false);
          setName("");
          setContent("");
          await onIngested();
        } else if (next.status === "failed" || next.status === "cancelled") {
          setJob(null);
          setSubmitting(false);
          setError(next.error_message || "L'ingestion du document a échoué.");
        }
      } catch (err) {
        if (cancelled) return;
        setJob(null);
        setSubmitting(false);
        setError(err instanceof RealApiError ? getApiErrorMessage(err, err.message) : "Le suivi de l'ingestion a échoué.");
      }
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [job, bookId, onIngested]);

  const submit = async () => {
    if (!name.trim() || !content.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      setJob(await realApiClient.ingestDocument(bookId, name.trim(), content, "markdown"));
    } catch (err) {
      setSubmitting(false);
      setError(err instanceof RealApiError ? getApiErrorMessage(err, err.message) : "L'ingestion n'a pas pu démarrer.");
    }
  };

  return (
    <section className="bg-white rounded-2xl border border-[#c6c6cd]/40 p-6 space-y-3">
      <h2 className="font-playfair text-lg font-bold text-[#0b1c30]">Corpus</h2>
      <p className="text-xs text-[#76777d]">Ajoutez un article ou un chapitre à analyser. Les affirmations extraites restent proposées jusqu'à votre revue.</p>
      <input
        aria-label="Nom du document"
        value={name}
        onChange={(event) => setName(event.target.value)}
        className="w-full rounded-lg border border-[#c6c6cd] bg-[#faf9f6] px-3 py-2 text-sm outline-none focus:border-[#b87500]"
        placeholder="Nom du document"
      />
      <textarea
        aria-label="Contenu du document"
        value={content}
        onChange={(event) => setContent(event.target.value)}
        rows={5}
        className="w-full rounded-lg border border-[#c6c6cd] bg-[#faf9f6] px-3 py-2 text-sm outline-none focus:border-[#b87500]"
        placeholder="Collez le texte à analyser…"
      />
      <button
        type="button"
        onClick={() => void submit()}
        disabled={submitting || !name.trim() || !content.trim()}
        className="px-4 py-2 bg-[#0b1c30] text-white rounded text-xs font-semibold disabled:opacity-40"
      >
        {job ? `Analyse en cours${job.progress ? ` — ${job.progress}%` : "…"}` : submitting ? "Envoi…" : "Ajouter au corpus"}
      </button>
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
    </section>
  );
}
