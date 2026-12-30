import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { ReactNode } from "react";
import { ORDER_TEXT, postJson, useLanceState, usePublish } from "../api";
import type { PubJob, Publish } from "../api";
import { Identity } from "../Identity";
import { Card, Empty, Page, Score, when } from "../ui";

const PRIVACY: Record<string, string> = { unlisted: "não listado", public: "público", private: "privado" };

function Stat({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="text-footnote text-fg-subtle">{label}</div>
      <div className={`mt-1 text-headline font-bold ${tone ?? ""}`}>{value}</div>
      {note && <div className="text-footnote text-fg-muted">{note}</div>}
    </div>
  );
}

function jobLine(j: PubJob) {
  if (j.state === "uploading") return "enviando agora";
  if (j.state === "failed") return "desistiu: resolva o erro e tente de novo";
  if (j.state === "interrupted") return "espera você conferir";
  if (j.attempts > 0) return `tentativa ${j.attempts + 1} ${when(j.next_try)}`;
  if (j.publish_at && j.publish_at > Date.now() / 1000 + 90) return `sai ${when(j.publish_at)}`;
  return "sai no próximo ciclo";
}

const BADGE: Record<PubJob["state"], string> = {
  uploading: "bg-info/15 text-info",
  queued: "bg-muted text-fg-muted",
  failed: "bg-danger/15 text-danger",
  interrupted: "bg-danger/15 text-danger",
};
const STATE: Record<PubJob["state"], string> = {
  uploading: "enviando",
  queued: "na fila",
  failed: "falhou",
  interrupted: "parou no meio",
};

function Header({ d }: { d: Publish }) {
  const full = d.quota.used_today >= d.quota.limit;
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Stat
        label="Conta do YouTube"
        value={d.account.ready ? "conectada" : "não conectada"}
        tone={d.account.ready ? "" : "text-warn"}
        note={d.account.ready ? `envia como ${PRIVACY[d.auto.privacy] ?? d.auto.privacy}` : "veja abaixo como conectar"}
      />
      <Stat
        label="Envios hoje"
        value={`${d.quota.used_today} de ~${d.quota.limit}`}
        tone={full ? "text-warn" : ""}
        note={full ? "cota padrão do dia acabou" : "cota padrão do Google"}
      />
      <Stat
        label="Publicar sozinho"
        value={d.auto.on ? `${d.auto.daily_max} por dia` : "desligado"}
        note={
          !d.auto.on
            ? "tudo passa por você"
            : d.auto.ahead
              ? "agendado no YouTube: sai com o PC desligado"
              : `só aprovados, ${ORDER_TEXT[d.auto.order] ?? ORDER_TEXT.nota}`
        }
      />
      <Stat
        label="Próximo horário"
        value={d.auto.next_slot ? when(d.auto.next_slot) : "—"}
        note={d.auto.on ? d.auto.hours.map((h) => `${h}h`).join(" · ") : "ligue o publicar sozinho"}
      />
    </div>
  );
}

// lista longa em páginas: "1–10 de 45" e anterior/próxima
function Paged<T>({ items, per, children }: { items: T[]; per: number; children: (page: T[]) => ReactNode }) {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(items.length / per));
  const cur = Math.min(page, pages - 1);
  const start = cur * per;
  const nav = "rounded-lg px-2.5 py-1 hover:bg-muted disabled:opacity-40 disabled:hover:bg-transparent";
  return (
    <>
      {children(items.slice(start, start + per))}
      {pages > 1 && (
        <div className="mt-2 flex items-center justify-between text-footnote text-fg-muted">
          <span className="tabular-nums">
            {start + 1}–{Math.min(start + per, items.length)} de {items.length}
          </span>
          <span className="flex gap-1">
            <button className={nav} disabled={cur === 0} onClick={() => setPage(cur - 1)} aria-label="página anterior">
              ‹ Anterior
            </button>
            <button
              className={nav}
              disabled={cur >= pages - 1}
              onClick={() => setPage(cur + 1)}
              aria-label="próxima página"
            >
              Próxima ›
            </button>
          </span>
        </div>
      )}
    </>
  );
}

// esperando o Google: se abriu no navegador errado, abre aqui, copia o link ou recomeça na hora
function ConnectWaiting({ url, onRestart }: { url: string | null; onRestart: () => void }) {
  const [copied, setCopied] = useState(false);
  const link = "font-semibold text-accent hover:underline";
  return (
    <div className="w-full rounded-lg bg-muted px-3 py-2 text-footnote">
      <p className="font-semibold">Autorize no Google para terminar.</p>
      <p className="text-fg-muted">
        Abri a página no navegador padrão. Abriu no lugar errado ou fechou a aba?
      </p>
      <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
        {url && (
          <>
            <a href={url} target="_blank" rel="noreferrer" className={link}>
              Abrir neste navegador
            </a>
            <button
              className={link}
              onClick={() =>
                navigator.clipboard?.writeText(url).then(() => {
                  setCopied(true);
                  setTimeout(() => setCopied(false), 2000);
                })
              }
            >
              {copied ? "Link copiado" : "Copiar link"}
            </button>
          </>
        )}
        <button className={link} onClick={onRestart}>
          Recomeçar
        </button>
      </p>
    </div>
  );
}

// contas do YouTube: cada live publica pela sua; conectar abre o Google neste computador
function Accounts({ d, onChange }: { d: Publish; onChange: () => void }) {
  const state = useLanceState();
  const [newId, setNewId] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [err, setErr] = useState("");
  const streams = (state.data?.streams || []).filter((s) => s.status === "active");
  const okId = /^[a-z0-9][a-z0-9-]{0,31}$/.test(newId) && !d.accounts.some((a) => a.id === newId);

  async function call(url: string, body: unknown = {}) {
    setErr("");
    const r = await postJson(url, body);
    if (!r.ok) setErr(r.error || "não deu certo");
    onChange();
  }

  return (
    <div className="space-y-4">
      <ul className="divide-y divide-line">
        {d.accounts.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-3 py-3">
            <span
              className={`size-2 rounded-full ${a.connected ? "bg-live" : "bg-fg-subtle"}`}
              aria-label={a.connected ? "conectada" : "não conectada"}
            />
            <span className="font-semibold">{a.name}</span>
            {a.name !== a.id && <span className="text-footnote text-fg-subtle">{a.id}</span>}
            <span className="text-footnote text-fg-muted">
              {a.lives.length ? `publica ${a.lives.join(", ")}` : "nenhuma live"}
            </span>
            {a.handle && <span className="text-footnote text-fg-subtle">{a.handle}</span>}
            <span className="ml-auto flex gap-2">
              <button
                onClick={() => setEditing(editing === a.id ? null : a.id)}
                className="rounded-lg px-2.5 py-1 text-footnote text-fg-muted hover:bg-muted"
              >
                {editing === a.id ? "fechar" : "identidade"}
              </button>
              {a.connected ? (
                <button
                  onClick={() => {
                    if (window.confirm(`Desconectar ${a.name}? Os envios dessa conta param até conectar de novo.`))
                      call(`/api/accounts/${a.id}/disconnect`);
                  }}
                  className="rounded-lg px-2.5 py-1 text-footnote text-fg-subtle hover:bg-muted hover:text-danger"
                >
                  desconectar
                </button>
              ) : (
                !a.connecting && (
                  <button
                    onClick={() => call(`/api/accounts/${a.id}/connect`)}
                    className="rounded-lg bg-accent px-3 py-1 text-footnote font-semibold text-[#141414]"
                  >
                    Conectar
                  </button>
                )
              )}
            </span>
            {a.connected && a.reads === false && !a.connecting && (
              <p className="w-full text-footnote text-warn">
                Esta conta foi conectada antes de o lance ler as views: ela publica, mas as views não aparecem.{" "}
                <button
                  onClick={() => call(`/api/accounts/${a.id}/connect`)}
                  className="font-semibold underline"
                >
                  Conectar de novo
                </button>
              </p>
            )}
            {a.connecting && (
              <ConnectWaiting
                url={a.auth_url ?? null}
                onRestart={() => call(`/api/accounts/${a.id}/connect`, { restart: true })}
              />
            )}
            {a.error && <p className="w-full text-footnote text-danger">{a.error}</p>}
            {editing === a.id && <Identity acc={a} onSaved={onChange} />}
          </li>
        ))}
      </ul>

      <div className="flex flex-wrap items-center gap-2">
        <input
          value={newId}
          onChange={(e) => setNewId(e.target.value.toLowerCase())}
          placeholder="nome-da-conta"
          aria-label="nome da nova conta"
          className="w-40 rounded-lg border border-line bg-bg px-3 py-1.5 text-footnote"
        />
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder="como aparece (opcional)"
          aria-label="nome que aparece"
          className="w-48 rounded-lg border border-line bg-bg px-3 py-1.5 text-footnote"
        />
        <button
          onClick={() => {
            call("/api/accounts", { id: newId, name: newName });
            setNewId("");
            setNewName("");
          }}
          disabled={!okId}
          className="rounded-lg border border-line px-3 py-1.5 text-footnote disabled:opacity-40"
        >
          + nova conta
        </button>
      </div>

      {streams.length > 0 && (
        <div className="space-y-2">
          <p className="text-footnote text-fg-muted">Por qual conta cada live publica</p>
          <ul className="space-y-2">
            {streams.map((s) => (
              <li key={s.slug} className="flex items-center justify-between gap-2">
                <span>{s.slug}</span>
                <select
                  value={s.account || "principal"}
                  onChange={(e) => call(`/api/streams/${encodeURIComponent(s.slug)}/account`, { account: e.target.value })}
                  aria-label={`conta da live ${s.slug}`}
                  className="rounded-lg border border-line bg-bg px-2 py-1 text-footnote"
                >
                  {d.accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </li>
            ))}
          </ul>
        </div>
      )}
      {err && <p className="text-footnote text-danger">{err}</p>}
      <p className="text-footnote text-fg-subtle">
        Conectar abre a autorização do Google no navegador deste computador: escolha o canal certo lá. Precisa do
        client_secret.json do Google Cloud na pasta do lance (docs/YOUTUBE.md). O token fica só neste computador.
      </p>
    </div>
  );
}

export function Publicacao() {
  const q = usePublish();
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const d = q.data;

  async function act(key: string, url: string, body: unknown = {}) {
    setBusy(key);
    setErr(null);
    const r = await postJson(url, body);
    setBusy(null);
    if (!r.ok) setErr(r.error || "não deu certo");
    await qc.invalidateQueries({ queryKey: ["publish"] });
    await qc.invalidateQueries({ queryKey: ["state"] });
  }

  // tirar da fila: o clipe volta para "Para revisar" (sai da fila e nao conta como voto)
  const [removed, setRemoved] = useState<{ id: number; title: string } | null>(null);
  async function unqueue(id: number, title: string) {
    await act(`t${id}`, "/api/clips/bulk", { ids: [id], action: "pending" });
    setRemoved({ id, title });
  }
  async function undoUnqueue() {
    if (!removed) return;
    await act(`t${removed.id}`, "/api/clips/bulk", { ids: [removed.id], action: "approve" });
    setRemoved(null);
  }

  const btn = "rounded-lg px-3 py-1.5 text-footnote font-semibold disabled:opacity-50";
  const [showRest, setShowRest] = useState(false);
  // assistir na propria lista: decide se fica ou sai da fila sem abrir o clipe
  const [watching, setWatching] = useState<number | null>(null);
  // com publicar sozinho: os proximos na ordem da fila; o resto fica recolhido
  const order = d?.auto.on ? d.auto.next_ids : [];
  const upNext = d
    ? order.length
      ? order.map((id) => d.ready.find((c) => c.id === id)!).filter(Boolean)
      : d.auto.on
        ? []
        : d.ready
    : [];
  const rest = d ? d.ready.filter((c) => !upNext.includes(c)) : [];

  function readyList(clips: typeof upNext) {
    if (!d) return null;
    return (
      <ul className="divide-y divide-line">
        {clips.map((c) => {
          const pos = order.indexOf(c.id);
          const at = pos >= 0 ? d.auto.next_at[pos] : undefined;
          return (
            <li key={c.id} className="flex flex-wrap items-center gap-3 py-3">
              {pos >= 0 && (
                <span className="w-24 shrink-0 text-footnote font-semibold tabular-nums text-accent-text">
                  {at ? when(at) : `${pos + 1}º`}
                </span>
              )}
              {c.score != null && <Score value={c.score} />}
              <span className="min-w-0 flex-1 truncate font-medium">{c.title}</span>
              {c.needs_title && (
                <span className="rounded-md bg-warn/15 px-1.5 py-0.5 text-caption text-warn">sem título</span>
              )}
              <span className="text-fg-subtle">{c.slug}</span>
              {c.has_file && (
                <button
                  className={`${btn} ${watching === c.id ? "bg-accent text-[#141414]" : "hover:bg-muted"}`}
                  aria-expanded={watching === c.id}
                  onClick={() => setWatching(watching === c.id ? null : c.id)}
                >
                  {watching === c.id ? "Fechar" : "▶ Assistir"}
                </button>
              )}
              <a href={`#/clipes?clip=${c.id}&aba=aprovados`} className={`${btn} hover:bg-muted`}>
                Editar
              </a>
              <button
                className={`${btn} text-fg-muted hover:bg-muted hover:text-danger`}
                disabled={busy !== null}
                title="volta para Para revisar; não publica"
                onClick={() => unqueue(c.id, c.title)}
              >
                {busy === `t${c.id}` ? "Tirando…" : "Tirar da fila"}
              </button>
              <button
                className={`${btn} bg-muted hover:bg-line`}
                disabled={busy !== null || !d.account.ready}
                title={d.account.ready ? "manda agora, fora da fila" : "conecte o YouTube primeiro"}
                onClick={() => act(`p${c.id}`, `/api/clip/${c.id}/publish`)}
              >
                {busy === `p${c.id}` ? "Pondo na fila…" : "Publicar agora"}
              </button>
              {watching === c.id && (
                <div className="w-full">
                  <video
                    key={c.id}
                    src={`/media/${c.id}.mp4?v=${Math.round(c.created_at)}`}
                    controls
                    autoPlay
                    playsInline
                    className="mx-auto max-h-[70vh] rounded-xl bg-black"
                  />
                </div>
              )}
            </li>
          );
        })}
      </ul>
    );
  }
  const accounts = d && (
    <Card title="Contas do YouTube">
            <Accounts
              d={d}
              onChange={() => {
                qc.invalidateQueries({ queryKey: ["publish"] });
                qc.invalidateQueries({ queryKey: ["state"] });
              }}
            />
          </Card>
  );

  return (
    <Page title="Canal" sub="Onde os clipes aprovados vão parar, e quando.">
      {!d ? (
        <Empty>{q.isError ? "Não deu para ler a publicação." : "Carregando…"}</Empty>
      ) : (
        <>
          <Header d={d} />
          {d.auto.on && d.system.windows && !d.auto.ahead && !d.system.autostart && (
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-warn/40 bg-warn/10 px-4 py-3">
              <p className="min-w-0 flex-1">
                Sem agendar no YouTube, o publicar sozinho só funciona com o lance aberto nos horários. Com privacidade
                pública, o lance agenda e o PC pode ficar desligado.
              </p>
              <button
                className={`${btn} bg-accent text-[#141414]`}
                disabled={busy !== null}
                onClick={() => act("autostart", "/api/system/autostart", { on: true })}
              >
                Abrir com o Windows
              </button>
            </div>
          )}
          {d.system.windows && (
            <div className="flex flex-wrap items-center gap-2 text-footnote text-fg-muted">
              <span>Ao ligar o PC:</span>
              {(
                [
                  [null, "nada"],
                  ["enviar", "enviar a fila e fechar"],
                  ["iniciar", "abrir o lance"],
                ] as const
              ).map(([mode, label]) => {
                const cur = d.system.autostart_mode ?? null;
                return (
                  <button
                    key={label}
                    aria-pressed={cur === mode}
                    disabled={busy !== null || cur === mode}
                    onClick={() =>
                      act("autostart", "/api/system/autostart", mode ? { on: true, mode } : { on: false })
                    }
                    className={`rounded-full px-3 py-1 ${cur === mode ? "bg-surface font-semibold text-fg" : "hover:bg-muted"}`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          )}

          {!d.account.ready && (
            <Card title="Conectar o YouTube">
              <ol className="list-decimal space-y-1.5 pl-5 text-fg-muted">
                <li className={d.account.client_secret ? "line-through opacity-60" : ""}>
                  Baixe o <code>client_secret.json</code> do Google Cloud (app do tipo desktop) e coloque na raiz do
                  lance ou em <code>work/</code>.
                </li>
                <li>
                  Em "Contas do YouTube", logo abaixo, clique em Conectar e escolha o canal no navegador que abrir.
                </li>
              </ol>
              <p className="mt-3 text-footnote text-fg-subtle">
                A autorização é feita uma vez por conta. O token fica só neste computador, em work/.
              </p>
            </Card>
          )}

          {!d.account.ready && accounts}

          {err && <div className="rounded-xl border border-danger px-4 py-3 text-danger">{err}</div>}

          {d.queue.length > 0 && (
          <Card title="Enviando agora" right={<span className="text-fg-subtle">{d.queue.length}</span>}>
            {(
              <ul className="divide-y divide-line">
                {d.queue.map((j) => (
                  <li key={j.job} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
                    <span className={`rounded-md px-1.5 py-0.5 text-caption font-semibold ${BADGE[j.state]}`}>
                      {STATE[j.state]}
                    </span>
                    {/* parado no meio: o titulo inteiro, para achar o video no YouTube Studio */}
                    <span className={`flex-1 font-medium ${j.state === "interrupted" ? "min-w-60" : "min-w-0 truncate"}`}>
                      {j.title}
                    </span>
                    <span className="text-fg-subtle">{j.slug}</span>
                    <span className="w-full text-footnote text-fg-muted sm:w-auto">{jobLine(j)}</span>
                    {j.state === "queued" && (
                      <button
                        className={`${btn} text-fg-muted hover:bg-muted`}
                        disabled={busy !== null}
                        onClick={() => act(`c${j.job}`, `/api/publish/job/${j.job}/cancel`)}
                      >
                        {busy === `c${j.job}` ? "Cancelando…" : "Cancelar"}
                      </button>
                    )}
                    {j.state === "interrupted" && (
                      <button
                        className={`${btn} bg-muted hover:bg-line`}
                        disabled={busy !== null}
                        title="o vídeo está no YouTube Studio: marca como publicado, sem enviar de novo"
                        onClick={() => act(`s${j.job}`, `/api/publish/job/${j.job}/sent`)}
                      >
                        {busy === `s${j.job}` ? "Marcando…" : "Já subiu"}
                      </button>
                    )}
                    {(j.state === "failed" || j.state === "interrupted") && (
                      <button
                        className={`${btn} bg-muted hover:bg-line`}
                        disabled={busy !== null}
                        onClick={() => act(`r${j.job}`, `/api/publish/job/${j.job}/retry`)}
                      >
                        {busy === `r${j.job}` ? "Voltando…" : "Tentar de novo"}
                      </button>
                    )}
                    {j.error && <p className="w-full text-footnote text-danger">{j.error}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          )}

          {d.ready.some((c) => c.needs_title) && (
            <Card title={`Precisam de título (${d.ready.filter((c) => c.needs_title).length})`}>
              <p className="text-fg-muted">
                O juiz falhou nestes clipes e eles ficaram com título provisório (“Corte 200215”). A fila automática
                pula todos até ganharem um título. A IA lê a fala de cada um e escreve título, legenda e hashtags.
              </p>
              <button
                className={`${btn} mt-3 bg-accent text-[#141414]`}
                disabled={busy !== null}
                onClick={() => act("titles", "/api/titles/fill")}
              >
                {busy === "titles" ? "Escrevendo os títulos…" : "Gerar títulos com IA"}
              </button>
            </Card>
          )}

          <Card
            title={d.auto.on ? "Próximos a sair" : "Prontos para publicar"}
            right={
              <span className="text-fg-subtle">
                {d.auto.on ? `um por horário, até ${d.auto.daily_max} por dia` : "publicar sozinho desligado"}
              </span>
            }
          >
            {d.ready.length === 0 ? (
              <Empty>
                Nenhum clipe aprovado esperando. Aprove em <a href="#/clipes" className="underline">Clipes</a>.
              </Empty>
            ) : upNext.length === 0 ? (
              <Empty>Nenhum aprovado pode sair: todos estão sem título. Gere os títulos acima.</Empty>
            ) : (
              readyList(upNext)
            )}
            {removed && (
              <p role="status" className="mt-3 flex flex-wrap items-center gap-2 text-footnote text-fg-muted">
                <span className="min-w-0 flex-1 truncate">
                  Tirado da fila: {removed.title}. Ele voltou para <a href="#/clipes" className="underline">Para revisar</a>.
                </span>
                <button className="font-semibold text-accent-text" disabled={busy !== null} onClick={undoUnqueue}>
                  Desfazer
                </button>
              </p>
            )}
            {!d.auto.on && d.ready.length > 0 && (
              <p className="mt-3 text-footnote text-fg-subtle">
                Ligue <strong>Publicar sozinho</strong> em{" "}
                <a href="#/configuracoes" className="underline">
                  Ajustes
                </a>{" "}
                e eles saem um por horário, na ordem que você escolher lá.
              </p>
            )}
          </Card>

          {rest.length > 0 && (
            <Card
              title={`Outros aprovados (${rest.length})`}
              right={
                <button className="text-body font-semibold text-accent-text" onClick={() => setShowRest(!showRest)}>
                  {showRest ? "Esconder" : "Mostrar"}
                </button>
              }
            >
              {showRest ? (
                readyList(rest)
              ) : (
                <p className="text-fg-muted">
                  Saem depois dos próximos, na mesma ordem ({ORDER_TEXT[d.auto.order] ?? ORDER_TEXT.nota}).
                  {rest.some((c) => c.needs_title) && " Os sem título ficam de fora até ganharem um."}
                </p>
              )}
            </Card>
          )}

          <Card title="Publicados">
            {d.published.length === 0 ? (
              <Empty>Nada publicado ainda.</Empty>
            ) : (
              <Paged items={d.published} per={10}>
                {(page) => (
                  <ul className="divide-y divide-line">
                    {page.map((c) => (
                      <li key={c.id} className="flex flex-wrap items-center gap-3 py-3">
                        <span className="min-w-0 flex-1 truncate">{c.title}</span>
                        <span className="text-fg-subtle">{c.slug}</span>
                        {c.views != null && (
                          <span className="text-footnote tabular-nums text-fg-muted">
                            {c.views.toLocaleString("pt-BR")} views
                          </span>
                        )}
                        <time className="text-footnote text-fg-muted">
                          {c.scheduled_for && c.scheduled_for * 1000 > Date.now()
                            ? `agendado ${when(c.scheduled_for)}`
                            : when(c.at)}
                        </time>
                        {c.url && /^https:\/\//.test(c.url) && (
                          <a
                            href={c.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-footnote underline"
                          >
                            abrir
                          </a>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </Paged>
            )}
          </Card>

          {d.account.ready && accounts}

          <p className="text-footnote text-fg-subtle">
            As views são lidas a cada 6h e, depois de 48h, ensinam a nota mínima (o terço com mais views conta como
            👍). Publicar sozinho, horários e privacidade ficam em{" "}
            <a href="#/configuracoes" className="underline">
              Ajustes
            </a>
            .
          </p>
        </>
      )}
    </Page>
  );
}
