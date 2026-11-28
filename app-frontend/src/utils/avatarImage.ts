/**
 * 头像缩略图回退链与进程内已加载图片记录（避免切页与复用组件时重复显示骨架）。
 */

export const DEFAULT_AVATAR_FALLBACK = "/static/logo.png";

const MAX_LOADED_AVATAR_ENTRIES = 1000;
const loadedAvatarUrls = new Set<string>();

const THUMB_URL_PATTERN = /^(.*)\/assets\/avatar-thumbs\/(?:sm|card)\/([^/?#]+)(?:[?#].*)?$/;

export function deriveOriginalAvatarFallback(url: string): string | null {
  if (!url) return null;
  const match = THUMB_URL_PATTERN.exec(url);
  if (!match) return null;
  return `${match[1]}/assets/avatars/${match[2]}`;
}

export function resolveAvatarFallbackChain(
  src?: string,
  explicitFallback?: string,
  defaultUrl = DEFAULT_AVATAR_FALLBACK,
): string[] {
  const candidates: string[] = [];
  const pushUnique = (value?: string | null) => {
    const trimmed = typeof value === "string" ? value.trim() : "";
    if (!trimmed || candidates.includes(trimmed)) return;
    candidates.push(trimmed);
  };

  pushUnique(src);
  if (src) {
    pushUnique(explicitFallback || deriveOriginalAvatarFallback(src));
  }
  pushUnique(defaultUrl);

  return candidates;
}

export function hasLoadedAvatar(url: string): boolean {
  return !!url && loadedAvatarUrls.has(url);
}

export function markAvatarLoaded(url: string): void {
  if (!url) return;
  if (loadedAvatarUrls.has(url)) {
    loadedAvatarUrls.delete(url);
  } else if (loadedAvatarUrls.size >= MAX_LOADED_AVATAR_ENTRIES) {
    const oldest = loadedAvatarUrls.values().next().value;
    if (oldest !== undefined) {
      loadedAvatarUrls.delete(oldest);
    }
  }
  loadedAvatarUrls.add(url);
}

export function clearLoadedAvatars(): void {
  loadedAvatarUrls.clear();
}
