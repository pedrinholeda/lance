import { useState } from "react";
import { postData } from "./api";

type Result = { url: string; duration: number; clips: number[]; chapters: string[]; path: string };

function today() {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

// melhores da live: os clipes de maior nota do dia num video so, com capitulos
export function Compilado({ slugs }: { slugs: string[] }) {
  const [slug, setSlug] = useState(slugs[0] || "");
  const [day, setDay] = useState(today());
  const [top, setTop] = useState(5);
  const [theme, setTheme] = useState("");
  const [days, setDays] = useState(1);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [res, setRes] = useState<Result | null>(null);

  async function build() {
    setBusy(true);
    setErr("");
    setRes(null);
    const r = await postData<Result>("/api/compilation", {
      slug: slug || slugs[0],
      day,
      top,
      theme: theme || null,
      days,
    });
    setBusy(false);
    if (!r.ok || !r.data) return setErr(r.error || "não deu para montar");
    setRes(r.data);
  }

  const field = "rounded-lg border border-line bg-bg px-3 py-2";
  if (!slugs.length) return <p className="text-fg-subtle">Ainda não há clipes para juntar.</p>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <select value={slug} onChange={(e) => setSlug(e.target.value)} aria-label="live" className={field}>
          {slugs.map((s) => (
            <option key={s}>{s}</option>
          ))}
          <option value="todas">todas as lives</option>
        </select>
        <select value={theme} onChange={(e) => setTheme(e.target.value)} aria-label="tema" className={field}>
          {(
            [
              ["", "melhores de tudo"],
              ["bug", "bugs e glitches"],
              ["acidente", "acidentes e batidas"],
              ["susto", "sustos"],
              ["raiva", "raiva"],
              ["risada", "risadas"],
              ["jogada", "jogadas"],
            ] as [string, string][]
          ).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="período" className={field}>
          <option value={1}>do dia</option>
          <option value={7}>dos últimos 7 dias</option>
          <option value={30}>dos últimos 30 dias</option>
        </select>
        <input type="date" value={day} onChange={(e) => setDay(e.target.value)} aria-label="dia" className={field} />
        <select value={top} onChange={(e) => setTop(Number(e.target.value))} aria-label="quantos clipes" className={field}>
          {[3, 4, 5, 6, 8].map((n) => (
            <option key={n} value={n}>
              até {n} clipes
            </option>
          ))}
        </select>
        <button
          onClick={build}
          disabled={busy}
          className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-50"
        >
          {busy ? "Montando… (uns segundos)" : "Montar compilado"}
        </button>
      </div>
      {err && <p className="text-footnote text-danger">{err}</p>}
      {res && (
        <div className="grid gap-3 sm:grid-cols-[200px_1fr]">
          <video src={`${res.url}?t=${res.clips.join("-")}`} controls className="aspect-[9/16] w-full rounded-lg bg-black" />
          <div className="space-y-2">
            <p className="text-fg-muted">
              {res.clips.length} clipes, {Math.round(res.duration)}s. Capítulos para a descrição:
            </p>
            <pre className="whitespace-pre-wrap rounded-lg bg-muted p-3 text-footnote">{res.chapters.join("\n")}</pre>
            <p className="text-footnote text-fg-subtle">Salvo em {res.path}</p>
          </div>
        </div>
      )}
      <p className="text-footnote text-fg-subtle">
        Escolhe pela nota (aprovado na Revisão vem antes, rejeitado nunca entra), até 3 minutos, na ordem em que
        aconteceu. O tema vem do juiz em cada clipe novo (clipes antigos não têm). Não gasta API.
      </p>
    </div>
  );
}
