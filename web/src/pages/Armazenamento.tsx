import { useState } from "react";
import { postData, useStorage } from "../api";
import { Card, Empty } from "../ui";

export function gb(bytes: number): string {
  const v = bytes / 1024 ** 3;
  return `${v >= 10 ? v.toFixed(0) : v.toFixed(1)} GB`.replace(".", ",");
}

// quanto o lance ocupa no disco e um botao para liberar cada tipo de arquivo
export function ArmazenamentoBody() {
  const q = useStorage();
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const s = q.data;
  if (!s) return <Empty>{q.isError ? "Não deu para ler o disco." : "Medindo…"}</Empty>;
  const used = s.total - s.free;
  const low = s.free < 20 * 1024 ** 3;

  async function clean(key: string, label: string, bytes: number) {
    if (!window.confirm(`Apagar ${label.toLowerCase()} (${gb(bytes)})? Não dá para desfazer.`)) return;
    setBusy(key);
    setMsg("");
    const r = await postData<{ removed: number; bytes_freed: number }>("/api/storage/clean", { key });
    setBusy("");
    setMsg(r.ok && r.data ? `${label}: liberou ${gb(r.data.bytes_freed)}` : r.error || "não deu para apagar");
    q.refetch();
  }

  return (
    <div className="space-y-4">
      <Card title="Disco">
        <div className="space-y-2">
          <div className="flex justify-between text-body">
            <span>{gb(s.free)} livres</span>
            <span className="text-fg-muted">de {gb(s.total)}</span>
          </div>
          <div
            className="h-2.5 overflow-hidden rounded-full bg-muted"
            role="progressbar"
            aria-label="disco usado"
            aria-valuenow={Math.round((used / s.total) * 100)}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div className={`h-full rounded-full ${low ? "bg-danger" : "bg-accent"}`} style={{ width: `${(used / s.total) * 100}%` }} />
          </div>
          {low && (
            <p className="text-footnote text-danger">
              Pouco espaço: importação de VOD e render de clipe podem falhar. Libere abaixo.
            </p>
          )}
        </div>
      </Card>
      <Card title="O que o lance guarda">
        <ul className="divide-y divide-line">
          {s.items.map((it) => (
            <li key={it.key} className="flex flex-wrap items-center gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{it.label}</p>
                <p className="text-footnote text-fg-subtle">{it.hint}</p>
              </div>
              <span className="text-body tabular-nums text-fg-muted">
                {gb(it.bytes)} · {it.count}
              </span>
              <button
                onClick={() => clean(it.key, it.label, it.bytes)}
                disabled={!it.count || !!busy}
                className="rounded-lg border border-line px-3 py-1.5 disabled:opacity-40"
              >
                {busy === it.key ? "apagando…" : "Liberar"}
              </button>
            </li>
          ))}
        </ul>
        {msg && (
          <p role="status" className="mt-3 text-body">
            {msg}
          </p>
        )}
        <p className="mt-3 text-footnote text-fg-subtle">
          Clipe aprovado ou na revisão nunca sai daqui. O VOD importado já é apagado sozinho quando termina de ser
          cortado, e a limpeza automática (Como o lance trabalha → Limpeza) tira sobras de download com mais de 1 dia.
        </p>
      </Card>
    </div>
  );
}
