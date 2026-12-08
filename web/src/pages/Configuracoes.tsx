import { useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { postData, postJson, useConfig } from "../api";
import { Control, CORNERS, get, nest, same } from "../fields";
import type { Field } from "../fields";
import { Card, Empty, Page } from "../ui";
import { ArmazenamentoBody } from "./Armazenamento";
import { CustosBody } from "./Custos";

// limpar agora: simular mostra o que sairia; limpar aplica a retencao de verdade
function PurgeNow() {
  const [out, setOut] = useState("");
  const [busy, setBusy] = useState(false);
  async function run(dry: boolean) {
    if (!dry && !window.confirm("Apagar agora o que passou do prazo? Não dá para desfazer.")) return;
    setBusy(true);
    const r = await postData<Purge>("/api/purge", { dry_run: dry });
    setBusy(false);
    const j = r.data;
    if (!j || (j as { error?: string }).error) return setOut(`erro: ${r.error || (j as { error?: string })?.error || "falhou"}`);
    if (j.skipped) return setOut("a limpeza automática está desligada: ligue acima para limpar");
    const mb = ((j.bytes_freed || 0) / 1e6).toFixed(1).replace(".", ",");
    setOut(
      `${dry ? "sairia" : "saiu"}: ${j.clips_removed || 0} clipes · ${j.orphans_removed || 0} órfãos · ${j.log_rows || 0} linhas de log · ${mb} MB`,
    );
  }
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
      <button onClick={() => run(true)} disabled={busy} className="rounded-lg border border-line px-3 py-1.5 disabled:opacity-50">
        Simular
      </button>
      <button
        onClick={() => run(false)}
        disabled={busy}
        className="rounded-lg border border-line px-3 py-1.5 text-danger disabled:opacity-50"
      >
        Limpar agora
      </button>
      <span className="text-footnote text-fg-subtle">{out || "usa os prazos acima"}</span>
    </div>
  );
}

type Purge = {
  skipped?: boolean;
  clips_removed?: number;
  orphans_removed?: number;
  log_rows?: number;
  bytes_freed?: number;
};

type Section = { id: string; title: string; hint?: string; fields: Field[] };

// o que aparece de cara; o resto fica em "Mostrar todos os ajustes"
const BASIC = new Set([
  "publish.auto",
  "publish.ahead",
  "publish.daily_max",
  "publish.privacy",
  "publish.order",
  "publish.schedule_hours",
  "pricing.daily_budget_usd",
  "pricing.daily_alert_usd",
  "classify.min_score",
  "maintenance.enabled",
  "vod.min_free_gb",
  "vod.keep_source",
  "asr.keyterms",
]);
// primeiro o que se mexe no dia a dia
const BASIC_ORDER = ["publicacao", "custos", "juiz", "transcricao", "limpeza"];

function loadAdvanced(): boolean {
  try {
    return localStorage.getItem("lance.ajustes.todos") === "1";
  } catch {
    return false;
  }
}

// as faixas batem com LIMITS do server.py: o servidor corrige o que vier fora
const SECTIONS: Section[] = [
  {
    id: "deteccao",
    title: "Detecção",
    hint: "Sensibilidade mais alta (peak_z menor) acha mais momentos e gasta mais na triagem.",
    fields: [
      { p: "moments.peak_z", l: "Sensibilidade (peak_z)", t: "num", min: 0.3, max: 4, step: 0.1 },
      { p: "moments.min_sep_s", l: "Separação mínima entre momentos", t: "num", min: 5, max: 300, unit: "s" },
      { p: "moments.context_pre_s", l: "Contexto antes do pico", t: "num", min: 2, max: 60, unit: "s" },
      { p: "moments.context_post_s", l: "Contexto depois do pico", t: "num", min: 5, max: 90, unit: "s" },
      { p: "moments.min_clip_s", l: "Duração mínima", t: "num", min: 5, max: 60, unit: "s" },
      { p: "moments.max_clip_s", l: "Duração máxima", t: "num", min: 10, max: 90, unit: "s" },
    ],
  },
  {
    id: "juiz",
    title: "Juiz",
    hint: "O Jev filtra barato antes; o LLM só escreve gancho e título dos aprovados.",
    fields: [
      { p: "classify.min_score", l: "Nota mínima para virar clipe", t: "num", min: 0, max: 10, step: 0.5 },
      { p: "classify.frames", l: "Frames por análise", t: "num", min: 1, max: 10 },
      { p: "classify.jev.min_score", l: "Jev: nota mínima", t: "num", min: 0, max: 10, step: 0.5 },
      { p: "classify.jev.min_event", l: "Jev: evento mínimo", t: "num", min: 0, max: 1, step: 0.05 },
      { p: "classify.jev.model", l: "Jev: modelo", t: "text" },
    ],
  },
  {
    id: "video",
    title: "Vídeo",
    fields: [
      { p: "render.cam_layout", l: "Layout", t: "sel", opts: [["stack", "empilhado (webcam em cima)"], ["pip", "webcam no canto"]] },
      { p: "render.mode", l: "Enquadramento", t: "sel", opts: [["pad_blur", "barras com desfoque"], ["crop", "corte que segue a ação"]] },
      { p: "render.fps", l: "FPS", t: "num", min: 15, max: 60 },
      { p: "render.crf", l: "Qualidade (crf, menor é melhor)", t: "num", min: 14, max: 32 },
      {
        p: "render.preset",
        l: "Velocidade do x264",
        t: "sel",
        opts: [["ultrafast", "ultrafast"], ["veryfast", "veryfast"], ["fast", "fast"], ["medium", "medium"]],
      },
      { p: "render.blur_sigma", l: "Desfoque do fundo", t: "num", min: 0, max: 60 },
      { p: "render.pip_scale", l: "Webcam no canto: tamanho", t: "num", min: 0.15, max: 0.6, step: 0.01 },
      { p: "render.pip_position", l: "Webcam no canto: posição", t: "sel", opts: CORNERS },
      { p: "render.stack_split", l: "Empilhado: altura da webcam", t: "num", min: 0.25, max: 0.6, step: 0.01 },
    ],
  },
  {
    id: "legenda",
    title: "Legenda e edição",
    fields: [
      { p: "render.burn_subs", l: "Legenda no vídeo", t: "bool" },
      { p: "render.karaoke_size", l: "Tamanho da legenda", t: "num", min: 40, max: 140 },
      { p: "render.karaoke_words", l: "Palavras por vez", t: "num", min: 1, max: 6 },
      { p: "render.caption_censor", l: "Censurar palavrão", t: "bool" },
      { p: "render.hook_caption", l: "Mostrar gancho", t: "bool" },
      { p: "render.hook_size", l: "Tamanho do gancho", t: "num", min: 40, max: 160 },
      { p: "render.hook_s", l: "Gancho na tela", t: "num", min: 1, max: 15, step: 0.5, unit: "s" },
      { p: "render.teaser", l: "Teaser: clímax no começo", t: "bool" },
      { p: "render.cut_silence", l: "Cortar pausas de silêncio", t: "bool" },
      { p: "render.progress_bar", l: "Barra de progresso", t: "bool" },
    ],
  },
  {
    id: "marca",
    title: "Marca",
    hint: "Templates, prévia e o estilo de cada live ficam na Montagem.",
    fields: [
      { p: "branding.handle", l: "@ do canal", t: "text", ph: "@seucanal" },
      { p: "branding.cta", l: "Chamada", t: "text", ph: "SEGUE PRA MAIS" },
      {
        p: "branding.cta_position",
        l: "Onde fica a chamada",
        t: "sel",
        opts: [["auto", "automático"], ["top", "em cima"], ["middle", "no meio"], ["bottom", "embaixo"]],
      },
      { p: "branding.end_card", l: "Frase grande no fim", t: "bool" },
      { p: "branding.end_card_text", l: "Frase do fim", t: "text", ph: "vazio usa a chamada" },
      { p: "branding.end_card_s", l: "Duração do fim", t: "num", min: 0, max: 5, step: 0.1, unit: "s" },
      { p: "branding.accent", l: "Cor de destaque", t: "color" },
      { p: "branding.logo", l: "Logo (caminho)", t: "text" },
      { p: "branding.logo_position", l: "Posição do logo", t: "sel", opts: CORNERS },
      { p: "branding.logo_width", l: "Largura do logo", t: "num", min: 60, max: 600, unit: "px" },
    ],
  },
  {
    id: "publicacao",
    title: "Publicação",
    hint: "Publicar sozinho só usa clipe que você aprovou: em cada horário sai o primeiro na ordem escolhida. Sem horário marcado: 9, 12, 15, 18, 20 e 22h. O YouTube aceita uns 6 envios por dia. Público e agendado: o lance envia antes e o YouTube publica no horário, com o PC desligado.",
    fields: [
      { p: "publish.auto", l: "Publicar sozinho", t: "bool" },
      { p: "publish.ahead", l: "Agendar no YouTube (público)", t: "bool" },
      { p: "publish.daily_max", l: "Máximo por dia", t: "num", min: 1, max: 6 },
      {
        p: "publish.privacy",
        l: "Privacidade",
        t: "sel",
        opts: [["unlisted", "não listado"], ["public", "público"], ["private", "privado"]],
      },
      {
        p: "publish.order",
        l: "Ordem da fila",
        t: "sel",
        opts: [["nota", "maior nota primeiro"], ["novos", "mais novos primeiro"], ["antigos", "mais antigos primeiro"]],
      },
      { p: "publish.schedule_hours", l: "Horários de postagem", t: "hours" },
      { p: "publish.max_attempts", l: "Tentativas em caso de erro", t: "num", min: 1, max: 20 },
      { p: "publish.retry_minutes", l: "Espera entre tentativas", t: "num", min: 1, max: 240, unit: "min" },
      { p: "publish.description_footer", l: "Rodapé da descrição", t: "text" },
    ],
  },
  {
    id: "custos",
    title: "Custos",
    fields: [
      { p: "pricing.daily_budget_usd", l: "Parar a triagem quando o dia passar de (0 desliga)", t: "num", min: 0, max: 1000, step: 0.5, unit: "US$" },
      { p: "pricing.max_candidates_per_hour", l: "Máximo de candidatos por hora (0 desliga)", t: "num", min: 0, max: 10000 },
      { p: "pricing.daily_alert_usd", l: "Avisar quando o dia passar de (0 desliga)", t: "num", min: 0, max: 1000, step: 0.5, unit: "US$" },
      { p: "pricing.brl_per_usd", l: "Cotação do dólar", t: "num", min: 0.1, max: 100, step: 0.01, unit: "R$" },
    ],
  },
  {
    id: "limpeza",
    title: "Limpeza",
    hint: "Só clipe publicado é apagado; o não publicado fica pelo prazo abaixo.",
    fields: [
      { p: "maintenance.enabled", l: "Limpeza automática", t: "bool" },
      { p: "maintenance.clip_retention_days", l: "Apagar clipe publicado depois de", t: "num", min: 1, max: 3650, unit: "dias" },
      { p: "maintenance.keep_unpublished_days", l: "Guardar não publicado por (0 = sempre)", t: "num", min: 0, max: 3650, unit: "dias" },
      { p: "maintenance.db_retention_days", l: "Apagar log e custo depois de", t: "num", min: 7, max: 3650, unit: "dias" },
      { p: "maintenance.run_every_hours", l: "Rodar a cada", t: "num", min: 1, max: 168, unit: "h" },
      {
        p: "vod.max_height",
        l: "Qualidade ao baixar VOD",
        t: "sel",
        opts: [
          ["480", "480p (menor)"],
          ["720", "720p (padrão)"],
          ["1080", "1080p (ocupa o dobro)"],
        ],
      },
      { p: "vod.min_free_gb", l: "Sempre deixar livre no disco", t: "num", min: 1, max: 500, unit: "GB" },
      { p: "vod.keep_source", l: "Guardar o VOD depois de cortar", t: "bool" },
    ],
  },
  {
    id: "transcricao",
    title: "Transcrição",
    hint: "Trocar o modelo exige reiniciar o supervisor.",
    fields: [
      { p: "asr.keyterms", l: "Termos que a transcrição deve acertar", t: "list", ph: "nomes, gírias, separados por vírgula" },
      { p: "asr.models.openrouter", l: "Modelo via OpenRouter", t: "text" },
      { p: "asr.models.groq", l: "Modelo via Groq", t: "text" },
      { p: "asr.models.openai", l: "Modelo via OpenAI", t: "text" },
    ],
  },
];

export function Configuracoes() {
  // #/custos (endereco antigo e o cartao do Inicio) abre direto nos gastos
  const [view, setView] = useState<"gastos" | "ajustes" | "armazenamento">(
    window.location.hash.startsWith("#/custos") ? "gastos" : "ajustes",
  );
  const q = useConfig();
  const qc = useQueryClient();
  const [changes, setChanges] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [advanced, setAdvancedState] = useState(loadAdvanced);
  const cfg = q.data;

  function setAdvanced(on: boolean) {
    setAdvancedState(on);
    try {
      localStorage.setItem("lance.ajustes.todos", on ? "1" : "0");
    } catch {
      // sem storage: so nao lembra na proxima vez
    }
  }

  // basico: so os campos do dia a dia, nesta ordem; um campo mudado sempre aparece
  const sections = advanced
    ? SECTIONS
    : BASIC_ORDER.map((id) => SECTIONS.find((s) => s.id === id)!)
        .map((s) => ({ ...s, fields: s.fields.filter((f) => BASIC.has(f.p) || f.p in changes) }))
        .filter((s) => s.fields.length > 0);
  const hidden = SECTIONS.reduce((n, s) => n + s.fields.length, 0) - sections.reduce((n, s) => n + s.fields.length, 0);

  const value = (p: string) => (p in changes ? changes[p] : get(cfg, p));
  const count = Object.keys(changes).length;
  const restart = useMemo(() => Object.keys(changes).some((p) => p.startsWith("asr.models")), [changes]);

  function set(p: string, v: unknown) {
    setMsg(null);
    setChanges((c) => {
      const next = { ...c };
      if (same(v, get(cfg, p))) delete next[p];
      else next[p] = v;
      return next;
    });
  }

  async function save() {
    setBusy(true);
    const r = await postJson("/api/config", nest(changes));
    setBusy(false);
    if (r.ok) {
      await qc.invalidateQueries({ queryKey: ["config"] });
      setChanges({});
      setMsg({ ok: true, text: restart ? "Salvo. Reinicie o supervisor para trocar o modelo." : "Salvo. Vale para os próximos clipes." });
    } else {
      setMsg({ ok: false, text: r.error || "Não deu para salvar." });
    }
  }

  return (
    <Page title="Ajustes" sub="Gastos e como o lance trabalha. Valem para todas as lives.">
      <div role="tablist" aria-label="Ajustes" className="flex gap-1 self-start rounded-xl bg-muted p-1">
        {(
          [
            ["ajustes", "Como o lance trabalha"],
            ["gastos", "Gastos"],
            ["armazenamento", "Armazenamento"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            role="tab"
            aria-selected={view === id}
            onClick={() => setView(id)}
            className={`rounded-lg px-3.5 py-2 ${view === id ? "bg-surface font-semibold" : "text-fg-muted"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {view === "gastos" ? (
        <CustosBody />
      ) : view === "armazenamento" ? (
        <ArmazenamentoBody />
      ) : !cfg ? (
        <Empty>{q.isError ? "Não deu para ler a configuração." : "Carregando…"}</Empty>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <p className="min-w-0 flex-1 text-fg-muted">
              {advanced
                ? "Todos os ajustes. Vídeo, legenda e marca também ficam em Estilo do vídeo."
                : "Só o que se mexe no dia a dia. O resto já vem num valor que funciona."}
            </p>
            <button
              onClick={() => setAdvanced(!advanced)}
              aria-pressed={advanced}
              className="rounded-lg border border-line px-3 py-2 font-medium"
            >
              {advanced ? "Mostrar só o essencial" : `Mostrar todos os ajustes (+${hidden})`}
            </button>
          </div>
          {advanced && (
          <nav className="flex flex-wrap gap-1" aria-label="seções">
            {SECTIONS.map((s) => (
              <a
                key={s.id}
                href={`#/configuracoes`}
                onClick={(e) => {
                  e.preventDefault();
                  document.getElementById(`cfg-${s.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
                }}
                className="rounded-lg bg-muted px-3 py-1.5 text-footnote text-fg-muted hover:text-fg"
              >
                {s.title}
              </a>
            ))}
          </nav>
          )}
          <div className="grid gap-4 lg:grid-cols-2">
            {sections.map((s) => (
              <div key={s.id} id={`cfg-${s.id}`} className="scroll-mt-4">
                <Card title={s.title}>
                  <div className="space-y-3">
                    {s.fields.map((f) => (
                      <label
                        key={f.p}
                        className={`grid items-center gap-x-4 gap-y-1.5 ${f.t === "bool" ? "grid-cols-[1fr_auto]" : "sm:grid-cols-[1fr_minmax(0,200px)]"}`}
                      >
                        <span className={f.p in changes ? "font-semibold" : ""}>
                          {f.l}
                          {f.p in changes && <span className="ml-1.5 inline-block size-1.5 rounded-full bg-accent align-middle" />}
                        </span>
                        <Control f={f} value={value(f.p)} onChange={(v) => set(f.p, v)} />
                      </label>
                    ))}
                  </div>
                  {s.hint && <p className="mt-4 text-footnote text-fg-subtle">{s.hint}</p>}
                  {s.id === "limpeza" && advanced && <PurgeNow />}
                </Card>
              </div>
            ))}
          </div>
          <p className="text-footnote text-fg-subtle">
            As chaves de API ficam no arquivo <code>.env</code> e não passam pelo painel. Endereços de LLM e as pastas
            de trabalho só mudam editando o <code>config.json</code>.
          </p>
          <div className="h-16" />
          {(count > 0 || msg) && (
            <div className="sticky bottom-4 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 shadow-lg">
              {count > 0 ? (
                <span>
                  {count} {count === 1 ? "mudança" : "mudanças"} sem salvar
                  {restart && <span className="ml-2 text-warn">o modelo de ASR pede reiniciar</span>}
                </span>
              ) : (
                <span className={msg?.ok ? "text-fg-muted" : "text-danger"}>{msg?.text}</span>
              )}
              {count > 0 && msg && !msg.ok && <span className="text-danger">{msg.text}</span>}
              <div className="ml-auto flex gap-2">
                {count > 0 && (
                  <>
                    <button
                      onClick={() => {
                        setChanges({});
                        setMsg(null);
                      }}
                      className="rounded-lg px-3 py-2 text-fg-muted hover:bg-muted"
                    >
                      Descartar
                    </button>
                    <button
                      onClick={save}
                      disabled={busy}
                      className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-60"
                    >
                      {busy ? "Salvando…" : "Salvar"}
                    </button>
                  </>
                )}
                {count === 0 && (
                  <button onClick={() => setMsg(null)} className="rounded-lg px-3 py-2 text-fg-muted hover:bg-muted" aria-label="fechar">
                    ×
                  </button>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </Page>
  );
}
