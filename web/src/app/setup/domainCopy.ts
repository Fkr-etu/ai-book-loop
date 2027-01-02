import { BookOpen, Lightbulb, MapPin, Plus, Sparkles, UserRound } from "lucide-react";

type SetupIcon = typeof BookOpen;

export interface SetupCopy {
  stepTitles: [string, string, string];
  sidebarText: string;
  defaultTheme: string;
  step1: {
    eyebrow: string;
    title: string;
    text: string;
    titlePlaceholder: string;
    themeLabel: string;
    themeOptions: string[];
    premiseLabel: string;
    premiseHint: string;
    premisePlaceholder: string;
  };
  step2: {
    eyebrow: string;
    title: string;
    text: string;
    intentLabel: string;
    intentAriaLabel: string;
    intentPlaceholder: string;
    suggestions: string[];
    showAudienceTone: boolean;
    constraintsHint: string;
  };
  step3: {
    eyebrow: string;
    title: string;
    text: string;
    elementTypes: { type: string; icon: SetupIcon }[];
    emptyHintTitle: string;
    emptyHintText: string;
  };
  review: {
    subjectLabel: string;
    directionLabel: string;
    elementsLabel: string;
    themeEmptyHint: string;
    intentEmptyHint: string;
    reviewText: string;
    finalCta: string;
  };
}

const BOOK_COPY: SetupCopy = {
  stepTitles: ["Votre histoire", "Votre direction", "Ce que vous avez déjà imaginé"],
  sidebarText: "Laissez des zones ouvertes. Votre histoire n’a pas besoin d’être entièrement définie pour commencer.",
  defaultTheme: "Projet narratif",
  step1: {
    eyebrow: "Votre histoire",
    title: "Parlez-nous de votre histoire",
    text: "Vous n’avez pas besoin d’avoir tout défini. Quelques éléments suffisent pour commencer.",
    titlePlaceholder: "Le dernier hiver, Projet sans titre…",
    themeLabel: "Quel type de récit écrivez-vous ?",
    themeOptions: ["Roman", "Policier", "Thriller", "Romance", "Fantasy", "Science-fiction", "Historique", "Littérature générale", "Jeunesse", "Autre"],
    premiseLabel: "De quoi parle votre histoire ?",
    premiseHint: "Parlez du point de départ, des personnages ou de l’idée qui vous donne envie d’écrire.",
    premisePlaceholder: "Une femme revient dans sa ville natale après quinze ans d’absence et découvre que quelqu’un connaît un secret qu’elle n’a jamais raconté…",
  },
  step2: {
    eyebrow: "Votre direction",
    title: "Qu’avez-vous envie de raconter ?",
    text: "Une émotion, une question, une idée ou simplement une envie d’écrire suffit.",
    intentLabel: "Qu’aimeriez-vous faire ressentir, raconter ou explorer ?",
    intentAriaLabel: "Qu'aimeriez-vous faire ressentir, raconter ou explorer ?",
    intentPlaceholder: "Créer une enquête où le lecteur doute constamment de la vérité…",
    suggestions: ["Créer du suspense", "Explorer la culpabilité", "Faire réfléchir", "Faire rire", "Créer de l’émotion"],
    showAudienceTone: true,
    constraintsHint: "Rester réaliste, une époque précise, un secret à préserver, une règle de narration…",
  },
  step3: {
    eyebrow: "Ce que vous avez déjà imaginé",
    title: "Quels éléments importants connaissez-vous déjà ?",
    text: "Personnages, lieux, époque, organisations, objets, événements… Ajoutez uniquement ce que vous connaissez déjà.",
    elementTypes: [
      { type: "Personnage", icon: UserRound }, { type: "Lieu", icon: MapPin }, { type: "Époque / contexte", icon: BookOpen },
      { type: "Organisation", icon: Sparkles }, { type: "Objet", icon: BookOpen }, { type: "Règle", icon: Lightbulb },
      { type: "Événement", icon: Sparkles }, { type: "Autre", icon: Plus },
    ],
    emptyHintTitle: "Rien de défini ?",
    emptyHintText: "C’est parfaitement normal. Vous pourrez construire ces éléments dans l’Atelier.",
  },
  review: {
    subjectLabel: "Votre histoire",
    directionLabel: "Votre direction",
    elementsLabel: "Éléments importants",
    themeEmptyHint: "Genre encore ouvert",
    intentEmptyHint: "Vous n’avez pas encore défini de direction précise.",
    reviewText: "Relisez rapidement. Vous pourrez tout modifier ensuite dans l’Atelier.",
    finalCta: "C’est bien ça — commencer l’atelier",
  },
};

const THESIS_COPY: SetupCopy = {
  stepTitles: ["Votre recherche", "Votre intention", "Vos acquis"],
  sidebarText: "Laissez des zones ouvertes. Votre projet n’a pas besoin d’être entièrement défini pour commencer.",
  defaultTheme: "Corpus de recherche",
  step1: {
    eyebrow: "Votre recherche",
    title: "Parlez-nous de votre recherche",
    text: "Vous n’avez pas besoin d’avoir tout défini. Quelques éléments suffisent pour commencer.",
    titlePlaceholder: "Le nom de votre thèse, Projet sans titre…",
    themeLabel: "Quel est votre champ de recherche ?",
    themeOptions: ["Sciences", "Médecine", "Droit", "Lettres", "Sciences humaines", "Ingénierie", "Autre"],
    premiseLabel: "Quelle est votre question de recherche ?",
    premiseHint: "Présentez le problème, le corpus ou l’hypothèse qui guide votre travail.",
    premisePlaceholder: "Évaluer l’effet d’une méthode pédagogique sur la réussite d’étudiants de première année…",
  },
  step2: {
    eyebrow: "Votre intention",
    title: "Que voulez-vous démontrer ou explorer ?",
    text: "Une hypothèse, une question ou un résultat attendu suffit.",
    intentLabel: "Que cherchez-vous à établir ou à comprendre ?",
    intentAriaLabel: "Que cherchez-vous à établir ou à comprendre ?",
    intentPlaceholder: "Comparer deux approches et mesurer leurs effets sur un résultat précis…",
    suggestions: ["Comparer deux approches", "Mesurer un effet", "Discuter une limite", "Proposer une hypothèse"],
    showAudienceTone: false,
    constraintsHint: "Une méthode imposée, une référence à citer, une limite à ne pas dépasser…",
  },
  step3: {
    eyebrow: "Vos acquis",
    title: "Quels éléments de recherche connaissez-vous déjà ?",
    text: "Sources, méthodes, résultats, références… Ajoutez uniquement ce que vous connaissez déjà.",
    elementTypes: [
      { type: "Source", icon: BookOpen }, { type: "Méthode", icon: Lightbulb }, { type: "Résultat", icon: Sparkles },
      { type: "Référence", icon: MapPin }, { type: "Hypothèse", icon: Lightbulb }, { type: "Autre", icon: Plus },
    ],
    emptyHintTitle: "Rien de défini ?",
    emptyHintText: "C’est parfaitement normal. Vous pourrez construire ces éléments dans votre espace recherche.",
  },
  review: {
    subjectLabel: "Votre sujet",
    directionLabel: "Votre intention",
    elementsLabel: "Éléments de recherche",
    themeEmptyHint: "Champ encore ouvert",
    intentEmptyHint: "Vous n’avez pas encore défini d’intention précise.",
    reviewText: "Relisez rapidement. Vous pourrez tout modifier ensuite dans votre espace recherche.",
    finalCta: "C’est bien ça — ouvrir mon espace",
  },
};

const DOCUMENTATION_COPY: SetupCopy = {
  stepTitles: ["Votre documentation", "Votre intention", "Vos acquis"],
  sidebarText: "Laissez des zones ouvertes. Votre projet n’a pas besoin d’être entièrement défini pour commencer.",
  defaultTheme: "Documentation technique",
  step1: {
    eyebrow: "Votre documentation",
    title: "Parlez-nous de votre documentation",
    text: "Vous n’avez pas besoin d’avoir tout défini. Quelques éléments suffisent pour commencer.",
    titlePlaceholder: "Le nom du produit ou du sujet, Projet sans titre…",
    themeLabel: "Quel type de documentation ?",
    themeOptions: ["API", "Guide utilisateur", "Architecture", "Processus", "Référence", "Autre"],
    premiseLabel: "Que doit couvrir cette documentation ?",
    premiseHint: "Décrivez le produit, le périmètre ou le problème que cette documentation résout.",
    premisePlaceholder: "Documenter l’installation et la configuration initiale d’un outil interne…",
  },
  step2: {
    eyebrow: "Votre intention",
    title: "Que doit permettre cette documentation ?",
    text: "Un usage, un problème à résoudre ou un objectif précis suffit.",
    intentLabel: "Que doit pouvoir faire le lecteur ?",
    intentAriaLabel: "Que doit pouvoir faire le lecteur ?",
    intentPlaceholder: "Permettre à un nouvel utilisateur de configurer le produit sans assistance…",
    suggestions: ["Réduire les erreurs", "Accélérer la prise en main", "Documenter un changement", "Clarifier un processus"],
    showAudienceTone: false,
    constraintsHint: "Une version à supporter, un format imposé, une règle de style à respecter…",
  },
  step3: {
    eyebrow: "Vos acquis",
    title: "Que savez-vous déjà de ce sujet ?",
    text: "Règles, processus, outils, références… Ajoutez uniquement ce que vous connaissez déjà.",
    elementTypes: [
      { type: "Règle", icon: Lightbulb }, { type: "Processus", icon: Sparkles }, { type: "Outil", icon: BookOpen },
      { type: "Référence", icon: MapPin }, { type: "Autre", icon: Plus },
    ],
    emptyHintTitle: "Rien de défini ?",
    emptyHintText: "C’est parfaitement normal. Vous pourrez construire ces éléments dans votre espace documentation.",
  },
  review: {
    subjectLabel: "Votre sujet",
    directionLabel: "Votre intention",
    elementsLabel: "Éléments documentés",
    themeEmptyHint: "Type encore ouvert",
    intentEmptyHint: "Vous n’avez pas encore défini d’intention précise.",
    reviewText: "Relisez rapidement. Vous pourrez tout modifier ensuite dans votre espace documentation.",
    finalCta: "C’est bien ça — ouvrir mon espace",
  },
};

export function getSetupCopy(domain: string): SetupCopy {
  if (domain === "academic-thesis") return THESIS_COPY;
  if (domain === "technical-documentation") return DOCUMENTATION_COPY;
  return BOOK_COPY;
}
