"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AuthGuard } from "@/components/AuthGuard";
import { Navbar } from "@/components/Navbar";
import { realApiClient, RealApiError } from "@/services/realApiClient";
import { getApiErrorMessage } from "@/services/apiErrorMessages";
import type { BackendAssertion, BackendBook, BackendCanonicalFact, BackendDomainProfile } from "@/types/api";
import { CorpusPanel } from "./components/CorpusPanel";
import { ClaimReviewPanel } from "./components/ClaimReviewPanel";
import { ConsistencyPanel } from "./components/ConsistencyPanel";

const THESIS_DOMAIN = "academic-thesis";

function errorMessage(error: unknown): string {
  if (error instanceof RealApiError) return getApiErrorMessage(error, error.message);
  return "Impossible de charger l'espace recherche.";
}

function ThesisWorkspace() {
  const [book, setBook] = useState<BackendBook | null>(null);
  const [profile, setProfile] = useState<BackendDomainProfile | null>(null);
  const [claims, setClaims] = useState<BackendAssertion[]>([]);
  const [facts, setFacts] = useState<BackendCanonicalFact[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadKnowledge = useCallback(async (id: string) => {
    const [assertions, canonicalFacts] = await Promise.all([
      realApiClient.listAssertions(id),
      realApiClient.listCanonicalFacts(id),
    ]);
    setClaims(assertions);
    setFacts(canonicalFacts);
  }, []);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("bookId") ?? "";
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        if (!id) {
          setError("Aucun projet sélectionné. Ouvrez cet espace depuis votre bibliothèque.");
          return;
        }
        const [loadedBook, domains] = await Promise.all([
          realApiClient.getBook(id),
          realApiClient.listDomains(),
        ]);
        setBook(loadedBook);
        setProfile(domains.find((domain) => domain.key === THESIS_DOMAIN) ?? null);
        if (loadedBook.domain === THESIS_DOMAIN) await loadKnowledge(loadedBook.id);
      } catch (err) {
        setError(errorMessage(err));
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [loadKnowledge]);

  const refreshKnowledge = useCallback(async () => {
    if (book) await loadKnowledge(book.id);
  }, [book, loadKnowledge]);

  const wrongDomain = book !== null && book.domain !== THESIS_DOMAIN;

  return (
    <div className="min-h-screen bg-[#f8f5f0] text-[#0f172a] font-inter">
      <Navbar />
      <main className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
        {loading && <p className="text-sm text-[#76777d]">Chargement de l'espace recherche…</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        {!loading && !error && wrongDomain && book && (
          <section className="bg-white rounded-2xl border border-[#c6c6cd]/40 p-6 space-y-3">
            <h1 className="font-playfair text-xl font-bold text-[#0b1c30]">Ce projet n'appartient pas à l'espace recherche</h1>
            <p className="text-sm text-[#45464d]">
              « {book.title} » utilise le domain « {book.domain} ». Cet espace est réservé aux corpus de thèse.
            </p>
            <div className="flex gap-3">
              <Link href={`/studio?bookId=${encodeURIComponent(book.id)}`} className="px-4 py-2 bg-[#0b1c30] text-white rounded text-xs font-semibold">Ouvrir l'Atelier</Link>
              <Link href="/dashboard" className="px-4 py-2 border border-[#c6c6cd] text-[#0b1c30] rounded text-xs font-semibold">Retour à la bibliothèque</Link>
            </div>
          </section>
        )}
        {!loading && !error && !wrongDomain && book && profile && (
          <>
            <header className="bg-white rounded-2xl border border-[#c6c6cd]/40 p-6 space-y-2">
              <span className="text-[10px] font-mono font-bold uppercase tracking-widest text-[#b87500]">{profile.project_label}</span>
              <h1 className="font-playfair text-2xl font-bold text-[#0b1c30]">{book.title}</h1>
              <p className="text-xs text-[#5f5e5b]">{profile.canon_meaning}</p>
            </header>
            <CorpusPanel bookId={book.id} onIngested={refreshKnowledge} />
            <ClaimReviewPanel
              bookId={book.id}
              claims={claims}
              claimLabel={profile.claim_label}
              reviewerLabel={profile.reviewer_label}
              onReviewed={refreshKnowledge}
            />
            <section className="bg-white rounded-2xl border border-[#c6c6cd]/40 p-6 space-y-3">
              <h2 className="font-playfair text-lg font-bold text-[#0b1c30]">Canon approuvé</h2>
              <p className="text-xs text-[#76777d]">{profile.canon_meaning}</p>
              {facts.length === 0 ? (
                <p className="text-xs text-[#76777d]">Aucune affirmation approuvée pour le moment. Les décisions de revue alimentent cette section.</p>
              ) : (
                <ul className="space-y-2">
                  {facts.filter((fact) => fact.active).map((fact) => (
                    <li key={fact.id} className="rounded-lg border border-[#c6c6cd]/40 bg-[#faf9f6] p-3 text-xs">
                      <span className="font-semibold text-[#0b1c30]">{fact.subject}</span>
                      <span className="font-mono text-[#b87500]"> {fact.predicate} </span>
                      <span>{fact.object}</span>
                      <p className="mt-1 text-[#5f5e5b]">{fact.statement}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <ConsistencyPanel bookId={book.id} conflictMeaning={profile.conflict_meaning} />
          </>
        )}
        {!loading && !error && !wrongDomain && book && !profile && (
          <p role="alert" className="text-sm text-red-700">Le profil de domain « {THESIS_DOMAIN} » n'est pas disponible sur le serveur.</p>
        )}
      </main>
    </div>
  );
}

export default function ThesisWorkspacePage() {
  return (
    <AuthGuard>
      <ThesisWorkspace />
    </AuthGuard>
  );
}
