// marca do lance (caminho "Pico"): barras de som e a do pico, a que vira clipe, em
// destaque. Arquivos em assets/brand; a versao em uso no painel e esta, inline.
export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 160 160" aria-hidden="true" className="shrink-0">
      <rect width="160" height="160" rx="38" fill="var(--accent)" />
      <rect x="34" y="78" width="14" height="34" rx="7" fill="#141414" />
      <rect x="56" y="64" width="14" height="48" rx="7" fill="#141414" />
      <rect x="78" y="34" width="14" height="78" rx="7" fill="#141414" />
      <rect x="100" y="70" width="14" height="42" rx="7" fill="#141414" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2.5" aria-label="lance">
      <LogoMark />
      <span className="font-display text-[19px] font-bold tracking-tight">lance</span>
    </span>
  );
}
