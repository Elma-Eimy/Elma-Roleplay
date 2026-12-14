<template>
  <view class="avatar-image-frame">
    <view class="avatar-image-stage" :class="{ 'is-portrait-focal': focal === 'portrait' }">
      <view v-if="shouldShowSkeleton" class="avatar-image-skeleton"></view>
      <image
        v-if="shouldShowPlaceholder"
        class="avatar-image-placeholder"
        :src="activePlaceholderSrc"
        :mode="mode"
        :lazy-load="false"
        :fade-show="false"
        @error="onPlaceholderError"
      />
      <image
        class="avatar-image-main"
        :class="{ 'is-loaded': isLoaded }"
        :src="displaySrc"
        :mode="mode"
        :lazy-load="lazyLoad"
        :fade-show="fadeShow"
        @load="onLoad"
        @error="onError"
      />
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { DEFAULT_AVATAR_URL } from "@/api/characters";
import {
  hasLoadedAvatar,
  markAvatarLoaded,
  resolveAvatarFallbackChain,
} from "@/utils/avatarImage";

type ImageMode =
  | "scaleToFill"
  | "aspectFit"
  | "aspectFill"
  | "widthFix"
  | "heightFix"
  | "top"
  | "bottom"
  | "center"
  | "left"
  | "right"
  | "top left"
  | "top right"
  | "bottom left"
  | "bottom right";

const props = withDefaults(defineProps<{
  src?: string;
  fallbackSrc?: string;
  placeholderSrc?: string;
  mode?: ImageMode;
  focal?: "center" | "portrait";
  lazyLoad?: boolean;
  fadeShow?: boolean;
  showSkeleton?: boolean;
}>(), {
  src: "",
  fallbackSrc: "",
  placeholderSrc: "",
  mode: "aspectFill",
  focal: "center",
  lazyLoad: true,
  fadeShow: true,
  showSkeleton: true,
});

const fallbackChain = ref<string[]>([DEFAULT_AVATAR_URL]);
const fallbackIndex = ref(0);
const isLoaded = ref(false);
const placeholderFailed = ref(false);

const displaySrc = computed(
  () => fallbackChain.value[fallbackIndex.value] || DEFAULT_AVATAR_URL,
);

const activePlaceholderSrc = computed(() => {
  if (placeholderFailed.value || !props.placeholderSrc) return "";
  if (props.placeholderSrc === displaySrc.value) return "";
  return props.placeholderSrc;
});

const shouldShowPlaceholder = computed(
  () => !isLoaded.value && !!activePlaceholderSrc.value,
);

const shouldShowSkeleton = computed(
  () =>
    props.showSkeleton &&
    !isLoaded.value &&
    !activePlaceholderSrc.value &&
    displaySrc.value !== DEFAULT_AVATAR_URL,
);

const syncSource = () => {
  const chain = resolveAvatarFallbackChain(
    props.src,
    props.fallbackSrc,
    DEFAULT_AVATAR_URL,
  );
  fallbackChain.value = chain;
  fallbackIndex.value = 0;
  placeholderFailed.value = false;
  const target = chain[0] || DEFAULT_AVATAR_URL;
  isLoaded.value = target === DEFAULT_AVATAR_URL || hasLoadedAvatar(target);
};

watch(
  () => [props.src, props.fallbackSrc, props.placeholderSrc],
  syncSource,
  { immediate: true },
);

const onLoad = () => {
  markAvatarLoaded(displaySrc.value);
  isLoaded.value = true;
};

const onPlaceholderError = () => {
  placeholderFailed.value = true;
};

const onError = () => {
  if (fallbackIndex.value < fallbackChain.value.length - 1) {
    fallbackIndex.value += 1;
    const nextTarget = displaySrc.value;
    isLoaded.value = nextTarget === DEFAULT_AVATAR_URL || hasLoadedAvatar(nextTarget);
    return;
  }
  isLoaded.value = true;
};
</script>

<style scoped>
.avatar-image-frame {
  display: block;
  overflow: hidden;
}

.avatar-image-stage {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  border-radius: inherit;
}

.avatar-image-skeleton {
  position: absolute;
  inset: 0;
  background: linear-gradient(
    105deg,
    var(--app-color-skeleton-base, rgba(112, 174, 155, 0.10)) 16%,
    var(--app-color-skeleton-shine, rgba(255, 255, 255, 0.28)) 38%,
    var(--app-color-skeleton-base, rgba(112, 174, 155, 0.10)) 60%
  );
  background-size: 220% 100%;
  animation: avatar-skeleton-shimmer 1.4s ease-in-out infinite;
}

.avatar-image-placeholder,
.avatar-image-main {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
}

.avatar-image-main {
  opacity: 0;
  transition: opacity var(--app-motion-fast, 160ms) ease;
}

.avatar-image-main.is-loaded {
  opacity: 1;
}

.avatar-image-stage.is-portrait-focal .avatar-image-placeholder,
.avatar-image-stage.is-portrait-focal .avatar-image-main {
  object-position: center 20%;
}

/* #ifdef H5 */
.avatar-image-stage.is-portrait-focal :deep(img),
.avatar-image-stage.is-portrait-focal :deep(div) {
  object-position: center 20%;
  background-position: center 20% !important;
}
/* #endif */

@keyframes avatar-skeleton-shimmer {
  from {
    background-position: 100% 0;
  }
  to {
    background-position: -120% 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .avatar-image-skeleton {
    animation: none;
  }

  .avatar-image-main {
    transition: none;
  }
}
</style>
