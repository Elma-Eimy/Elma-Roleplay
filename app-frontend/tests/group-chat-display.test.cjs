const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const vue = require('vue');
const { parse, compileScript } = require('@vue/compiler-sfc');
const { createLoader, sourceRoot } = require('./helpers/load-ts.cjs');

function fixture(initialStorage = []) {
  const filename = path.join(sourceRoot, 'pages/group/detail.vue');
  const source = fs.readFileSync(filename, 'utf8');
  const { descriptor } = parse(source);
  const script = compileScript(descriptor, { id: 'group-display' }).content;
  const code = ts.transpileModule(script, { compilerOptions: {
    target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.CommonJS, esModuleInterop: true,
  } }).outputText;
  const members = [1, 2].map(id => ({ persona_id: id, character: { id: id + 10, avatar_path: `avatar${id}` }, greeting_content: id === 1 ? 'opening' : null }));
  const navigations = [], toasts = [], promptRequests = [];
  const storage = new Map(initialStorage);
  const chatDrafts = createLoader({
    mocks: { '@/api/config': { getBaseUrl: () => 'isolated-server' } },
    globals: {
      uni: {
        getStorageSync: key => storage.get(key),
        setStorageSync: (key, value) => storage.set(key, value),
        removeStorageSync: key => storage.delete(key),
      },
    },
  })('utils/chatDrafts.ts');
  const groupDetailView = createLoader()('utils/groupDetailView.ts');
  const state = Object.fromEntries(source.match(/const \{ group,([\s\S]*?)\} = state;/)[0]
    .replace(/const \{|\} = state;/g, '').split(',').map(name => [name.trim(), vue.ref(null)]));
  Object.assign(state, { group: vue.ref({ session_id: 1, members }), rounds: vue.ref([]),
    portraitData: vue.ref(null), current: vue.ref(null), loading: vue.ref(false), loadingRounds: vue.ref(false),
    operationBusy: vue.ref(false), loadPortraits() {}, loadAdoptedState() {}, loadCandidates: async () => {},
    viewCandidate: async () => {}, command: async () => {}, hide() {}, show() {},
  });
  const scroll = Object.fromEntries(['scrollTop', 'scrollIntoViewId', 'scrollWithAnimation', 'keyboardHeight', 'hasUnreadBelow'].map(key => [key, vue.ref(0)]));
  const anchors = [];
  const focusScrolls = [], modelCalls = [], activations = [], lifecycle = {};
  Object.assign(scroll, { isAndroid: false, resetPinState() {}, followNewContent() {}, pinToBottom() {}, triggerPhasedScroll: () => focusScrolls.push(true),
    maintainScrollPosition: (...args) => anchors.push(args) });
  const prefs = { fontScale: 'lg', lineSpacing: 'compact', bubbleStyle: 'novel', colorTheme: 'dark' };
  const settings = { readingPrefs: prefs, selection: { model: 'chosen-model', thinking_mode: 'enabled', reasoning_effort: 'high' },
    activateSession: id => activations.push(id), refreshModels: async () => {},
    requestGeneration: async (id, options) => { modelCalls.push({ id, options }); return options; } };
  const module = { exports: {} };
  const scope = vue.effectScope();
  let view;
  scope.run(() => {
    vm.runInNewContext(code, { module, exports: module.exports, uni: {
      getSystemInfoSync: () => ({ windowWidth: 390 }), getStorageSync: () => '', setStorageSync() {},
      navigateTo: options => navigations.push(options), showToast: options => toasts.push(options),
    }, require(name) {
      if (name === 'vue') return { ...vue, getCurrentInstance: () => null };
      if (name === '@dcloudio/uni-app') return Object.fromEntries(['onLoad', 'onShow', 'onHide', 'onUnload', 'onReady', 'onResize'].map(key => [key, callback => { lifecycle[key] = callback; }]));
      if (name.endsWith('.vue')) return {};
      if (name.endsWith('/useGroupSessions')) return { useGroupSessionDetail: (_, generation) => { state.generation = generation; return state; } };
      if (name.endsWith('/useChatScroll')) return { useChatScroll: () => scroll };
      if (name.endsWith('/chatSettingsStore')) return { useChatSettingsStore: () => settings };
      if (name.endsWith('/config')) return { getBaseUrl: () => 'isolated-server' };
      if (name.endsWith('/groupSessions')) return { compileGroupMemberPrompt: (...args) => new Promise(resolve => promptRequests.push({ args, resolve })) };
      if (name.endsWith('/characters')) return { getAvatarUrl: value => value };
      if (name.endsWith('/useStoryKeepsakes')) return { STORY_PALETTES: [{}] };
      if (name.endsWith('/groupRounds')) return {};
      if (name.endsWith('/groupDetailView')) return groupDetailView;
      if (name.endsWith('/chatDrafts')) return chatDrafts;
      throw new Error(`Unexpected dependency: ${name}`);
    } }, { filename });
    view = module.exports.default.setup({}, { expose() {} });
  });
  return { view, state, scope, prefs, navigations, toasts, anchors, scroll, settings, modelCalls, activations, lifecycle, focusScrolls, promptRequests, storage, chatDrafts };
}

test('member prompt preview ignores a late response after leaving the group', async () => {
  const f = fixture();
  const pending = f.view.openMemberPrompt(2);
  assert.deepEqual(f.promptRequests[0].args, [1, 2]);
  f.lifecycle.onHide();
  f.promptRequests[0].resolve({ messages: [{ role: 'system', content: 'old prompt' }] });
  await pending;
  assert.equal(f.view.promptPreview.value, null);
  assert.equal(f.view.promptLoading.value, false);
  f.scope.stop();
});

test('group view uses adopted portraits, follows the speaker and keeps candidate previews separate', async () => {
  const f = fixture();
  assert.equal(f.view.hasGreetings.value, true);
  assert.equal(f.view.chatSettingsStore.readingPrefs, f.prefs);
  assert.equal(f.view.backgroundUrl.value, 'avatar1');
  f.state.rounds.value = [{ utterances: [{ speaker_persona_id: 2 }], portraits: [{ persona_id: 2, image_path: 'saved2' }] }];
  assert.equal(f.view.backgroundUrl.value, 'saved2');
  f.state.preview.value = { state_preview: { members: [{ persona_id: 2, portrait: { image_path: 'unselected' } }] } };
  assert.equal(f.view.backgroundUrl.value, 'saved2');
  f.state.portraitData.value = { members: [{ persona_id: 2, image_path: 'adopted2' }] };
  assert.equal(f.view.backgroundUrl.value, 'adopted2');
  f.view.focusedPersona.value = 1;
  assert.equal(f.view.backgroundUrl.value, 'avatar1');
  f.state.group.value = null;
  await vue.nextTick();
  assert.equal(f.view.isImmersive.value, false);
  assert.equal(f.view.focusedPersona.value, null);
  f.scope.stop();
});

test('background failures fall back to the avatar and stale errors cannot hide a new member', () => {
  const f = fixture();
  f.state.portraitData.value = { members: [{ persona_id: 1, image_path: 'portrait1' }] };
  const error = source => ({ currentTarget: { dataset: { source } } });
  f.view.onBackgroundUnavailable(error('portrait1'));
  assert.equal(f.view.backgroundUrl.value, 'avatar1');
  f.view.focusedPersona.value = 2;
  f.view.onBackgroundUnavailable(error('avatar1'));
  assert.equal(f.view.backgroundUrl.value, 'avatar2');
  assert.equal(f.view.isImmersive.value, true);
  f.view.onBackgroundUnavailable(error('avatar2'));
  assert.equal(f.view.isImmersive.value, false);
  f.scope.stop();
});

test('empty and failed new rounds retain the last speaker and adopted portrait', () => {
  const f = fixture();
  f.state.rounds.value = [
    { round_id: 2, round_index: 2, utterances: [], portraits: [] },
    { round_id: 1, round_index: 1, utterances: [{ speaker_persona_id: 2 }], portraits: [{ persona_id: 2, image_path: 'saved2' }] },
  ];
  assert.equal(f.view.backgroundMember.value.persona_id, 2);
  assert.equal(f.view.backgroundUrl.value, 'saved2');
  f.state.portraitData.value = { members: [{ persona_id: 2, image_path: '' }] };
  assert.equal(f.view.backgroundUrl.value, 'avatar2', 'an explicit empty current image must not restore an older portrait');
  f.scope.stop();
});

test('pagination only restores the anchor after success in the same page incarnation', async () => {
  for (const outcome of ['success', 'failure', 'hide', 'switch']) {
    const f = fixture();
    f.state.rounds.value = [{ round_id: 11, round_index: 1, utterances: [] }];
    let finish;
    f.state.loadRounds = () => new Promise(resolve => { finish = resolve; });
    const pending = f.view.moreRounds();
    if (outcome === 'hide') f.view.hide();
    if (outcome === 'switch') {
      const original = f.state.group.value;
      f.state.group.value = null;
      f.state.group.value = original;
    }
    finish(outcome !== 'failure');
    await pending;
    assert.equal(f.anchors.length, outcome === 'success' ? 1 : 0, outcome);
    if (outcome === 'success') {
      assert.equal(f.anchors[0][0], 'group-round-11');
      assert.equal(f.anchors[0][1](), true);
      f.view.hide();
      assert.equal(f.anchors[0][1](), false);
    }
    f.scope.stop();
  }
});

test('group page restores its model scope and uses the shared keyboard padding and focus scroll', async () => {
  const f = fixture();
  f.lifecycle.onShow();
  assert.deepEqual(f.activations, [1]);
  f.view.showDetails.value = true;
  f.view.openModelSettings();
  assert.equal(f.view.showDetails.value, false);
  assert.equal(f.view.isModelSettingsOpen.value, true);
  assert.deepEqual(f.activations, [1, 1]);
  await f.state.generation(1);
  f.settings.selection.model = 'next-model';
  assert.equal(f.modelCalls[0].options.model, 'chosen-model');
  assert.notEqual(f.modelCalls[0].options, f.settings.selection);
  assert.equal(f.view.inputWrapperStyle.value.paddingBottom, undefined);
  f.scroll.keyboardHeight.value = 320;
  assert.equal(f.view.inputWrapperStyle.value.paddingBottom, '14rpx');
  f.view.onFocusChange(true);
  assert.equal(f.view.isFocused.value, true);
  assert.equal(f.focusScrolls.length, 1);
  f.scroll.keyboardHeight.value = 0;
  assert.equal(f.view.inputWrapperStyle.value.paddingBottom, undefined);
  f.view.isModelSettingsOpen.value = true;
  f.view.hide();
  assert.equal(f.view.isModelSettingsOpen.value, false);
  assert.equal(f.view.isFocused.value, false);
  f.scope.stop();
});

test('routine progress stays in the composer while errors and stale history stay visible', () => {
  const f = fixture();
  f.state.current.value = { active_operation: { request_id: 'active' } };
  f.state.canGenerate.value = true;
  f.state.operationBusy.value = true;
  f.state.notice.value = '请求已接受，正在查询后台进展。';
  assert.equal(f.view.composerFeedback.value, '');
  f.state.operationError.value = '结果待确认，请重新查询，勿重复发送。';
  assert.match(f.view.composerFeedback.value, /重新查询/);
  assert.equal(f.view.showFeedbackBanner.value, true);
  f.state.operationError.value = '';
  f.state.historyStale.value = true;
  assert.match(f.view.composerFeedback.value, /刷新/);
  assert.equal(f.view.showFeedbackBanner.value, true);
  f.state.historyStale.value = false;
  f.state.operationBusy.value = false;
  f.state.notice.value = '操作已完成，当前采用内容以最新轮次为准。';
  assert.equal(f.view.composerFeedback.value, '');
  assert.equal(f.view.showFeedbackBanner.value, false);
  f.scope.stop();
});

test('composer shows the scheduled speaker and hands back only after a natural stop', () => {
  const f = fixture();
  f.state.group.value.members[1].character.name = '乙';
  f.state.canGenerate.value = true;
  f.state.canSend.value = true;
  f.state.operationBusy.value = true;
  const latest = { round_id: 7, candidate_id: 42, confirmed: false };
  f.state.current.value = { latest, active_operation: { kind: 'regenerate' } };
  assert.equal(f.view.composerFeedback.value, '正在等角色回复…');
  f.state.current.value.active_operation.speaking_persona_id = 2;
  assert.equal(f.view.composerFeedback.value, '乙 正在接话…');

  f.state.current.value.active_operation = null;
  f.state.operationBusy.value = false;
  const round = { round_id: 7, candidate_id: 42, status: 'awaiting_confirmation', confirmed: false, finish_reason: 'wait_user' };
  f.state.rounds.value = [{ ...round, candidate_id: 41 }];
  assert.equal(f.view.composerFeedback.value, '');
  assert.equal(f.view.showFeedbackBanner.value, false);
  assert.equal(f.view.composerPlaceholder.value, '');
  f.state.rounds.value = [round];
  assert.equal(f.view.composerFeedback.value, '轮到你了');
  assert.equal(f.view.showFeedbackBanner.value, false);
  assert.match(f.view.composerPlaceholder.value, /轮到你了/);
  f.state.rounds.value = [{ ...round, status: 'failed', error_code: 'resource_paused' }];
  assert.equal(f.view.composerFeedback.value, '');
  assert.equal(f.view.showFeedbackBanner.value, false);
  assert.equal(f.view.composerPlaceholder.value, '');
  f.scope.stop();
});

test('group detail restores, persists, clears on send, and preserves draft on leave', () => {
  const f = fixture([['chat_drafts_v1:isolated-server', JSON.stringify({ 'group:1': '未发出的群聊草稿' })]]);
  assert.equal(f.state.draft.value, '未发出的群聊草稿');

  f.state.draft.value = '继续补充一句';
  assert.equal(f.chatDrafts.loadChatDraft('group', 1), '继续补充一句');

  f.state.group.value = null;
  f.state.draft.value = '';
  assert.equal(f.chatDrafts.loadChatDraft('group', 1), '继续补充一句');

  f.state.group.value = { session_id: 1, members: [] };
  assert.equal(f.state.draft.value, '继续补充一句');

  f.state.draft.value = '';
  assert.equal(f.chatDrafts.loadChatDraft('group', 1), '');
  assert.equal(f.storage.size, 0);
  f.scope.stop();
});

test('regenerating hides adopted utterances in place and paused/failed pending candidate switches cleanly without stacking', () => {
  const f = fixture();
  const round = {
    round_id: 1,
    round_index: 1,
    status: 'awaiting_confirmation',
    confirmed: false,
    user_content: 'hi',
    utterances: [{ item_id: 1, content: 'old reply' }],
    pending_candidate: {
      candidate_id: 2,
      status: 'generating',
      error_code: null,
      utterances: [{ item_id: 2, content: 'new partial' }],
    },
  };
  f.state.rounds.value = [round];
  f.state.current.value = { latest: { round_id: 1, candidate_id: 1 } };
  f.state.operationBusy.value = true;
  assert.equal(f.view.isRoundRegenerating(round), true);
  assert.equal(f.view.isRoundGenerating(round), true);
  assert.equal(f.view.activeRoundTab(round), 'pending');
  assert.deepEqual(f.view.displayedUtterances(round).map(item => item.content), ['new partial']);

  f.state.operationBusy.value = false;
  round.pending_candidate.status = 'failed';
  round.pending_candidate.error_code = 'resource_paused';
  assert.equal(f.view.hasPausedOrFailedPendingCandidate(round), true);
  assert.equal(f.view.activeRoundTab(round), 'pending');
  assert.deepEqual(f.view.displayedUtterances(round).map(item => item.content), ['new partial']);

  f.view.setRoundTab(1, 'adopted');
  assert.equal(f.view.activeRoundTab(round), 'adopted');
  assert.deepEqual(f.view.displayedUtterances(round).map(item => item.content), ['old reply']);
  f.scope.stop();
});

test('optimistic send displays immediately, unlocks composer draft once round persists, and reflects speaking persona', () => {
  const f = fixture();
  f.state.group.value.members[1].character.name = '乙';
  f.state.canSend.value = false;
  f.state.operationBusy.value = true;
  f.state.submittingKind.value = 'send';
  f.state.submittedContent.value = 'hello group';
  f.state.submittedBaseRoundId.value = null;
  f.state.rounds.value = [];

  assert.equal(f.view.optimisticUserContent.value, 'hello group');
  assert.equal(f.view.composerDisabled.value, true);

  const persisted = {
    round_id: 10,
    round_index: 1,
    status: 'generating',
    confirmed: false,
    user_content: 'hello group',
    utterances: [],
  };
  f.state.rounds.value = [persisted];
  f.state.current.value = { latest: { round_id: 10 }, active_operation: { kind: 'send', call_count: 1, speaking_persona_id: 2 } };

  assert.equal(f.view.hasPersistedNewSendRound.value, true);
  assert.equal(f.view.optimisticUserContent.value, '');
  assert.equal(f.view.composerDisabled.value, false);
  assert.equal(f.view.isRoundGenerating(persisted), true);
  assert.equal(f.view.waitingSubtitle(persisted), '乙 正在接话…');
  assert.equal(f.view.continuationCopy(persisted), '乙 正在接话…');
  f.scope.stop();
});

test('opening round candidates automatically previews the adopted candidate while guarding stale loads', async () => {
  const f = fixture();
  const viewCalls = [];
  let resolveCandidates;
  f.state.current.value = { latest: { round_id: 1, candidate_id: 12 } };
  f.state.loadCandidates = async (rid) => {
    f.state.candidateRoundId.value = rid;
    await new Promise(resolve => { resolveCandidates = resolve; });
    f.state.candidates.value = [
      { candidate_id: 11, selected: false },
      { candidate_id: 12, selected: true },
    ];
  };
  f.state.viewCandidate = async (rid, cid) => { viewCalls.push([rid, cid]); };

  const opening = f.view.openCandidates(1);
  assert.equal(f.view.showCandidates.value, true);
  resolveCandidates();
  await opening;
  assert.deepEqual(viewCalls, [[1, 12]]);

  f.view.showCandidates.value = false;
  f.state.candidates.value = [];
  const aborted = f.view.openCandidates(1);
  f.view.hide();
  resolveCandidates();
  await aborted;
  assert.deepEqual(viewCalls, [[1, 12]]);
  f.scope.stop();
});

test('groupDetailView pacing & observe helpers plus detail.vue toolbar actions behave consistently', async () => {
  const f = fixture();
  const detailView = createLoader()('utils/groupDetailView.ts');
  assert.equal(detailView.GROUP_PACING_OPTIONS.length, 3);
  assert.equal(detailView.resolveGroupPacing(undefined), 'balanced');
  assert.equal(detailView.resolveGroupPacing('lively'), 'lively');
  assert.equal(detailView.resolveGroupPacingLabel('concise', true), '简短');
  assert.equal(detailView.nextGroupPacing('concise'), 'balanced');
  assert.equal(detailView.nextGroupPacing('balanced'), 'lively');
  assert.equal(detailView.nextGroupPacing('lively'), 'concise');
  assert.equal(detailView.canObserveGroupRound({ canSend: true, roundCount: 0, hasGreetings: false }), false);
  assert.equal(detailView.canObserveGroupRound({ canSend: true, roundCount: 0, hasGreetings: true }), true);
  assert.equal(detailView.isObserveGroupRound({ user_mode: 'observe', user_content: '' }), true);
  assert.equal(detailView.isObserveGroupRound({ user_mode: 'message', user_content: 'hi' }), false);

  const pacingCalls = [];
  const observeCalls = [];
  f.state.canSend.value = true;
  f.state.updatePacing = async next => {
    pacingCalls.push(next);
    f.state.group.value = { ...f.state.group.value, pacing: next };
    return true;
  };
  f.state.observeRound = async () => { observeCalls.push(true); };
  f.scroll.pinToBottom = () => {};

  assert.equal(f.view.canObserve.value, true);
  assert.equal(f.view.pacingCompactLabel.value, '自然');
  await f.view.cyclePacing();
  assert.deepEqual(pacingCalls, ['lively']);
  assert.equal(f.view.pacingCompactLabel.value, '热闹');
  f.view.observe();
  assert.equal(observeCalls.length, 1);
  f.scope.stop();
});

test('liveUtterance and liveSpeakerEmotions dynamically drive activeSpeaker, backgroundMember, and stageMembers during relay', () => {
  const f = fixture();
  f.state.group.value = {
    session_id: 1,
    members: [
      { persona_id: 1, slot: 1, character: { id: 11, name: '甲', avatar_path: 'a.png' }, state: { current_mood: '平静' } },
      { persona_id: 2, slot: 2, character: { id: 12, name: '乙', avatar_path: 'b.png' }, state: { current_mood: '微醺' } },
    ],
  };
  f.state.liveUtterance.value = {
    round_id: 3, candidate_id: 10, sequence: 1,
    speaker_persona_id: 2, speaker_name: '乙', content: '接话中…', reasoning: '思考',
  };
  f.state.liveSpeakerEmotions.value = { 2: '开心' };

  assert.equal(f.view.activeSpeaker.value.persona_id, 2);
  assert.equal(f.view.backgroundMember.value.persona_id, 2);
  const stage = f.view.stageMembers.value;
  assert.equal(stage.find(item => item.personaId === 2).isSpeaking, true);
  assert.equal(stage.find(item => item.personaId === 2).isActive, true);
  assert.equal(stage.find(item => item.personaId === 2).mood, '开心');
  f.scope.stop();
});

test('archived members are excluded from header/stage while all-muted active members block send and show guidance', async () => {
  const f = fixture();
  const detailView = createLoader()('utils/groupDetailView.ts');
  f.state.canGenerate.value = true;
  f.state.canSend.value = true;
  f.state.current.value = { group_revision: 1, latest: null, active_operation: null, capabilities: { can_send: true } };
  f.state.group.value = {
    session_id: 1,
    members: [
      { persona_id: 1, slot: 1, is_muted: true, left_at: null, character: { id: 11, name: '甲', avatar_path: 'a.png' }, state: {} },
      { persona_id: 2, slot: 2, is_muted: true, left_at: null, character: { id: 12, name: '乙', avatar_path: 'b.png' }, state: {} },
      { persona_id: 3, slot: 3, is_muted: false, left_at: '2026-12-09T10:00:00', character: { id: 13, name: '丙', avatar_path: 'c.png' }, state: {} },
    ],
  };
  await vue.nextTick();

  assert.equal(detailView.getActiveGroupMembers(f.state.group.value.members).length, 2);
  assert.equal(detailView.getArchivedGroupMembers(f.state.group.value.members).length, 1);
  assert.equal(detailView.areAllActiveGroupMembersMuted(f.state.group.value.members), true);
  assert.equal(f.view.headerGroupAvatars.value.length, 2);
  assert.equal(f.view.stageMembers.value.length, 2);
  assert.equal(f.view.canSendEffective.value, false);
  assert.equal(f.view.canObserve.value, false);
  assert.equal(f.view.roundViewContext.value.canRegenerate, false);
  assert.equal(f.view.roundViewContext.value.canGenerate, false);
  assert.match(f.view.composerFeedback.value, /暂离/);

  f.view.openMemberMemories(3);
  assert.equal(f.view.memoryModalReadOnly.value, true);
  f.view.openMemberMemories(1);
  assert.equal(f.view.memoryModalReadOnly.value, false);

  f.state.canRegenerate.value = true;
  f.state.group.value = {
    session_id: 1,
    members: [
      { persona_id: 1, slot: 1, is_muted: false, left_at: null, character: { id: 11, name: '甲', avatar_path: 'a.png' }, state: {} },
      ...f.state.group.value.members.slice(1),
    ],
  };
  await vue.nextTick();
  assert.equal(f.view.canSendEffective.value, true);
  assert.equal(f.view.roundViewContext.value.canRegenerate, true);
  assert.equal(f.view.roundViewContext.value.canGenerate, true);
  assert.equal(f.view.composerFeedback.value, '');
  f.scope.stop();
});
