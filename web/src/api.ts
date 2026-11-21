import { useQuery } from "@tanstack/react-query";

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
  preview_url: string;
  preview_at: number | null;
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
};

export type Candidate = {
  id: number;
  ts: number;
  slug: string;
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
  feedback: { good: number; bad: number; rated: number; precision: number | null };
  cost: { hoje: { usd?: number }; brl: number };
};

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url, { credentials: "same-origin", cache: "no-store" });
  if (r.status === 401) {
    window.location.href = "/login";
    throw new Error("sessao expirada");
  }
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return (await r.json()) as T;
}

// tempo real por SSE vem depois (roadmap); por enquanto, um estado a cada 3s
export function useLanceState() {
  return useQuery({ queryKey: ["state"], queryFn: () => getJson<State>("/api/state"), refetchInterval: 3000 });
}

export function useCandidates(limit = 60) {
  return useQuery({
    queryKey: ["candidates", limit],
    queryFn: () => getJson<{ candidates: Candidate[] }>(`/api/candidates?limit=${limit}`),
    refetchInterval: 3000,
  });
}
