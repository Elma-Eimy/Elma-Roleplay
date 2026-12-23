const test = require("node:test");
const assert = require("node:assert/strict");
const { createLoader } = require("./helpers/load-ts.cjs");

test("resolveEffectiveTheme and getThemeChromePalette map all four theme modes accurately", () => {
  const { resolveEffectiveTheme, getThemeChromePalette } = createLoader()("utils/themeChrome.ts");

  assert.equal(resolveEffectiveTheme("light", true), "light");
  assert.equal(resolveEffectiveTheme("warm", true), "warm");
  assert.equal(resolveEffectiveTheme("dark", false), "dark");
  assert.equal(resolveEffectiveTheme("system", false), "light");
  assert.equal(resolveEffectiveTheme("system", true), "dark");

  const light = getThemeChromePalette("light");
  assert.equal(light.background, "#f8faf7");
  assert.equal(light.surface, "#ffffff");
  assert.equal(light.frontColor, "#000000");
  assert.equal(light.tabBorderStyle, "white");
  assert.equal(light.colorScheme, "light");

  const warm = getThemeChromePalette("warm");
  assert.equal(warm.background, "#fcf4e4");
  assert.equal(warm.surface, "#fffaf1");
  assert.equal(warm.tabSelectedColor, "#8c4c2b");

  const dark = getThemeChromePalette("dark");
  assert.equal(dark.background, "#1c2929");
  assert.equal(dark.surface, "#233333");
  assert.equal(dark.frontColor, "#ffffff");
  assert.equal(dark.tabBorderStyle, "black");
  assert.equal(dark.colorScheme, "dark");
});

test("applyThemeChrome updates DOM classes, meta theme-color, and calls uni chrome APIs safely", () => {
  const classSet = new Set(["app-theme-light"]);
  const style = { colorScheme: "" };
  let metaContent = "";
  const appended = [];
  const metaNode = {
    setAttribute(name, value) {
      if (name === "content") metaContent = value;
    },
  };
  const fakeDocument = {
    documentElement: {
      classList: {
        remove: (...names) => names.forEach((n) => classSet.delete(n)),
        add: (...names) => names.forEach((n) => classSet.add(n)),
      },
      style,
    },
    head: { appendChild: (el) => appended.push(el) },
    querySelector: () => metaNode,
    createElement: () => metaNode,
  };

  let systemDark = true;
  let changeListener = null;
  const fakeWindow = {
    matchMedia: () => ({
      get matches() {
        return systemDark;
      },
      addEventListener: (event, fn) => {
        if (event === "change") changeListener = fn;
      },
    }),
  };

  const uniCalls = { nav: [], bg: [], tab: [] };
  const fakeUni = {
    setNavigationBarColor: (opts) => uniCalls.nav.push(opts),
    setBackgroundColor: (opts) => uniCalls.bg.push(opts),
    setTabBarStyle: (opts) => uniCalls.tab.push(opts),
  };

  const { applyThemeChrome } = createLoader({
    globals: { document: fakeDocument, window: fakeWindow, uni: fakeUni },
  })("utils/themeChrome.ts");

  assert.equal(applyThemeChrome("warm"), "warm");
  assert.deepEqual(Array.from(classSet), ["app-theme-warm"]);
  assert.equal(style.colorScheme, "light");
  assert.equal(metaContent, "#fcf4e4");
  assert.equal(uniCalls.tab.at(-1).backgroundColor, "#fffaf1");
  assert.equal(uniCalls.nav.at(-1).frontColor, "#000000");
  assert.equal(uniCalls.bg.at(-1).backgroundColor, "#fcf4e4");

  assert.equal(applyThemeChrome("system"), "dark");
  assert.deepEqual(Array.from(classSet), ["app-theme-system"]);
  assert.equal(style.colorScheme, "dark");
  assert.equal(metaContent, "#1c2929");
  assert.equal(uniCalls.tab.at(-1).borderStyle, "black");

  systemDark = false;
  assert.equal(typeof changeListener, "function");
  changeListener();
  assert.equal(metaContent, "#f8faf7");
  assert.equal(style.colorScheme, "light");
});

test("applyThemeChrome degrades gracefully when uni chrome APIs or DOM are absent", () => {
  const { applyThemeChrome } = createLoader({
    globals: { uni: { getStorageSync: () => null } },
  })("utils/themeChrome.ts");
  assert.equal(applyThemeChrome("dark"), "dark");
  assert.equal(applyThemeChrome("light"), "light");
  assert.equal(applyThemeChrome("warm"), "warm");
});

test("applyThemeChrome skips setTabBarStyle on APP-PLUS while syncing nav and background colors", () => {
  const uniCalls = { nav: [], bg: [], tab: [] };
  const fakeUni = {
    setNavigationBarColor: (opts) => uniCalls.nav.push(opts),
    setBackgroundColor: (opts) => uniCalls.bg.push(opts),
    setTabBarStyle: (opts) => uniCalls.tab.push(opts),
  };

  const { applyThemeChrome } = createLoader({
    platform: "APP-PLUS",
    globals: { uni: fakeUni },
  })("utils/themeChrome.ts");

  assert.equal(applyThemeChrome("dark"), "dark");
  assert.equal(uniCalls.nav.length, 1);
  assert.equal(uniCalls.bg.length, 1);
  assert.equal(uniCalls.tab.length, 0);
});
