<template>
  <view class="panel-stack">
    <AppStatusState
      v-if="isOffline"
      kind="offline"
      title="当前处于离线状态"
      description="本地内容仍可使用，恢复网络后再连接服务器。"
      action-label="重新检查"
      compact
      @action="emit('refresh-network')"
    />

    <!-- 1. 服务节点诊断卡 -->
    <view class="diag-card" :class="`is-${diagTone}`">
      <view class="diag-top">
        <text class="diag-eyebrow atelier-mono">SERVER NODE</text>
        <view
          v-if="!isMock"
          class="diag-recheck-pill"
          :class="{ 'is-busy': connectionState === 'checking' }"
          role="button"
          aria-label="重测连接"
          tabindex="0"
          @tap="connectionState !== 'checking' && emit('test-connection')"
          @keydown.enter.prevent="connectionState !== 'checking' && emit('test-connection')"
          @keydown.space.prevent="connectionState !== 'checking' && emit('test-connection')"
        >
          <text class="diag-recheck-text">{{ connectionState === "checking" ? "检测中…" : "重测连接" }}</text>
        </view>
      </view>

      <view class="diag-status-row">
        <view class="diag-dot" :class="`is-${diagTone}`"></view>
        <text class="diag-title atelier-serif">{{ diagTitle }}</text>
      </view>

      <text class="diag-host atelier-mono">{{ isMock ? "LOCAL MOCK STORE" : baseUrl }}</text>
      <text class="diag-desc">{{ diagDescription }}</text>

      <view class="diag-meta">
        <text class="diag-meta-text">{{ isMock ? "Mock 本地" : "API 模式" }}</text>
        <text class="diag-meta-sep">·</text>
        <text class="diag-meta-text">{{ apiKeyConfigured ? "密钥已配置" : (isMock ? "本地免密" : "未配置密钥") }}</text>
        <template v-if="lastSyncedAt">
          <text class="diag-meta-sep">·</text>
          <text class="diag-meta-text atelier-mono">同步于 {{ lastSyncedAt }}</text>
        </template>
      </view>
    </view>

    <!-- 2. 服务器与凭据分组列表卡 -->
    <view class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title">服务器与凭据</text>
        </view>
      </view>

      <view class="panel-card">
        <view
          class="panel-action-row"
          role="button"
          aria-label="服务器连接地址"
          tabindex="0"
          @tap="emit('open-url-modal')"
          @keydown.enter.prevent="emit('open-url-modal')"
          @keydown.space.prevent="emit('open-url-modal')"
        >
          <view class="panel-action-left">
            <view class="panel-icon-badge">
              <image class="panel-action-icon" src="/static/icons/settings_globe.svg" mode="aspectFit" />
            </view>
            <view class="panel-action-copy">
              <text class="panel-action-title">服务器连接地址</text>
              <text class="panel-action-desc atelier-mono">{{ baseUrl }}</text>
            </view>
          </view>
          <image class="panel-chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
        </view>

        <view
          class="panel-action-row"
          role="button"
          aria-label="API 访问密钥"
          tabindex="0"
          @tap="emit('open-key-modal')"
          @keydown.enter.prevent="emit('open-key-modal')"
          @keydown.space.prevent="emit('open-key-modal')"
        >
          <view class="panel-action-left">
            <view class="panel-icon-badge">
              <image class="panel-action-icon" src="/static/icons/settings_key.svg" mode="aspectFit" />
            </view>
            <view class="panel-action-copy">
              <text class="panel-action-title">API 访问密钥</text>
              <text class="panel-action-desc">{{ apiKeyConfigured ? "已配置 X-API-Key 安全凭据" : "未配置密钥（服务端免密时留空）" }}</text>
            </view>
          </view>
          <image class="panel-chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
        </view>
      </view>
    </view>

    <!-- 3. Mock 危险操作区（仅 Mock 模式可见） -->
    <view v-if="isMock" class="section-group">
      <view class="section-header">
        <view class="section-title-wrap">
          <text class="section-title danger-label">本地数据管理</text>
        </view>
      </view>

      <view class="panel-card danger-card">
        <view
          class="panel-action-row"
          role="button"
          aria-label="重置本地 Mock 数据库"
          tabindex="0"
          @tap="emit('reset-mock-db')"
          @keydown.enter.prevent="emit('reset-mock-db')"
          @keydown.space.prevent="emit('reset-mock-db')"
        >
          <view class="panel-action-left">
            <view class="panel-icon-badge danger-badge">
              <image class="panel-action-icon danger-icon" src="/static/icons/drawer_trash.svg" mode="aspectFit" />
            </view>
            <view class="panel-action-copy">
              <text class="panel-action-title danger-text">重置本地数据库</text>
              <text class="panel-action-desc">清空新建角色与会话并恢复默认 Mock 示例数据</text>
            </view>
          </view>
          <image class="panel-chevron" src="/static/icons/settings_chevron.svg" mode="aspectFit" />
        </view>
      </view>
    </view>

    <!-- 4. 极简居中版本页脚 -->
    <view class="about-footer">
      <text class="about-footer-text">AI 角色扮演 · 私有化故事工作区 v1.0</text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import AppStatusState from "@/components/common/AppStatusState.vue";

const props = defineProps<{
  isMock: boolean;
  isOffline: boolean;
  connectionState: "idle" | "checking" | "connected" | "error";
  connectionError: string;
  baseUrl: string;
  apiKeyConfigured: boolean;
  lastSyncedAt: string;
}>();

const emit = defineEmits<{
  (e: "test-connection"): void;
  (e: "refresh-network"): void;
  (e: "open-url-modal"): void;
  (e: "open-key-modal"): void;
  (e: "reset-mock-db"): void;
}>();

const diagTone = computed(() => {
  if (props.isMock) return "ready";
  if (props.connectionState === "connected") return "ready";
  if (props.connectionState === "error") return "error";
  if (props.connectionState === "checking") return "checking";
  return "idle";
});

const diagTitle = computed(() => {
  if (props.isMock) return "本地模拟运行中";
  if (props.connectionState === "connected") return "服务器连接正常";
  if (props.connectionState === "checking") return "正在检测服务器连接";
  if (props.connectionState === "error") return "服务器连接异常";
  return "尚未检测服务器连接";
});

const diagDescription = computed(() => {
  if (props.isMock) return "参数修改仅作用于本地预览，不会上传至远程后端。";
  if (props.connectionState === "connected") return "已成功同步远程模型目录与引擎配置。";
  if (props.connectionState === "checking") return "正在向服务器请求最新配置状态…";
  if (props.connectionState === "error") return props.connectionError || "请检查服务器地址、端口及 API 密钥是否正确。";
  return "点击右上角「重测连接」验证连通性并同步配置。";
});
</script>

<style scoped>
@import "./settingsPanels.css";

.diag-card {
  padding: 26rpx 28rpx 22rpx;
  display: flex;
  flex-direction: column;
  gap: 10rpx;
  border-radius: 28rpx;
  border: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.08));
  background-color: var(--app-color-surface-elevated, rgba(252, 253, 251, 0.94));
  box-shadow: var(--app-shadow-soft, 0 8rpx 26rpx rgba(36, 58, 49, 0.05));
}

.diag-card.is-ready {
  border-color: rgba(94, 159, 118, 0.24);
  background: linear-gradient(
    145deg,
    rgba(94, 159, 118, 0.1) 0%,
    var(--app-color-surface-elevated, rgba(252, 253, 251, 0.94)) 70%
  );
}

.diag-card.is-error {
  border-color: rgba(217, 101, 93, 0.24);
  background: linear-gradient(
    145deg,
    rgba(217, 101, 93, 0.09) 0%,
    var(--app-color-surface-elevated, rgba(252, 253, 251, 0.94)) 70%
  );
}

.diag-card.is-checking {
  border-color: rgba(214, 156, 74, 0.24);
  background: linear-gradient(
    145deg,
    rgba(214, 156, 74, 0.09) 0%,
    var(--app-color-surface-elevated, rgba(252, 253, 251, 0.94)) 70%
  );
}

.diag-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.diag-eyebrow {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 19rpx;
  font-weight: 700;
  letter-spacing: 2rpx;
}

.diag-recheck-pill {
  height: 48rpx;
  padding: 0 18rpx;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999rpx;
  border: 1px solid var(--app-color-border-strong, rgba(38, 51, 46, 0.14));
  background-color: var(--app-color-surface, #ffffff);
  cursor: pointer;
}

.diag-recheck-pill.is-busy {
  opacity: 0.58;
  pointer-events: none;
}

.diag-recheck-pill:focus-visible {
  outline: 4rpx solid rgba(66, 122, 106, 0.28);
  outline-offset: 2rpx;
}

.diag-recheck-text {
  color: var(--app-color-primary-strong, #427a6a);
  font-size: 21rpx;
  font-weight: 620;
}

.diag-status-row {
  display: flex;
  align-items: center;
  gap: 14rpx;
}

.diag-dot {
  width: 16rpx;
  height: 16rpx;
  border-radius: 50%;
  background-color: var(--app-color-secondary, #8bb8dc);
  box-shadow: 0 0 0 6rpx rgba(139, 184, 220, 0.16);
  flex-shrink: 0;
}

.diag-dot.is-ready {
  background-color: var(--app-color-success, #5e9f76);
  box-shadow: 0 0 0 6rpx rgba(94, 159, 118, 0.2);
}

.diag-dot.is-error {
  background-color: var(--app-color-danger, #d9655d);
  box-shadow: 0 0 0 6rpx rgba(217, 101, 93, 0.2);
}

.diag-dot.is-checking {
  background-color: var(--app-color-warning, #d69c4a);
  box-shadow: 0 0 0 6rpx rgba(214, 156, 74, 0.2);
}

.diag-title {
  color: var(--app-color-text-primary, #26332e);
  font-size: 32rpx;
  font-weight: 700;
}

.diag-host {
  color: var(--app-color-text-primary, #26332e);
  font-size: 23rpx;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.diag-desc {
  color: var(--app-color-text-secondary, #64716b);
  font-size: 22rpx;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.diag-meta {
  margin-top: 6rpx;
  padding-top: 12rpx;
  border-top: 1px solid var(--app-color-border, rgba(38, 51, 46, 0.07));
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8rpx;
}

.diag-meta-text,
.diag-meta-sep {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 21rpx;
}

.danger-label,
.danger-text {
  color: var(--app-color-danger, #d9655d);
}

.danger-card {
  border-color: rgba(217, 101, 93, 0.2);
}

.danger-badge {
  background-color: rgba(217, 101, 93, 0.1);
}

.danger-icon {
  opacity: 0.88;
  filter: none;
}

.about-footer {
  padding: 12rpx 0 4rpx;
  text-align: center;
}

.about-footer-text {
  color: var(--app-color-text-muted, #8a9790);
  font-size: 21rpx;
}
</style>
