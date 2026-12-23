<script setup lang="ts">
import { onLaunch, onShow, onHide } from "@dcloudio/uni-app";
import { useChatSettingsStore } from "@/store/chatSettingsStore";
onLaunch(() => {
  console.log("App Launch");
  // #ifndef H5
  // 在 App/小程序平台，启动时立刻隐藏原生 tabBar
  // H5 平台通过 CSS uni-tabbar { display:none } 统一隐藏
  uni.hideTabBar({ animation: false });
  // #endif
});
onShow(() => {
  console.log("App Show");
  try {
    useChatSettingsStore().syncThemeChrome();
  } catch {
    // Pinia 尚未就绪时忽略
  }
});
onHide(() => {
  console.log("App Hide");
});
</script>

<style>
/* ===== 在 H5 平台中全局隐藏原生的 Uni-App TabBar 导航栏 ===== */
uni-tabbar {
  display: none !important;
}

/* ===== 全局布局约束 ===== */
html,
body,
#app {
  height: 100vh;
  height: 100dvh;
  margin: 0;
  padding: 0;
  overflow: hidden;
  background-color: #f8faf7;
  color: #20362f;
  font-family: var(--app-font-sans, -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", "Microsoft YaHei", "Segoe UI", Roboto, Helvetica, Arial, sans-serif);
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}

/* ===== 移动端安全区域变量定义 ===== */
:root,
page {
  --safe-area-top: env(safe-area-inset-top);
  --safe-area-bottom: env(safe-area-inset-bottom);
  --safe-area-left: env(safe-area-inset-left);
  --safe-area-right: env(safe-area-inset-right);

  --app-color-background: #f8faf7;
  --app-color-surface: #ffffff;
  --app-color-surface-soft: rgba(255, 255, 255, 0.78);
  --app-color-surface-translucent: rgba(255, 255, 255, 0.88);
  --app-color-surface-muted: #f1f5f3;
  --app-color-surface-elevated: rgba(255, 255, 255, 0.92);
  --app-color-text-primary: #20362f;
  --app-color-text-secondary: #576c65;
  --app-color-text-muted: #5c6f68;
  --app-color-primary: #70ae9b;
  --app-color-primary-strong: #316957;
  --app-color-primary-soft: rgba(112, 174, 155, 0.14);
  --app-color-secondary: #8bb8dc;
  --app-color-warm: #f1c98d;
  --app-color-border: rgba(38, 51, 46, 0.08);
  --app-color-border-strong: rgba(38, 51, 46, 0.14);
  --app-color-success: #5e9f76;
  --app-color-warning: #d69c4a;
  --app-color-danger: #d9655d;
  --app-color-mask: rgba(25, 37, 32, 0.42);
  --app-color-bubble-ai: rgba(255, 255, 255, 0.62);
  --app-color-bubble-ai-border: rgba(255, 255, 255, 0.56);
  --app-color-bubble-user: rgba(225, 239, 233, 0.9);
  --app-color-bubble-user-border: rgba(112, 174, 155, 0.16);
  --app-color-thought-bg: rgba(247, 249, 247, 0.72);
  --app-color-thought-expanded-bg: rgba(238, 246, 241, 0.82);
  --app-color-skeleton-base: rgba(255, 255, 255, 0.56);
  --app-color-skeleton-shine: rgba(255, 255, 255, 0.96);
  --app-glow-primary: rgba(112, 174, 155, 0.14);
  --app-glow-secondary: rgba(139, 184, 220, 0.13);
  --app-glow-warm: rgba(241, 201, 141, 0.12);
  --app-icon-filter: none;
  --app-tab-active-icon-filter: none;
  --app-focus-ring: rgba(66, 122, 106, 0.3);
  --app-dirty-bar-bg: #21322c;
  --app-dirty-bar-border: rgba(255, 255, 255, 0.12);
  --app-dirty-bar-text: #f3f7f4;
  --app-dirty-bar-accent: #70ae9b;
  --app-dirty-bar-accent-text: #16231e;
  --app-paper-grain-opacity: 0.036;
  --app-paper-grain-dot: rgba(38, 51, 46, 0.42);
  --app-tone-pine: #3f7e6d;
  --app-tone-pine-soft: rgba(112, 174, 155, 0.14);
  --app-tone-plum: #9c5b6d;
  --app-tone-plum-soft: rgba(156, 91, 109, 0.13);
  --app-tone-amber: #a16f37;
  --app-tone-amber-soft: rgba(186, 134, 78, 0.14);
  --app-tone-mist: #4a6f9c;
  --app-tone-mist-soft: rgba(104, 148, 200, 0.14);
  --app-tone-slate: #576c65;
  --app-tone-slate-soft: rgba(100, 113, 107, 0.12);
  --app-font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", "Microsoft YaHei", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  --app-font-serif: Georgia, "Songti SC", "Noto Serif SC", "Source Han Serif SC", "STSong", "SimSun", serif;
  --app-font-narration: "Kaiti SC", "STKaiti", "LXGW WenKai", "Noto Serif SC", "Songti SC", Georgia, serif;

  --app-font-size-caption: 22rpx;
  --app-font-size-body-sm: 24rpx;
  --app-font-size-body: 28rpx;
  --app-font-size-title-sm: 32rpx;
  --app-font-size-title: 40rpx;
  --app-font-size-display: 52rpx;

  --app-radius-xs: 10rpx;
  --app-radius-sm: 16rpx;
  --app-radius-md: 24rpx;
  --app-radius-lg: 36rpx;
  --app-radius-pill: 999rpx;

  --app-space-xs: 8rpx;
  --app-space-sm: 12rpx;
  --app-space-md: 20rpx;
  --app-space-lg: 28rpx;
  --app-space-xl: 36rpx;
  --app-space-2xl: 48rpx;

  --app-page-gutter: 36rpx;
  --app-control-height: 88rpx;
  --app-touch-target: 88rpx;
  --app-header-height: 112rpx;

  --app-shadow-soft: 0 12rpx 36rpx rgba(45, 72, 62, 0.08);
  --app-shadow-raised: 0 20rpx 52rpx rgba(45, 72, 62, 0.12);

  --app-motion-fast: 160ms;
  --app-motion-normal: 240ms;
  --app-motion-slow: 360ms;
}

/* ===== 安全区域属性在页面整体的应用 ===== */
page {
  width: 100%;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
  box-sizing: border-box;
  background-color: var(--app-color-background);
}

/* ===== 全局样式重置 ===== */
* {
  box-sizing: border-box;
  -webkit-tap-highlight-color: transparent;
}

/* ===== 滚动条外观样式定制 ===== */
::-webkit-scrollbar {
  width: 4px;
}

::-webkit-scrollbar-track {
  background: transparent;
}

::-webkit-scrollbar-thumb {
  background: rgba(124, 137, 131, 0.36);
  border-radius: 2px;
}

/* ===== 跨页面基础样式 ===== */
.app-page {
  position: relative;
  width: 100%;
  min-height: 100%;
  background-color: var(--app-color-background);
  color: var(--app-color-text-primary);
}

.app-card {
  background-color: var(--app-color-surface);
  border: 1px solid var(--app-color-border);
  border-radius: var(--app-radius-md);
  box-shadow: var(--app-shadow-soft);
}

.app-label {
  display: inline-flex;
  align-items: center;
  min-height: 44rpx;
  padding: 0 16rpx;
  border-radius: var(--app-radius-pill);
  background-color: var(--app-color-primary-soft);
  color: var(--app-color-primary-strong);
  font-size: var(--app-font-size-caption);
  font-weight: 600;
}

.app-icon-button {
  display: flex;
  width: var(--app-touch-target);
  height: var(--app-touch-target);
  align-items: center;
  justify-content: center;
  border-radius: var(--app-radius-pill);
  transition:
    transform var(--app-motion-fast) ease,
    background-color var(--app-motion-fast) ease;
}

.app-icon-button:active {
  background-color: var(--app-color-primary-soft);
  transform: scale(0.94);
}

/* ===== 页面进入与状态切换 ===== */
.app-motion-enter {
  animation: app-page-enter var(--app-motion-slow) cubic-bezier(0.16, 1, 0.3, 1) both;
}

@keyframes app-page-enter {
  from {
    opacity: 0;
    transform: translateY(10rpx);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* 遵循系统的“减少动态效果”偏好，并避免流式输出时产生额外跳动。 */
@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    scroll-behavior: auto !important;
    animation-duration: 1ms !important;
    animation-delay: 0ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 1ms !important;
  }
}

/* ===== 全站暖羊皮护眼色调 ===== */
.app-theme-warm,
html.app-theme-warm,
html.app-theme-warm body,
html.app-theme-warm #app {
  --app-color-background: #fcf4e4;
  --app-color-surface: #fffaf1;
  --app-color-surface-soft: rgba(255, 250, 241, 0.84);
  --app-color-surface-translucent: rgba(255, 250, 241, 0.92);
  --app-color-surface-muted: #ece4d5;
  --app-color-surface-elevated: rgba(255, 250, 241, 0.94);
  --app-color-text-primary: #432e24;
  --app-color-text-secondary: #7c604a;
  --app-color-text-muted: #81664e;
  --app-color-primary: #96724c;
  --app-color-primary-strong: #8c4c2b;
  --app-color-primary-soft: rgba(150, 114, 76, 0.14);
  --app-color-border: rgba(51, 42, 34, 0.09);
  --app-color-border-strong: rgba(51, 42, 34, 0.16);
  --app-color-bubble-ai: rgba(252, 248, 240, 0.86);
  --app-color-bubble-ai-border: rgba(122, 98, 72, 0.12);
  --app-color-bubble-user: rgba(244, 227, 205, 0.92);
  --app-color-bubble-user-border: rgba(150, 114, 76, 0.22);
  --app-color-thought-bg: rgba(242, 234, 220, 0.78);
  --app-color-thought-expanded-bg: rgba(238, 228, 211, 0.88);
  --app-color-skeleton-base: rgba(236, 228, 213, 0.72);
  --app-color-skeleton-shine: rgba(255, 250, 241, 0.96);
  --app-shadow-soft: 0 12rpx 36rpx rgba(78, 59, 38, 0.08);
  --app-shadow-raised: 0 20rpx 52rpx rgba(78, 59, 38, 0.13);
  --app-glow-primary: rgba(182, 138, 88, 0.16);
  --app-glow-secondary: rgba(214, 172, 114, 0.14);
  --app-glow-warm: rgba(236, 198, 134, 0.16);
  --app-icon-filter: sepia(0.28) brightness(0.88);
  --app-tab-active-icon-filter: sepia(0.82) saturate(1.15) hue-rotate(-14deg) brightness(0.86);
  --app-focus-ring: rgba(150, 114, 76, 0.34);
  --app-dirty-bar-bg: #3a2d22;
  --app-dirty-bar-border: rgba(255, 250, 241, 0.16);
  --app-dirty-bar-text: #fffaf1;
  --app-dirty-bar-accent: #d8ae76;
  --app-dirty-bar-accent-text: #2a1e15;
  --app-paper-grain-opacity: 0.048;
  --app-paper-grain-dot: rgba(104, 76, 46, 0.52);
  --app-tone-pine: #62765c;
  --app-tone-pine-soft: rgba(98, 118, 92, 0.14);
  --app-tone-plum: #9d5c55;
  --app-tone-plum-soft: rgba(157, 92, 85, 0.14);
  --app-tone-amber: #8d673b;
  --app-tone-amber-soft: rgba(141, 103, 59, 0.15);
  --app-tone-mist: #596f85;
  --app-tone-mist-soft: rgba(89, 111, 133, 0.14);
  --app-tone-slate: #7c604a;
  --app-tone-slate-soft: rgba(111, 98, 85, 0.13);
  background-color: #fcf4e4;
  color: #432e24;
}

/* ===== 全站夜间深松林色调（支持手动切换与跟随系统） ===== */
.app-theme-dark,
html.app-theme-dark,
html.app-theme-dark body,
html.app-theme-dark #app {
  --app-color-background: #1c2929;
  --app-color-surface: #233333;
  --app-color-surface-soft: rgba(35, 51, 51, 0.84);
  --app-color-surface-translucent: rgba(35, 51, 51, 0.92);
  --app-color-surface-muted: #22302b;
  --app-color-surface-elevated: rgba(35, 51, 51, 0.94);
  --app-color-text-primary: #e0eeeb;
  --app-color-text-secondary: #abc0ba;
  --app-color-text-muted: #9fb4ae;
  --app-color-primary: #70ae9b;
  --app-color-primary-strong: #91d5bc;
  --app-color-primary-soft: rgba(112, 174, 155, 0.18);
  --app-color-border: rgba(255, 255, 255, 0.09);
  --app-color-border-strong: rgba(255, 255, 255, 0.16);
  --app-color-bubble-ai: rgba(35, 51, 51, 0.9);
  --app-color-bubble-ai-border: rgba(255, 255, 255, 0.08);
  --app-color-bubble-user: rgba(42, 71, 65, 0.88);
  --app-color-bubble-user-border: rgba(154, 209, 191, 0.22);
  --app-color-thought-bg: rgba(22, 31, 28, 0.85);
  --app-color-thought-expanded-bg: rgba(28, 42, 37, 0.92);
  --app-color-skeleton-base: rgba(35, 51, 51, 0.72);
  --app-color-skeleton-shine: rgba(43, 60, 54, 0.94);
  --app-shadow-soft: 0 12rpx 36rpx rgba(0, 0, 0, 0.28);
  --app-shadow-raised: 0 20rpx 52rpx rgba(0, 0, 0, 0.42);
  --app-glow-primary: rgba(112, 174, 155, 0.16);
  --app-glow-secondary: rgba(94, 138, 152, 0.12);
  --app-glow-warm: rgba(176, 144, 102, 0.08);
  --app-icon-filter: brightness(0) invert(0.88);
  --app-tab-active-icon-filter: brightness(1.62) saturate(0.85);
  --app-focus-ring: rgba(154, 209, 191, 0.36);
  --app-dirty-bar-bg: #23342e;
  --app-dirty-bar-border: rgba(255, 255, 255, 0.14);
  --app-dirty-bar-text: #e0eeeb;
  --app-dirty-bar-accent: #8ac7b4;
  --app-dirty-bar-accent-text: #12201b;
  --app-paper-grain-opacity: 0.018;
  --app-paper-grain-dot: rgba(231, 239, 233, 0.24);
  --app-tone-pine: #91d5bc;
  --app-tone-pine-soft: rgba(112, 174, 155, 0.18);
  --app-tone-plum: #e4a3b1;
  --app-tone-plum-soft: rgba(228, 163, 177, 0.18);
  --app-tone-amber: #e2b583;
  --app-tone-amber-soft: rgba(226, 181, 131, 0.18);
  --app-tone-mist: #9bc2ee;
  --app-tone-mist-soft: rgba(155, 194, 238, 0.18);
  --app-tone-slate: #abc0ba;
  --app-tone-slate-soft: rgba(168, 184, 176, 0.16);
  background-color: #1c2929;
  color: #e0eeeb;
}

@media (prefers-color-scheme: dark) {
  .app-theme-system,
  html.app-theme-system,
  html.app-theme-system body,
  html.app-theme-system #app {
    --app-color-background: #1c2929;
    --app-color-surface: #233333;
    --app-color-surface-soft: rgba(35, 51, 51, 0.84);
    --app-color-surface-translucent: rgba(35, 51, 51, 0.92);
    --app-color-surface-muted: #22302b;
    --app-color-surface-elevated: rgba(35, 51, 51, 0.94);
    --app-color-text-primary: #e0eeeb;
    --app-color-text-secondary: #abc0ba;
    --app-color-text-muted: #9fb4ae;
    --app-color-primary: #70ae9b;
    --app-color-primary-strong: #91d5bc;
    --app-color-primary-soft: rgba(112, 174, 155, 0.18);
    --app-color-border: rgba(255, 255, 255, 0.09);
    --app-color-border-strong: rgba(255, 255, 255, 0.16);
    --app-color-bubble-ai: rgba(35, 51, 51, 0.9);
    --app-color-bubble-ai-border: rgba(255, 255, 255, 0.08);
    --app-color-bubble-user: rgba(42, 71, 65, 0.88);
    --app-color-bubble-user-border: rgba(154, 209, 191, 0.22);
    --app-color-thought-bg: rgba(22, 31, 28, 0.85);
    --app-color-thought-expanded-bg: rgba(28, 42, 37, 0.92);
    --app-color-skeleton-base: rgba(35, 51, 51, 0.72);
    --app-color-skeleton-shine: rgba(43, 60, 54, 0.94);
    --app-shadow-soft: 0 12rpx 36rpx rgba(0, 0, 0, 0.28);
    --app-shadow-raised: 0 20rpx 52rpx rgba(0, 0, 0, 0.42);
    --app-glow-primary: rgba(112, 174, 155, 0.16);
    --app-glow-secondary: rgba(94, 138, 152, 0.12);
    --app-glow-warm: rgba(176, 144, 102, 0.08);
    --app-icon-filter: brightness(0) invert(0.88);
    --app-tab-active-icon-filter: brightness(1.62) saturate(0.85);
    --app-focus-ring: rgba(154, 209, 191, 0.36);
    --app-dirty-bar-bg: #23342e;
    --app-dirty-bar-border: rgba(255, 255, 255, 0.14);
    --app-dirty-bar-text: #e0eeeb;
    --app-dirty-bar-accent: #8ac7b4;
    --app-dirty-bar-accent-text: #12201b;
    --app-paper-grain-opacity: 0.018;
    --app-paper-grain-dot: rgba(231, 239, 233, 0.24);
    --app-tone-pine: #91d5bc;
    --app-tone-pine-soft: rgba(112, 174, 155, 0.18);
    --app-tone-plum: #e4a3b1;
    --app-tone-plum-soft: rgba(228, 163, 177, 0.18);
    --app-tone-amber: #e2b583;
    --app-tone-amber-soft: rgba(226, 181, 131, 0.18);
    --app-tone-mist: #9bc2ee;
    --app-tone-mist-soft: rgba(155, 194, 238, 0.18);
    --app-tone-slate: #abc0ba;
    --app-tone-slate-soft: rgba(168, 184, 176, 0.16);
    background-color: #1c2929;
    color: #e0eeeb;
  }
}

/* 画册与首页共用的角色配色书签。 */
.story-ribbon {
  position: absolute;
  z-index: 1;
  right: 22rpx;
  top: 0;
  width: 28rpx;
  height: 48rpx;
  background: var(--story-accent);
  border: 1px solid var(--story-mist);
  border-top: 0;
  clip-path: polygon(0 0, 100% 0, 100% 100%, 50% 77%, 0 100%);
  pointer-events: none;
}
</style>
