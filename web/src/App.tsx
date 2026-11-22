import { useEffect, useState } from "react";
import { useLanceState, useLiveEvents } from "./api";
import { AoVivo } from "./pages/AoVivo";
import { Clipes } from "./pages/Clipes";
import { Configuracoes } from "./pages/Configuracoes";
import { Custos } from "./pages/Custos";
import { Inicio } from "./pages/Inicio";
import { Montagem } from "./pages/Montagem";
import { Publicacao } from "./pages/Publicacao";
import { Revisao } from "./pages/Revisao";

const NAV = [
  { id: "inicio", label: "Primeiros passos" },
  { id: "ao-vivo", label: "Ao vivo" },
  { id: "revisao", label: "Revisão" },
  { id: "clipes", label: "Clipes" },
  { id: "montagem", label: "Montagem" },
  { id: "publicacao", label: "Publicação" },
  { id: "custos", label: "Custos" },
  { id: "configuracoes", label: "Configurações" },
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

export function App() {
  const route = useRoute();
  const state = useLanceState();
  const realtime = useLiveEvents();
  const live = state.data?.streams.filter((s) => s.live).length ?? 0;
  const pending = state.data?.review_pending ?? 0;

  return (
    <div className="flex h-full flex-col md:flex-row">
      <nav className="flex shrink-0 flex-col border-line bg-sidebar md:w-56 md:border-r">
        <div className="flex items-center gap-2 px-4 py-4">
          <span className="size-2.5 rounded-sm bg-accent" />
          <span className="text-[15px] font-bold">lance</span>
        </div>
        <ul className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col md:pb-0">
          {NAV.map((n) => (
            <li key={n.id}>
              <a
                href={`#/${n.id}`}
                className={`block whitespace-nowrap rounded-lg px-3 py-2.5 ${
                  route === n.id ? "bg-muted font-semibold" : "text-fg-muted hover:bg-muted"
                }`}
              >
                {n.label}
                {n.id === "revisao" && pending > 0 && (
                  <span className="ml-2 rounded-full bg-accent px-1.5 text-[11px] font-bold text-[#141414]">
                    {pending}
                  </span>
                )}
              </a>
            </li>
          ))}
        </ul>
        <div className="mt-auto hidden border-t border-line px-4 py-3 text-[12px] text-fg-subtle md:block">
          <span className={`mr-1 inline-block size-1.5 rounded-full ${realtime ? "bg-live" : "bg-warn"}`} />
          {state.isError ? "servidor fora" : `${live} no ar · ${realtime ? "tempo real" : "reconectando"}`} ·{" "}
          <a href="/" className="underline underline-offset-2">
            painel atual
          </a>
        </div>
      </nav>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <Screen route={route} />
      </main>
    </div>
  );
}
