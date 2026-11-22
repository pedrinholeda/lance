import { AddLive } from "../AddLive";
import { useSetup } from "../api";
import { Card, Empty, Page } from "../ui";

const LINKS: Record<string, string> = {
  budget: "#/configuracoes",
  youtube: "#/publicacao",
  faces: "#/revisao",
};

export function Inicio() {
  const q = useSetup();
  const s = q.data;

  return (
    <Page title="Primeiros passos" sub="O que falta para o lance acompanhar as lives e cortar sozinho.">
      {!s ? (
        <Empty>{q.isError ? "Não deu para ler o estado." : "Carregando…"}</Empty>
      ) : (
        <>
          <div className="rounded-xl border border-line bg-surface p-4">
            <div className="flex items-center justify-between">
              <span className="font-semibold">
                {s.ready ? "Tudo pronto para cortar" : `${s.done} de ${s.total} passos prontos`}
              </span>
              <span className="text-[12px] text-fg-subtle">os opcionais não contam</span>
            </div>
            <div
              className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted"
              role="progressbar"
              aria-valuenow={s.done}
              aria-valuemax={s.total}
            >
              <div className="h-full bg-accent" style={{ width: `${(s.done / Math.max(1, s.total)) * 100}%` }} />
            </div>
          </div>

          <Card title="Cadastrar uma live">
            <AddLive />
          </Card>

          <Card title="Checklist">
            <ul className="divide-y divide-line">
              {s.steps.map((step) => (
                <li key={step.id} className="flex gap-3 py-3">
                  <span
                    aria-label={step.done ? "pronto" : "falta"}
                    className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                      step.done ? "bg-accent text-[#141414]" : "border border-line text-fg-subtle"
                    }`}
                  >
                    {step.done ? "✓" : ""}
                  </span>
                  <div className="min-w-0">
                    <div className={step.done ? "text-fg-muted" : "font-medium"}>
                      {step.label}
                      {step.optional && <span className="ml-2 text-[11px] text-fg-subtle">opcional</span>}
                    </div>
                    {!step.done && (
                      <p className="text-[12px] text-fg-subtle">
                        {step.how}
                        {LINKS[step.id] && (
                          <a href={LINKS[step.id]} className="ml-1 underline">
                            abrir
                          </a>
                        )}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
          <p className="text-[12px] text-fg-subtle">
            Chaves de API ficam no arquivo .env, que o painel nunca lê de volta. Depois de mudar o .env, feche e abra o
            lance (iniciar.bat).
          </p>
        </>
      )}
    </Page>
  );
}
