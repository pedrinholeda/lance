import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useLanceState, useLiveEvents } from "./api";
import { AoVivo } from "./pages/AoVivo";
import { Clipes } from "./pages/Clipes";
import { Configuracoes } from "./pages/Configuracoes";
import { Custos } from "./pages/Custos";
import { Inicio } from "./pages/Inicio";
import { Montagem } from "./pages/Montagem";
import { Publicacao } from "./pages/Publicacao";
import { Revisao } from "./pages/Revisao";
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
  revisao: <path d="M9 11l3 3 8-8M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9" />,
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
  custos: <path d="M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />,
  configuracoes: (
    <>
      <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12" />
      <circle cx="16" cy="6" r="2" />
      <circle cx="10" cy="12" r="2" />
      <circle cx="18" cy="18" r="2" />
    </>
  ),
};

const NAV = [
  { id: "inicio", label: "Início" },
  { id: "ao-vivo", label: "Lives" },
  { id: "revisao", label: "Revisão" },
  { id: "clipes", label: "Clipes" },
  { id: "montagem", label: "Estilo do vídeo" },
  { id: "publicacao", label: "Canal" },
  { id: "custos", label: "Gastos" },
  { id: "configuracoes", label: "Ajustes" },
] as const;
type Route = (typeof NAV)[number]["id"];

function readRoute(): Route {
  const raw = window.location.hash.replace("#/", "");
  return (NAV.find((n) => n.id === raw)?.id ?? "ao-vivo") as Route;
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
    case "revisao":
      return <Revisao />;
    case "publicacao":
      return <Publicacao />;
    case "custos":
      return <Custos />;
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
    <div role="radiogroup" aria-label="Tema" className="flex gap-1 rounded-lg bg-muted p-1">
      {THEMES.map(([v, l]) => (
        <button
          key={v}
          role="radio"
          aria-checked={choice === v}
          onClick={() => {
            setChoice(v);
            applyTheme(v);
          }}
          className={`flex-1 rounded-md px-2 py-1 text-[12px] ${choice === v ? "bg-surface font-semibold text-fg" : "text-fg-muted"}`}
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
      <nav className="flex shrink-0 flex-col border-line bg-sidebar md:w-60 md:border-r">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <span className="flex size-7 items-center justify-center rounded-lg bg-accent text-[14px] font-bold text-[#141414]">
            L
          </span>
          <span className="text-[16px] font-bold">lance</span>
        </div>
        <ul className="flex gap-1 overflow-x-auto px-3 pb-2 md:flex-col md:pb-0">
          {NAV.map((n) => (
            <li key={n.id}>
              <a
                href={`#/${n.id}`}
                className={`flex items-center gap-3 whitespace-nowrap rounded-xl px-3 py-2.5 ${
                  route === n.id ? "bg-muted font-semibold" : "text-fg-muted hover:bg-muted"
                }`}
              >
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  {ICON[n.id]}
                </svg>
                {n.label}
                {n.id === "ao-vivo" && live > 0 && (
                  <span className="ml-auto size-2 rounded-full bg-live" aria-label={`${live} no ar`} />
                )}
                {n.id === "revisao" && pending > 0 && (
                  <span className="ml-auto rounded-full bg-accent px-2 text-[12px] font-bold text-[#141414]">
                    {pending}
                  </span>
                )}
              </a>
            </li>
          ))}
        </ul>
        <div className="mt-auto hidden space-y-3 border-t border-line px-4 py-4 md:block">
          <ThemeSwitch />
          <div className="text-[12px] text-fg-subtle">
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
