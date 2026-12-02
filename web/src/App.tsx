import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useLanceState, useLiveEvents } from "./api";
import { AoVivo } from "./pages/AoVivo";
import { Clipes } from "./pages/Clipes";
import { Configuracoes } from "./pages/Configuracoes";
import { Inicio } from "./pages/Inicio";
import { Montagem } from "./pages/Montagem";
import { Publicacao } from "./pages/Publicacao";
import { Logo } from "./Logo";
import { applyTheme, savedTheme } from "./theme";
import type { ThemeChoice } from "./theme";

// icones de traco, na cor do texto (sem emoji)
const ICON: Record<string, ReactNode> = {
  inicio: <path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z" />,
  "ao-vivo": (
    <>
      <circle cx="12" cy="12" r="2" />
      <path d="M16.2 7.8a6 6 0 0 1 0 8.4M7.8 16.2a6 6 0 0 1 0-8.4M19 5a10 10 0 0 1 0 14M5 19A10 10 0 0 1 5 5" />
    </>
  ),
  clipes: (
    <>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M10 9l5 3-5 3z" />
    </>
  ),
  montagem: (
    <>
      <path d="M12 3a9 9 0 1 0 0 18c1 0 1.5-.8 1.5-1.6 0-1.1-.9-1.4-.9-2.4 0-.9.8-1.5 1.7-1.5H17a4 4 0 0 0 4-4c0-4.7-4-8.5-9-8.5z" />
      <circle cx="7.5" cy="11" r="1" />
      <circle cx="11" cy="7" r="1" />
      <circle cx="15.5" cy="8" r="1" />
    </>
  ),
  publicacao: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" />
    </>
  ),
  configuracoes: (
    <>
      <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12" />
      <circle cx="16" cy="6" r="2" />
      <circle cx="10" cy="12" r="2" />
      <circle cx="18" cy="18" r="2" />
    </>
  ),
};

// short: o rotulo na tela estreita, onde os seis cabem lado a lado
const NAV = [
  { id: "inicio", label: "Início", short: "Início" },
  { id: "ao-vivo", label: "Lives", short: "Lives" },
  { id: "clipes", label: "Clipes", short: "Clipes" },
  { id: "montagem", label: "Estilo do vídeo", short: "Estilo" },
  { id: "publicacao", label: "Canal", short: "Canal" },
  { id: "configuracoes", label: "Ajustes", short: "Ajustes" },
] as const;
type Route = (typeof NAV)[number]["id"];

// enderecos antigos continuam abrindo (a Revisao virou parte de Clipes)
const ALIAS: Record<string, Route> = {
  revisao: "clipes",
  custos: "configuracoes",
  lives: "ao-vivo",
  canal: "publicacao",
  ajustes: "configuracoes",
  estilo: "montagem",
};

// "#/ao-vivo?vod": a tela e o pedaco dela para abrir (a tela le o resto sozinha)
function readRoute(): Route {
  const hash = window.location.hash.replace("#/", "").split("?")[0];
  const raw = ALIAS[hash] || hash;
  return (NAV.find((n) => n.id === raw)?.id ?? "inicio") as Route;
}

function useRoute(): Route {
  const [route, setRoute] = useState<Route>(readRoute);
  useEffect(() => {
    const on = () => setRoute(readRoute());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

function Screen({ route }: { route: Route }) {
  switch (route) {
    case "inicio":
      return <Inicio />;
    case "ao-vivo":
      return <AoVivo />;
    case "clipes":
      return <Clipes />;
    case "montagem":
      return <Montagem />;
    case "publicacao":
      return <Publicacao />;
    case "configuracoes":
      return <Configuracoes />;
  }
}

const THEMES: [ThemeChoice, string][] = [
  ["system", "Sistema"],
  ["light", "Claro"],
  ["dark", "Escuro"],
];

// claro, escuro ou seguir o sistema; fica neste navegador
function ThemeSwitch() {
  const [choice, setChoice] = useState<ThemeChoice>(savedTheme);
  return (
    <div role="radiogroup" aria-label="Tema" className="flex gap-0.5 rounded-[9px] bg-muted p-0.5">
      {THEMES.map(([v, l]) => (
        <button
          key={v}
          role="radio"
          aria-checked={choice === v}
          onClick={() => {
            setChoice(v);
            applyTheme(v);
          }}
          className={`flex-1 rounded-[7px] px-2 py-1 text-footnote ${choice === v ? "bg-surface font-semibold text-fg" : "text-fg-muted"}`}
        >
          {l}
        </button>
      ))}
    </div>
  );
}

export function App() {
  const route = useRoute();
  const state = useLanceState();
  const realtime = useLiveEvents();
  const live = state.data?.streams.filter((s) => s.live).length ?? 0;
  const pending = state.data?.review_pending ?? 0;

  return (
    <div className="flex h-full flex-col md:flex-row">
      <nav className="flex shrink-0 flex-col border-line bg-sidebar md:w-[248px] md:border-r">
        <a href="#/inicio" className="px-5 py-3 md:px-5 md:pb-7 md:pt-6">
          <Logo />
        </a>
        <ul className="grid grid-cols-6 gap-0.5 px-1 pb-1 md:flex md:flex-col md:gap-0.5 md:px-3 md:pb-0">
          {NAV.map((n) => (
            <li key={n.id}>
              <a
                href={`#/${n.id}`}
                aria-current={route === n.id ? "page" : undefined}
                className={`relative flex flex-col items-center gap-1 whitespace-nowrap rounded-[10px] px-1 py-2 text-caption md:h-10 md:flex-row md:gap-3 md:px-2.5 md:py-0 md:text-body ${
                  route === n.id ? "bg-muted font-semibold" : "hover:bg-muted/60"
                }`}
              >
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  {ICON[n.id]}
                </svg>
                <span className="md:hidden">{n.short}</span>
                <span className="hidden md:inline">{n.label}</span>
                {n.id === "ao-vivo" && live > 0 && (
                  <span
                    className="absolute right-2 top-1.5 size-2 rounded-full bg-live md:static md:ml-auto"
                    aria-label={`${live} no ar`}
                  />
                )}
                {n.id === "clipes" && pending > 0 && (
                  <span className="absolute right-0 top-0.5 rounded-full bg-accent px-1.5 text-caption font-bold text-[#141414] md:static md:ml-auto md:bg-transparent md:px-0 md:text-footnote md:font-semibold md:text-fg-muted">
                    {pending}
                  </span>
                )}
              </a>
            </li>
          ))}
        </ul>
        <div className="mt-auto hidden space-y-3 px-4 py-5 md:block">
          <ThemeSwitch />
          <div className="text-footnote text-fg-subtle">
            <span className={`mr-1.5 inline-block size-1.5 rounded-full ${realtime ? "bg-live" : "bg-warn"}`} />
            {state.isError ? "servidor fora" : `${live} no ar · ${realtime ? "tempo real" : "reconectando"}`}
          </div>
        </div>
      </nav>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <Screen route={route} />
      </main>
    </div>
  );
}
