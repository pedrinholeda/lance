import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

// com o tempo real ligado, recarregar por tempo vira so reserva
let liveOnline = false;
const every = () => (liveOnline ? 30000 : 3000);

export type Signal = { gate: number | null; end: number; values: (number | null)[] };

export type Stream = {
  slug: string;
  platform: string;
  title: string;
  status: string;
  live: boolean;
  buffer_s: number;
  buffer_pct: number;
  clips: number;
  spoken_lang: string | null;
  caption_lang: string | null;
  clip_length: string | null;
  template: string | null;
  note?: string | null;
  account?: string | null;
  preview_url: string;
  preview_at: number | null;
  signal: Signal | null;
};

export type Parts = Partial<Record<"gancho" | "momento" | "visual" | "energia" | "ritmo", number>>;

export type Clip = {
  id: number;
  score: number;
  title: string | null;
  hook: string | null;
  caption: string | null;
  layout: string;
  when: string;
  video_url: string | null;
  thumb_url: string;
  has_thumb: boolean;
  feedback: number | null;
  parts: Parts;
  review: "pending" | "approved" | "rejected";
  favorite?: boolean;
  why: string | null;
  duration: number | null;
  slug: string | null;
  hashtags: string | null;
  cta: string;
  editable: boolean;
  edit_layout?: string;
  has_face?: boolean;
  style?: ClipStyle;
  captions?: { i: number; text: string; start: number }[];
  cut?: {
    start_delta: number;
    end_delta: number;
    min_start_delta: number;
    max_end_delta: number;
    length: number;
  };
};

export type Candidate = {
  id: number;
  ts: number;
  slug: string;
  peak_ts: number | null;
  score: number;
  keep: boolean;
  judge: string | null;
  layout: string | null;
  why: string | null;
  signals: Record<string, number>;
  clip_id: number | null;
};

export type State = {
  streams: Stream[];
  clips: Clip[];
  review_queue?: Clip[];
  logs?: { time: string; slug: string | null; level: string; msg: string }[];
  feedback: { good: number; bad: number; rated: number; precision: number | null };
  review_pending: number;
  cost: { hoje: { usd?: number }; brl: number };
  options?: {
    lengths: Record<string, string>;
    langs: Record<string, string>;
    default_lang: string;
    templates: string[];
  };
};

export type SetupStep = { id: string; label: string; done: boolean; optional?: boolean; how: string };
export type Setup = { steps: SetupStep[]; done: number; total: number; ready: boolean };

export function useSetup() {
  return useQuery({ queryKey: ["setup"], queryFn: () => getJson<Setup>("/api/setup"), refetchInterval: 15000 });
}

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url, { credentials: "same-origin", cache: "no-store" });
  if (r.status === 401) {
    window.location.href = "/login";
    throw new Error("sessao expirada");
  }
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return (await r.json()) as T;
}

// POST com JSON: o servidor so aceita do mesmo site e com Content-Type de JSON
export async function postJson(url: string, body: unknown): Promise<{ ok: boolean; error?: string }> {
  try {
    const r = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = (await r.json().catch(() => ({}))) as { ok?: boolean; error?: string };
    return { ok: r.ok && data.ok !== false, error: data.error };
  } catch {
    return { ok: false, error: "servidor fora" };
  }
}

// tempo real: /api/events avisa o que mudou e so aquilo e recarregado
export function useLiveEvents(): boolean {
  const qc = useQueryClient();
  const [online, setOnline] = useState(false);
  useEffect(() => {
    const es = new EventSource("/api/events");
    es.addEventListener("hello", () => {
      liveOnline = true;
      setOnline(true);
    });
    es.addEventListener("change", (e) => {
      const kinds: string[] = JSON.parse((e as MessageEvent).data || "{}").kinds || [];
      if (kinds.some((k) => k !== "candidates")) qc.invalidateQueries({ queryKey: ["state"] });
      if (kinds.includes("candidates")) qc.invalidateQueries({ queryKey: ["candidates"] });
      if (kinds.includes("publish") || kinds.includes("clips")) qc.invalidateQueries({ queryKey: ["publish"] });
    });
    es.onerror = () => {
      liveOnline = false;
      setOnline(false);
    };
    return () => {
      liveOnline = false;
      es.close();
    };
  }, [qc]);
  return online;
}

export function useLanceState() {
  return useQuery({ queryKey: ["state"], queryFn: () => getJson<State>("/api/state"), refetchInterval: every });
}

export type Costs = {
  days: number;
  brl_per_usd: number;
  today_usd: number;
  week_usd: number;
  total_usd: number;
  period_usd: number;
  clips: number;
  approved: number;
  per_clip_usd: number;
  per_clip_basis: "aprovado" | "gerado";
  by_kind: { kind: string; label: string; usd: number }[];
  by_slug: { slug: string; usd: number }[];
  by_day: { day: string; usd: number; clips: number }[];
  alert_usd: number;
  alert: boolean;
  budget_usd: number;
  budget_hit: boolean;
};

export function useCosts(days: number) {
  return useQuery({
    queryKey: ["costs", days],
    queryFn: () => getJson<Costs>(`/api/costs?days=${days}`),
    refetchInterval: 60000,
  });
}

export function useCandidates(limit = 60) {
  return useQuery({
    queryKey: ["candidates", limit],
    queryFn: () => getJson<{ candidates: Candidate[] }>(`/api/candidates?limit=${limit}`),
    refetchInterval: every,
  });
}

// config do lance (config.json); a tela Configuracoes manda so o que mudou
export type Config = Record<string, unknown>;

export function useConfig() {
  return useQuery({
    queryKey: ["config"],
    queryFn: () => getJson<Config>("/api/config"),
    staleTime: Infinity,
  });
}

export type PubClip = {
  id: number;
  slug: string | null;
  title: string;
  hook: string | null;
  score: number | null;
  created_at: number;
  has_file?: boolean;
  needs_title?: boolean;
};

export type PubJob = {
  job: number;
  clip: number;
  slug: string | null;
  title: string;
  score: number | null;
  state: "queued" | "uploading" | "failed" | "interrupted";
  attempts: number;
  next_try: number;
  publish_at: number | null;
  privacy: string | null;
  error: string | null;
};

// em que ordem os aprovados saem (Ajustes > Publicacao > Ordem da fila)
export type QueueOrder = "nota" | "novos" | "antigos";
export const ORDER_TEXT: Record<QueueOrder, string> = {
  nota: "maior nota primeiro",
  novos: "mais novos primeiro",
  antigos: "mais antigos primeiro",
};

export type Publish = {
  account: { client_secret: boolean; authorized: boolean; ready: boolean };
  accounts: {
    id: string;
    name: string;
    handle: string;
    has_avatar: boolean;
    connected: boolean;
    reads?: boolean;
    connecting: boolean;
    auth_url?: string | null;
    error: string | null;
    lives: string[];
  }[];
  auto: {
    on: boolean;
    daily_max: number;
    // aprovados com titulo esperando e quantos dias levam para sair
    waiting: number;
    queue_days: number;
    privacy: string;
    // sobe antes, ja agendado no YouTube: o PC nao precisa estar ligado no horario
    ahead?: boolean;
    order: QueueOrder;
    hours: number[];
    next_slot: number | null;
    next_ids: number[];
    next_at: number[];
  };
  system: { windows: boolean; autostart: boolean; autostart_mode?: "iniciar" | "enviar" | null };
  quota: { used_today: number; limit: number };
  queue: PubJob[];
  ready: PubClip[];
  published: (PubClip & { url: string | null; at: number; scheduled_for: number | null; views: number | null })[];
};

export function usePublish() {
  return useQuery({
    queryKey: ["publish"],
    queryFn: () => getJson<Publish>("/api/publish"),
    // conectando uma conta: atualiza rápido para o link e o "conectada" aparecerem na hora
    refetchInterval: (q) =>
      q.state.data?.accounts.some((a) => a.connecting) ? 2000 : liveOnline ? 60000 : 5000,
  });
}

// POST que devolve o corpo (postJson so diz se deu certo)
export async function postData<T>(url: string, body: unknown): Promise<{ ok: boolean; error?: string; data?: T }> {
  try {
    const r = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = (await r.json().catch(() => ({}))) as T & { ok?: boolean; error?: string };
    return { ok: r.ok && data.ok !== false, error: data.error, data };
  } catch {
    return { ok: false, error: "servidor fora" };
  }
}

export type FaceChoice = { i: number; x: number; y: number; w: number; h: number; match: number | null; current: boolean };
export type ClipFaces = { image: string; width: number; height: number; faces: FaceChoice[]; refs: number };

export type VodJob = {
  id: string;
  url: string;
  status: string;
  progress: number;
  clips: number;
  error: string | null;
  title?: string;
  channel?: string;
  duration?: number;
  chat?: boolean;
  // ao terminar: "153 momentos julgados, 3 viraram clipe (melhor nota 7.2)"
  result?: string;
};

export function useVods() {
  return useQuery({
    queryKey: ["vods"],
    queryFn: () => getJson<{ vods: VodJob[] }>("/api/vods"),
    refetchInterval: 3000,
  });
}

export type ClipTab = "revisar" | "aprovados" | "publicados" | "rejeitados";
export type ClipList = { clips: Clip[]; counts: Record<ClipTab, number> };

export function useClips(tab: ClipTab, slug: string, order: string, fav = false) {
  const q = new URLSearchParams({ tab, order });
  if (slug) q.set("slug", slug);
  if (fav) q.set("fav", "1");
  return useQuery({
    queryKey: ["clips", tab, slug, order, fav],
    queryFn: () => getJson<ClipList>(`/api/clips?${q}`),
    refetchInterval: 5000,
  });
}

export type Restyle = { running: boolean; done: number; total: number; failed: number; current?: number | null };

export type ProgressTask = { key: string; label: string; pct: number; elapsed: number };

// andamento de uma tarefa demorada (clip:<id>, compilado); so consulta enquanto ativa
export function useTask(key: string, active: boolean) {
  const q = useQuery({
    queryKey: ["progress"],
    queryFn: () => getJson<{ tasks: ProgressTask[] }>("/api/progress"),
    refetchInterval: active ? 700 : false,
    enabled: active,
  });
  return q.data?.tasks.find((t) => t.key === key) || null;
}

// estilo com que o clipe esta feito; muda so nele em Ajustes do video -> Estilo
export type ClipStyle = { hook_style: string; karaoke_style: string; font: string };

export type Storage = {
  free: number;
  total: number;
  items: { key: string; label: string; hint: string; bytes: number; count: number }[];
};

// espaco no disco e o que o lance guarda (Ajustes -> Armazenamento)
export function useStorage() {
  return useQuery({ queryKey: ["storage"], queryFn: () => getJson<Storage>("/api/storage"), refetchInterval: 60000 });
}
