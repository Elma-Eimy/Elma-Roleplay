const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { createLoader, sourceRoot } = require("./helpers/load-ts.cjs");

test("useConfirmDialog resolves confirm, cancel, supersede and reset safely", async () => {
  const { useConfirmDialog } = createLoader()("composables/useConfirmDialog.ts");
  const dialog = useConfirmDialog();

  assert.equal(dialog.confirmState.isOpen, false);

  const first = dialog.confirm({
    title: "删除角色",
    content: "确定要删除吗？",
    confirmText: "删除",
    tone: "danger",
  });
  assert.equal(dialog.confirmState.isOpen, true);
  assert.equal(dialog.confirmState.tone, "danger");
  assert.equal(dialog.confirmState.confirmText, "删除");
  dialog.handleConfirm();
  assert.equal(await first, true);
  assert.equal(dialog.confirmState.isOpen, false);

  const second = dialog.confirm({ title: "二次确认" });
  assert.equal(dialog.confirmState.tone, "primary");
  dialog.handleCancel();
  assert.equal(await second, false);

  // 打开新弹窗或 reset 时，旧未决 Promise 必须安全返回 false
  const superseded = dialog.confirm({ title: "旧确认框" });
  const replacement = dialog.confirm({ title: "新确认框", showCancel: false });
  assert.equal(await superseded, false);
  assert.equal(dialog.confirmState.showCancel, false);
  dialog.resetConfirm();
  assert.equal(await replacement, false);
  assert.equal(dialog.confirmState.isOpen, false);
});

test("character palette styles in chatTheme.css are scoped to has-character-palette", () => {
  const chatTheme = fs.readFileSync(path.join(sourceRoot, "components/chat/chatTheme.css"), "utf8");
  const chatPage = fs.readFileSync(path.join(sourceRoot, "pages/chat/chat.vue"), "utf8");

  assert.match(chatTheme, /\.page-container\.has-character-palette\s*\{\s*--story-readable:\s*var\(--story-accent\);/);
  assert.doesNotMatch(chatTheme, /^\.page-container\s*\{\s*--story-readable:/m);
  assert.match(chatTheme, /\.page-container\.theme-warm:not\(\.is-immersive\):not\(\.has-character-palette\)/);
  assert.match(chatPage, /'has-character-palette':\s*hasCustomPalette/);
});
