"use client";

import { useState } from "react";
import { realApiClient, RealApiError } from "@/services/realApiClient";
import { getApiErrorMessage } from "@/services/apiErrorMessages";
import type { BackendAssertion } from "@/types/api";

const STATUS_LABELS: Record<BackendAssertion["status"], string> = {
  proposed: "À vérifier",
  accepted: "Acceptée",
  rejected: "Rejetée",
  deferred: "Différée",
};

interface ClaimReviewPanelProps {
  bookId: string;
  claims: BackendAssertion[];
  claimLabel: string;
  reviewerLabel: string;
  onReviewed: () => Promise<void>;
}

export function ClaimReviewPanel({ bookId, claims, claimLabel, reviewerLabel, onReviewed }: ClaimReviewPanelProps) {
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [rationale, setRationale] = useState("");
  const [error, setError] = useState<string | null>(null);

  const review = async (assertionId: string, decision: "accept" | "reject" | "defer") => {
    setPendingId(assertionId);
    setError(null);
    try {
      await realApiClient.reviewAssertion(bookId, assertionId, decision, rationale.trim());
      setRationale("");
      await onReviewed();
    } catch (err) {
      setError(err instanceof RealApiError ? getApiErrorMessage(err, err.message) : "La revue a échoué.");
    } finally {
      setPendingId(null);
    }
  };

  return (
    <section className="bg-white rounded-2xl border border-[#c6c6cd]/40 p-6 space-y-3">
      <h2 className="font-playfair text-lg font-bold text-[#0b1c30]">{claimLabel}s</h2>
      <p className="text-xs text-[#76777d]">Chaque décision est enregistrée au nom du {reviewerLabel}. Rien ne devient canonique sans revue explicite.</p>
      <input
        aria-label="Justification de la revue"
        value={rationale}
        onChange={(event) => setRationale(event.target.value)}
        className="w-full rounded-lg border border-[#c6c6cd] bg-[#faf9f6] px-3 py-2 text-sm outline-none focus:border-[#b87500]"
        placeholder="Justification (optionnelle), appliquée à la prochaine décision"
      />
      {claims.length === 0 ? (
        <p className="text-xs text-[#76777d]">Aucune affirmation extraite pour le moment. Ajoutez un document au corpus pour commencer.</p>
      ) : (
        <ul className="space-y-2">
          {claims.map((claim) => (
            <li key={claim.id} className="rounded-lg border border-[#c6c6cd]/40 bg-[#faf9f6] p-3 space-y-2">
              <div className="flex items-center justify-between gap-3">
                <p className="text-xs text-[#0f172a]">{claim.statement}</p>
                <span className="shrink-0 text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-[#eff4ff] text-[#0b1c30]">{STATUS_LABELS[claim.status]}</span>
              </div>
              <p className="text-[11px] font-mono text-[#5f5e5b]">
                {claim.subject} <span className="text-[#b87500]">{claim.predicate}</span> {claim.object}
              </p>
              {claim.status === "proposed" && (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => void review(claim.id, "accept")}
                    disabled={pendingId === claim.id}
                    className="px-3 py-1.5 bg-[#0b1c30] text-white rounded text-[11px] font-semibold disabled:opacity-40"
                  >
                    Accepter
                  </button>
                  <button
                    type="button"
                    onClick={() => void review(claim.id, "reject")}
                    disabled={pendingId === claim.id}
                    className="px-3 py-1.5 border border-red-200 text-red-800 rounded text-[11px] font-semibold disabled:opacity-40"
                  >
                    Rejeter
                  </button>
                  <button
                    type="button"
                    onClick={() => void review(claim.id, "defer")}
                    disabled={pendingId === claim.id}
                    className="px-3 py-1.5 border border-[#c6c6cd] text-[#0b1c30] rounded text-[11px] font-semibold disabled:opacity-40"
                  >
                    Différer
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
    </section>
  );
}
