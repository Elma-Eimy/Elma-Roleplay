import type { ChatReadingPrefs } from "@/utils/chatDisplay";

export type EffectiveColorTheme = "light" | "warm" | "dark";

export interface ThemeChromePalette {
  background: string;
  surface: string;
  frontColor: "#000000" | "#ffffff";
  tabColor: string;
  tabSelectedColor: string;
  tabBorderStyle: "white" | "black";
  colorScheme: "light" | "dark";
}

const THEME_CHROME_PALETTES: Record<EffectiveColorTheme, ThemeChromePalette> = {
  light: {
    background: "#f7f9f7",
    surface: "#ffffff",
    frontColor: "#000000",
    tabColor: "#64716b",
    tabSelectedColor: "#427a6a",
    tabBorderStyle: "white",
    colorScheme: "light",
  },
  warm: {
    background: "#f5efe4",
    surface: "#fbf7ef",
    frontColor: "#000000",
    tabColor: "#6f6255",
    tabSelectedColor: "#6d4e2e",
    tabBorderStyle: "white",
    colorScheme: "light",
  },
  dark: {
    background: "#141c19",
    surface: "#1c2723",
    frontColor: "#ffffff",
    tabColor: "#8fa098",
    tabSelectedColor: "#9ad1bf",
    tabBorderStyle: "black",
    colorScheme: "dark",
  },
};

export function resolveEffectiveTheme(
  colorTheme: ChatReadingPrefs["colorTheme"],
  systemDark = false,
): EffectiveColorTheme {
  if (colorTheme === "dark") return "dark";
  if (colorTheme === "warm") return "warm";
  if (colorTheme === "light") return "light";
  return systemDark ? "dark" : "light";
}

export function getThemeChromePalette(theme: EffectiveColorTheme): ThemeChromePalette {
  return { ...THEME_CHROME_PALETTES[theme] };
}

let activeThemePreference: ChatReadingPrefs["colorTheme"] = "system";
let mediaQueryBound = false;

function detectSystemDark(): boolean {
  try {
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      return !!window.matchMedia("(prefers-color-scheme: dark)").matches;
    }
  } catch {
    // 忽略不支持 matchMedia 的运行环境
  }
  return false;
}

function applyPaletteToHost(
  colorTheme: ChatReadingPrefs["colorTheme"],
  palette: ThemeChromePalette,
): void {
  if (typeof document !== "undefined") {
    const root = document.documentElement;
    if (root?.classList) {
      root.classList.remove("app-theme-system", "app-theme-light", "app-theme-warm", "app-theme-dark");
      root.classList.add(`app-theme-${colorTheme}`);
    }
    if (root?.style) {
      root.style.colorScheme = palette.colorScheme;
    }
    if (typeof document.querySelector === "function" && typeof document.createElement === "function") {
      let meta = document.querySelector('meta[name="theme-color"]');
      if (!meta && document.head?.appendChild) {
        meta = document.createElement("meta");
        meta.setAttribute("name", "theme-color");
        document.head.appendChild(meta);
      }
      meta?.setAttribute("content", palette.background);
    }
  }

  const uniHost = (globalThis as { uni?: Record<string, unknown> }).uni;
  if (!uniHost || typeof uniHost !== "object") return;

  try {
    const setNavigationBarColor = uniHost.setNavigationBarColor as
      | ((options: { frontColor: string; backgroundColor: string; fail?: () => void }) => void)
      | undefined;
    setNavigationBarColor?.({
      frontColor: palette.frontColor,
      backgroundColor: palette.background,
      fail: () => {},
    });
  } catch {
    // 非页面上下文或平台不支持时静默忽略
  }

  try {
    const setBackgroundColor = uniHost.setBackgroundColor as
      | ((options: {
          backgroundColor: string;
          backgroundColorTop: string;
          backgroundColorBottom: string;
          fail?: () => void;
        }) => void)
      | undefined;
    setBackgroundColor?.({
      backgroundColor: palette.background,
      backgroundColorTop: palette.background,
      backgroundColorBottom: palette.background,
      fail: () => {},
    });
  } catch {
    // 非页面上下文或平台不支持时静默忽略
  }

  // #ifndef APP-PLUS
  try {
    const setTabBarStyle = uniHost.setTabBarStyle as
      | ((options: {
          color: string;
          selectedColor: string;
          backgroundColor: string;
          borderStyle: "white" | "black";
          fail?: () => void;
        }) => void)
      | undefined;
    setTabBarStyle?.({
      color: palette.tabColor,
      selectedColor: palette.tabSelectedColor,
      backgroundColor: palette.surface,
      borderStyle: palette.tabBorderStyle,
      fail: () => {},
    });
  } catch {
    // 非 TabBar 页面或平台不支持时静默忽略
  }
  // #endif
}

function ensureSystemThemeListener(): void {
  if (mediaQueryBound) return;
  try {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      if (activeThemePreference === "system") {
        const effective = resolveEffectiveTheme("system", !!mq.matches);
        applyPaletteToHost("system", getThemeChromePalette(effective));
      }
    };
    if (typeof mq.addEventListener === "function") {
      mq.addEventListener("change", onChange);
      mediaQueryBound = true;
    } else if (typeof mq.addListener === "function") {
      mq.addListener(onChange);
      mediaQueryBound = true;
    }
  } catch {
    // 忽略监听绑定失败
  }
}

export function applyThemeChrome(colorTheme: ChatReadingPrefs["colorTheme"]): EffectiveColorTheme {
  activeThemePreference = colorTheme;
  ensureSystemThemeListener();
  const effective = resolveEffectiveTheme(colorTheme, detectSystemDark());
  const palette = getThemeChromePalette(effective);
  applyPaletteToHost(colorTheme, palette);
  return effective;
}
