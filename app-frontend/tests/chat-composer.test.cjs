const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { parse, compileTemplate } = require("@vue/compiler-sfc");
const vue = require("vue");
const { createLoader, sourceRoot } = require("./helpers/load-ts.cjs");

const filename = path.join(sourceRoot, "components/chat/ChatComposer.vue");
const { descriptor } = parse(fs.readFileSync(filename, "utf8"));
const compiled = compileTemplate({ source: descriptor.template.content, filename, id: "composer-test" });
assert.deepEqual(compiled.errors, []);
const code = compiled.code
  .replace(/import \{([\s\S]*?)\} from "vue"/, (_, names) => `const {${names.replace(/ as /g, ": ")}} = vue;`)
  .replace("export function render", "function render");
const render = vm.runInNewContext(`${code}\nrender`, {
  vue: {
    ...vue,
    renderSlot: (slots, name) => (slots && typeof slots[name] === "function" ? slots[name]() : null),
  },
});

function find(node, className) {
  if (!node || typeof node !== "object") return null;
  if (String(node.props?.class || "").split(" ").includes(className)) return node;
  for (const child of Array.isArray(node.children) ? node.children : []) {
    const match = find(child, className);
    if (match) return match;
  }
  return null;
}

test("composer blocks both send gestures while disabled or generating and honors group input limits", () => {
  for (const [disabled, sendDisabled, isGenerating] of [[true, false, false], [false, true, false], [false, false, true], [false, false, false]]) {
    const events = [];
    const tree = render({ modelValue: "draft", disabled, sendDisabled, isGenerating, maxlength: 20000,
      showModelSettings: false, isAndroid: false, isFocused: false, wrapperStyle: {},
      keyboardHeight: 0, placeholderText: "", emit: event => events.push(event), handleInput() {},
    }, []);
    const input = find(tree, "chat-input"), send = find(tree, "send-btn");
    assert.equal(input.props.maxlength, 20000);
    assert.equal(input.props.disabled, disabled);
    input.props.onConfirm();
    send.props.onTap();
    assert.equal(events.length, disabled || sendDisabled || isGenerating ? 0 : 2);
    assert.equal(find(tree, "reasoning-toggle-row"), null);
  }
});

test("composer places a compact accessible model button inside single-chat input", () => {
  const events = [];
  const tree = render({
    modelValue: "", disabled: false, sendDisabled: false, isGenerating: false, maxlength: 20000,
    showModelSettings: true, useReasoning: true, modelSummary: "Demo · 推理",
    isAndroid: false, isFocused: false, wrapperStyle: {}, keyboardHeight: 0, placeholderText: "",
    $slots: {}, emit: event => events.push(event), handleInput() {},
  }, []);
  const inputArea = find(tree, "input-area");
  const button = find(inputArea, "reasoning-toggle-btn-inline");
  assert.equal(find(tree, "reasoning-toggle-row"), null);
  assert.ok(button);
  assert.match(String(inputArea.props.class), /has-inline-model/);
  assert.match(String(button.props.class), /is-reasoning/);
  assert.equal(button.props["aria-label"], "模型与生成设置：Demo · 推理");
  assert.equal(find(button, "reasoning-label"), null);
  assert.equal(find(button, "reasoning-icon").props.src, "/static/icons/chat_sparkle_active.svg");
  button.props.onTap();
  for (const key of ["Enter", " "]) {
    for (const handler of button.props.onKeydown) handler({ key, preventDefault() {} });
  }
  assert.deepEqual(events, ["open-model-settings", "open-model-settings", "open-model-settings"]);
});

test("composer renders toolbar slots alongside model settings row", () => {
  const tree = render({
    modelValue: "", disabled: false, sendDisabled: false, isGenerating: false, maxlength: 20000,
    showModelSettings: true, useReasoning: false, modelSummary: "Demo",
    isAndroid: false, isFocused: false, wrapperStyle: {}, keyboardHeight: 0, placeholderText: "",
    $slots: {
      "toolbar-extra": () => vue.h("span", { class: "mock-extra" }, "pacing"),
      "toolbar-right": () => vue.h("span", { class: "mock-right" }, "observe"),
    },
    emit() {}, handleInput() {},
  }, []);
  assert.ok(find(tree, "reasoning-toggle-row"));
  const leading = find(tree, "composer-toolbar-leading");
  const trailing = find(tree, "composer-toolbar-trailing");
  assert.ok(leading && find(leading, "reasoning-toggle-btn"));
  assert.ok(leading && find(leading, "mock-extra"));
  assert.ok(trailing && find(trailing, "mock-right"));
  assert.equal(find(tree, "reasoning-toggle-btn-inline"), null);
});

test("shared chat markdown retains dialogue and state formatting while escaping raw HTML", () => {
  const markdown = createLoader({ mocks: { "markdown-it": { default: require("markdown-it") } } })("utils/markdown.ts");
  const html = markdown.renderChatMarkdown('**你好**\n“欢迎回来”\n<script>alert(1)</script>\n\n```state\n心情：开心\n```');
  assert.match(html, /class="md-strong"/);
  assert.match(html, /class="md-dialogue"/);
  assert.match(html, /class="md-status-card"/);
  assert.match(html, /&lt;script&gt;/);
  assert.doesNotMatch(html, /<script>/);
});
