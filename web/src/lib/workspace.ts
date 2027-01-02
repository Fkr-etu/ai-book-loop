export interface WorkspaceProject {
  id: string;
  domain?: string | null;
}

export function workspaceHref(project: WorkspaceProject): string {
  const bookId = encodeURIComponent(project.id);
  return project.domain === "academic-thesis" ? `/thesis?bookId=${bookId}` : `/studio?bookId=${bookId}`;
}

export function workspaceLabel(project: WorkspaceProject): string {
  return project.domain === "academic-thesis" ? "Ouvrir l’espace recherche" : "Ouvrir l'Atelier";
}
