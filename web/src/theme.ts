// tema do painel: segue o sistema, ou fica sempre claro ou sempre escuro (escolha deste
// navegador; nao vai para o servidor)
export type ThemeChoice = "system" | "light" | "dark";
const KEY = "lance-theme";

export function savedTheme(): ThemeChoice {
  try {
    const v = window.localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(choice: ThemeChoice) {
  const root = document.documentElement;
  if (choice === "system") delete root.dataset.theme;
  else root.dataset.theme = choice;
  try {
    if (choice === "system") window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, choice);
  } catch {
    /* sem armazenamento (aba anonima): vale so ate fechar */
  }
}
