"use client";
import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Navbar } from "@/components/Navbar";
import { realApiClient, RealApiError } from "@/services/realApiClient";
import { getApiErrorMessage } from "@/services/apiErrorMessages";
import type { BackendBook, BackendDomainProfile, BackendKnowledgeSummary, BackendUser } from "@/types/api";
import { ArrowRight, BookOpen, CheckCircle2, Feather, Plus, Sparkles, Trash2, Upload, X } from "lucide-react";

function errorMessage(error: unknown): string { if (error instanceof RealApiError) return getApiErrorMessage(error, error.message); return "Impossible de charger vos livres."; }

function workspaceHref(book: BackendBook): string {
  return book.domain === "academic-thesis" ? `/thesis?bookId=${encodeURIComponent(book.id)}` : `/studio?bookId=${encodeURIComponent(book.id)}`;
}

function workspaceLabel(book: BackendBook): string {
  return book.domain === "academic-thesis" ? "Ouvrir l’espace recherche" : "Ouvrir l'Atelier";
}

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<BackendUser | null>(null);
  const [books, setBooks] = useState<BackendBook[]>([]);
  const [domains, setDomains] = useState<BackendDomainProfile[]>([]);
  const [summaries, setSummaries] = useState<Record<string, BackendKnowledgeSummary>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [bookToDelete, setBookToDelete] = useState<BackendBook | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const refresh = async () => {
    setLoading(true); setError(null);
    try {
      const currentUser = await realApiClient.getCurrentUser();
      if (!currentUser) { router.replace(`/login?next=${encodeURIComponent("/dashboard")}`); return; }
      setUser(currentUser);
      const [bookList, domainList, summaryList] = await Promise.all([
        realApiClient.listBooks(),
        realApiClient.listDomains(),
        realApiClient.getKnowledgeSummaries(),
      ]);
      setBooks(bookList);
      setDomains(domainList);
      setSummaries(Object.fromEntries(summaryList.map((summary) => [summary.book_id, summary])));
    } catch (err) { setError(errorMessage(err)); } finally { setLoading(false); }
  };
  useEffect(() => { void refresh(); }, []);

  const knowledgeProjects = useMemo(() => books.filter((book) => book.domain !== "book"), [books]);
  const totalChapters = useMemo(() => books.reduce((total, book) => book.domain === "book" ? total + book.chapters.length : total, 0), [books]);
  const totalAssertions = useMemo(() => knowledgeProjects.reduce((total, book) => total + (summaries[book.id]?.assertions ?? 0), 0), [knowledgeProjects, summaries]);

  const profileFor = (book: BackendBook) => domains.find((domain) => domain.key === book.domain);
  const closeDelete = () => { setBookToDelete(null); setConfirmation(""); setDeleteError(null); };
  const confirmDelete = async () => {
    if (!bookToDelete || confirmation !== bookToDelete.title) return;
    setDeleting(true); setDeleteError(null);
    try {
      await realApiClient.deleteBook(bookToDelete.id, confirmation);
      setBooks((items) => items.filter((book) => book.id !== bookToDelete.id));
      closeDelete();
    } catch (err) { setDeleteError(err instanceof Error ? err.message : "Impossible de supprimer ce projet."); } finally { setDeleting(false); }
  };

  return <div className="min-h-screen bg-[#f8f5f0] text-[#0f172a] font-inter">
    <Navbar /><main className="max-w-6xl mx-auto px-4 sm:px-6 py-6 md:py-10 space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#c6c6cd]/30 pb-6"><div><span className="text-xs font-mono font-bold text-[#b87500] uppercase tracking-wider block mb-1 flex items-center gap-1.5"><Feather className="w-4 h-4" /> Espace Auteur</span><h1 className="font-playfair text-2xl md:text-3xl font-bold text-[#0b1c30]">Bibliothèque & Tableau de Bord</h1><p className="text-xs text-[#45464d] mt-1">{user?.name ? `Bonjour ${user.name}. ` : ""}Retrouvez vos œuvres et reprenez votre travail.</p></div><div className="flex flex-col sm:flex-row gap-2 w-full sm:w-auto"><Link href="/import" className="px-4 py-2.5 border border-[#0b1c30] text-[#0b1c30] font-bold text-xs rounded hover:bg-white transition-colors flex items-center justify-center gap-2 shadow-xs shrink-0"><Upload className="w-4 h-4" /><span>Importer un manuscrit</span></Link><Link href="/setup" className="px-5 py-2.5 bg-[#0b1c30] text-[#ffddb8] font-bold text-xs rounded hover:bg-[#131b2e] transition-colors flex items-center justify-center gap-2 shadow-xs shrink-0"><Plus className="w-4 h-4" /><span>Commencer un livre</span></Link></div></div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-5 bg-white rounded-xl border border-[#c6c6cd]/40 shadow-xs"><div className="text-[10px] font-mono text-[#76777d] uppercase font-bold">Projets</div><div className="text-2xl font-bold text-[#0b1c30] font-mono mt-1">{loading ? "—" : books.length}</div><p className="text-[11px] text-[#5f5e5b] mt-1">Associés à votre compte</p></div>
        <div className="p-5 bg-white rounded-xl border border-[#c6c6cd]/40 shadow-xs"><div className="text-[10px] font-mono text-[#76777d] uppercase font-bold">Chapitres</div><div className="text-2xl font-bold text-[#0b1c30] font-mono mt-1">{loading ? "—" : totalChapters}</div><p className="text-[11px] text-[#5f5e5b] mt-1">Dans vos livres</p></div>
        <div className="p-5 bg-white rounded-xl border border-[#c6c6cd]/40 shadow-xs"><div className="text-[10px] font-mono text-[#76777d] uppercase font-bold">Affirmations</div><div className="text-2xl font-bold text-[#0b1c30] font-mono mt-1">{loading ? "—" : totalAssertions}</div><p className="text-[11px] text-[#5f5e5b] mt-1">Dans vos corpus</p></div>
      </div>
      {loading && <div className="bg-white rounded-xl border border-[#c6c6cd]/40 p-8 text-center text-xs text-[#5f5e5b]">Chargement de votre bibliothèque…</div>}
      {!loading && error && <div className="bg-white rounded-xl border border-red-200 p-6 space-y-3" role="alert"><h2 className="font-playfair text-lg font-bold text-[#0b1c30]">Votre bibliothèque n&apos;est pas disponible</h2><p className="text-xs text-[#5f5e5b]">{error}</p><button type="button" onClick={() => void refresh()} className="px-4 py-2 bg-[#0b1c30] text-white rounded text-xs font-semibold">Réessayer</button></div>}
      {!loading && !error && books.length === 0 && <div className="bg-white rounded-xl border border-dashed border-[#c6c6cd] p-10 text-center space-y-4"><BookOpen className="w-8 h-8 mx-auto text-[#b87500]" /><div><h2 className="font-playfair text-xl font-bold text-[#0b1c30]">Votre bibliothèque est vide</h2><p className="text-xs text-[#5f5e5b] mt-1">Commencez par nous parler de votre histoire, ou importez un manuscrit existant.</p></div><div className="flex flex-col sm:flex-row justify-center gap-2"><Link href="/setup" className="inline-flex px-5 py-2.5 bg-[#0b1c30] text-white rounded text-xs font-semibold justify-center">Commencer un livre</Link><Link href="/import" className="inline-flex px-5 py-2.5 border border-[#0b1c30] text-[#0b1c30] rounded text-xs font-semibold justify-center">Importer mon manuscrit</Link></div></div>}
      {!loading && !error && books.length > 0 && <section className="space-y-4"><h2 className="text-xs font-mono font-bold text-[#76777d] uppercase tracking-wider">Vos projets ({books.length})</h2><div className="grid grid-cols-1 gap-4">{books.map((book) => {
        const profile = profileFor(book);
        const summary = summaries[book.id];
        const isBook = book.domain === "book";
        const chapters = book.chapters.length;
        const approved = book.chapters.filter((chapter) => chapter.status === "approved" || chapter.status === "canonical").length;
        return <article key={book.id} className="p-5 sm:p-6 bg-white rounded-xl border border-[#c6c6cd]/40 hover:border-[#b87500]/50 transition-all shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2 flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              {!isBook && profile && <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#eff4ff] text-[#0b1c30] font-bold uppercase">{profile.label}</span>}
              <span className="text-xs font-mono px-2 py-0.5 rounded bg-[#ffddb8] text-[#2a1700] font-bold">{book.theme || (isBook ? "Projet narratif" : profile?.project_label || "Projet")}</span>
              {isBook && book.outline_approved && <span className="text-[10px] font-mono bg-[#eff4ff] text-[#0b1c30] px-2 py-0.5 rounded font-bold flex items-center gap-1"><CheckCircle2 className="w-3 h-3" /> PLAN VALIDÉ</span>}
            </div>
            <h3 className="font-playfair text-xl md:text-2xl font-bold text-[#0b1c30] truncate">{book.title}</h3>
            <p className="font-courier text-xs text-[#5f5e5b] line-clamp-2">{book.author_idea}</p>
            {isBook ? <div className="pt-2 flex flex-wrap items-center gap-4 text-xs font-mono text-[#45464d]"><span>{chapters} chapitre{chapters > 1 ? "s" : ""}</span><span>{approved} validé{approved > 1 ? "s" : ""}</span><span className="text-[#b87500] font-bold">{book.constraints.length} contrainte{book.constraints.length > 1 ? "s" : ""}</span></div>
              : <div className="pt-2 flex flex-wrap items-center gap-4 text-xs font-mono text-[#45464d]"><span>{summary ? summary.source_documents : "—"} document{summary && summary.source_documents > 1 ? "s" : ""}</span><span>{summary ? summary.assertions : "—"} affirmation{summary && summary.assertions > 1 ? "s" : ""}</span><span>{summary ? summary.proposed_assertions : "—"} à vérifier</span><span className="text-[#b87500] font-bold">{summary ? summary.canonical_facts : "—"} au canon</span></div>}
          </div>
          <div className="flex flex-col sm:flex-row gap-2 w-full md:w-auto"><Link href={workspaceHref(book)} className="w-full sm:w-auto px-5 py-2.5 bg-[#0b1c30] text-white font-semibold text-xs rounded hover:bg-[#131b2e] transition-colors flex items-center justify-center gap-2 shadow-xs shrink-0"><span>{workspaceLabel(book)}</span><ArrowRight className="w-3.5 h-3.5 text-[#ffddb8]" /></Link><button type="button" onClick={() => { setBookToDelete(book); setConfirmation(""); setDeleteError(null); }} className="w-full sm:w-auto px-4 py-2.5 border border-red-200 text-red-800 font-semibold text-xs rounded hover:bg-red-50 flex items-center justify-center gap-2" data-testid={`delete-book-${book.id}`}><Trash2 className="w-4 h-4" /> Supprimer</button></div>
        </article>;
      })}</div></section>}
      <div className="flex items-center gap-2 text-[11px] text-[#76777d] font-mono"><Sparkles className="w-3.5 h-3.5 text-[#b87500]" />Le Canon reste la référence. L&apos;IA propose, vous décidez.</div>
    </main>
    {bookToDelete && <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0b1c30]/60 p-4" role="presentation"><div className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl" role="dialog" aria-modal="true" aria-labelledby="delete-book-title"><div className="flex items-start justify-between gap-4"><div><h2 id="delete-book-title" className="font-playfair text-xl font-bold text-[#0b1c30]">Supprimer ce projet ?</h2><p className="mt-2 text-sm text-[#5f5e5b]">Cette action est définitive. Le projet et ses données associées seront supprimés.</p></div><button type="button" onClick={closeDelete} aria-label="Fermer" className="text-[#76777d]" disabled={deleting}><X className="w-5 h-5" /></button></div><div className="mt-5 space-y-2"><label htmlFor="delete-book-confirmation" className="text-xs font-semibold text-[#0b1c30]">Saisissez le titre pour confirmer</label><p className="font-mono text-xs rounded bg-[#f8f5f0] p-3 break-words">{bookToDelete.title}</p><input id="delete-book-confirmation" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} placeholder="Titre exact du projet" className="w-full rounded border border-[#c6c6cd] px-3 py-2.5 text-sm" autoFocus disabled={deleting} /></div>{deleteError && <p className="mt-3 text-xs text-red-700" role="alert">{deleteError}</p>}<div className="mt-6 flex justify-end gap-2"><button type="button" onClick={closeDelete} disabled={deleting} className="px-4 py-2.5 rounded border border-[#c6c6cd] text-xs font-semibold">Annuler</button><button type="button" onClick={() => void confirmDelete()} disabled={deleting || confirmation !== bookToDelete.title} className="px-4 py-2.5 rounded bg-red-800 text-white text-xs font-semibold disabled:opacity-40">{deleting ? "Suppression…" : "Supprimer définitivement"}</button></div></div></div>}
  </div>;
}
