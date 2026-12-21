const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ts = require('typescript'), vue = require('vue');
const { parse, compileScript } = require('@vue/compiler-sfc');
const { createLoader, sourceRoot } = require('./helpers/load-ts.cjs');
const chatBubbleContent = createLoader()('utils/chatBubbleContent.ts');
function component(name, props, mocks, uni = {}) {
  const filename = path.join(sourceRoot, 'components/chat', name + '.vue');
  const script = compileScript(parse(fs.readFileSync(filename, 'utf8')).descriptor, { id: name }).content;
  const code = ts.transpileModule(script, { compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.CommonJS } }).outputText;
  const module = { exports: {} }, scope = vue.effectScope();
  const emitted = [];
  let exposed = {};
  const state = scope.run(() => { vm.runInNewContext(code, { module, exports: module.exports, uni, console, setTimeout, clearTimeout, setInterval, clearInterval,
    require(id) { if (id === 'vue') return vue; if (id.endsWith('.vue')) return {}; if (id in mocks) return mocks[id]; throw new Error('Unexpected: ' + id); } });
    return module.exports.default.setup(props, {
      expose(value) { exposed = value || {}; },
      emit(event, ...args) { emitted.push({ event, args }); },
    }); });
  return { state, scope, emitted, get exposed() { return exposed; } };
}
const flush = async () => { for (let i = 0; i < 8; i++) await vue.nextTick(); };
test('shared bubble in group mode is pure and cannot emit or trigger candidate switches or audio playback', () => {
  const f = component('ChatBubble', { readOnly: true, message: { id: 9, role: 'assistant', status: 'done', content: 'hello', candidates: [{id:1},{id:2}] }, userNickname: '群聊用户', characterName: '群聊角色' }, {
    '@/utils/markdown': { renderChatMarkdown: s => s },
    '@/utils/chatDisplay': { createBoundedCache: () => new Map(), formatThoughtTitle: s => s, lastNonEmptyLine: s => s },
    '@/utils/chatBubbleContent': chatBubbleContent,
  });
  f.state.switchCandidateVersion(1); f.state.playTTS(); f.state.handleLongPress();
  assert.equal(f.emitted.length, 0);
  assert.equal(f.state.replacePlaceholders('{{char}}对{{user}}说'), '群聊角色对群聊用户说');
  f.scope.stop();

  const interactive = component('ChatBubble', { readOnly: false, message: { id: 9, role: 'assistant', status: 'done', content: 'hello', candidates: [{id:11},{id:12}], active_index: 0 }, userNickname: '单聊用户', characterName: '单聊角色' }, {
    '@/utils/markdown': { renderChatMarkdown: s => s },
    '@/utils/chatDisplay': { createBoundedCache: () => new Map(), formatThoughtTitle: s => s, lastNonEmptyLine: s => s },
    '@/utils/chatBubbleContent': chatBubbleContent,
  });
  interactive.state.switchCandidateVersion(1); interactive.state.playTTS();
  assert.deepEqual(JSON.parse(JSON.stringify(interactive.emitted)), [
    { event: 'switch-candidate', args: [{ messageId: 9, candidateId: 12 }] },
    { event: 'play-tts', args: [{ id: 9, role: 'assistant', status: 'done', content: 'hello', candidates: [{id:11},{id:12}], active_index: 0 }] },
  ]);
  interactive.scope.stop();
});
test('shared memory browser scopes group requests and rejects single-chat writes and late member results', async () => {
  const requests = [], singleCalls = [], groupEdits = [], groupDeletes = [];
  const props = vue.reactive({ isOpen:true, sessionId:42, groupPersonaId:1, readOnly:false });
  const f = component('MemoryManagerModal', props, {
    '@/utils/memoryGraphView': createLoader()('utils/memoryGraphView.ts'),
    '@/api/groupSessions': {
      getGroupMemberMemories: (...args) => new Promise(resolve => requests.push({args, resolve})),
      updateGroupMemberMemory: async (...args) => { groupEdits.push(args); return { message: 'ok', memory: { id: args[2], content: args[3] } }; },
      deleteGroupMemberMemory: async (...args) => { groupDeletes.push(args); return { deleted_memory_id: args[2], persona_id: args[1] }; },
    },
    '@/api/memories': Object.fromEntries(['getSessionMemories','createSessionMemory','updateSessionMemory','deleteSessionMemory'].map(name => [name, (...args) => { singleCalls.push(args); }])),
  }, {
    showToast: () => {},
    showLoading: () => {},
    hideLoading: () => {},
    showModal: ({ success }) => success && success({ confirm: true }),
  });
  f.state.memories.value = ["2026-12-21T09:30", "2026-12-21T08:00", null, "2026-12-21"].map(
    (created_at, id) => ({ id, created_at })
  );
  assert.deepEqual(Array.from(f.state.timeline.value, row => row.heading),
    ["2026 年 12 月 21 日", "", "日期未记录", "2026 年 12 月 21 日"]);
  f.state.memories.value = [];
  assert.deepEqual(requests[0].args.slice(0,2), [42,1]);
  props.groupPersonaId = 2; await flush();
  requests[1].resolve({items:[{id:22,content:'member2',is_local:false,is_superseded:false},{id:23,content:'member2 local',is_local:true,is_superseded:false}],facets:{},has_more:false,offset:0}); await flush();
  requests[0].resolve({items:[{id:11,content:'member1 private',is_local:true,is_superseded:false}],facets:{},has_more:false,offset:0}); await flush();
  assert.equal(f.state.memories.value[0].id,22);
  // 继承记忆只读，不允许编辑或删除
  await f.state.saveInlineEdit(22); f.state.deleteMemory(22); await f.state.addMemory();
  assert.equal(groupEdits.length, 0); assert.equal(groupDeletes.length, 0);
  // 群内有效本地记忆可编辑和删除，并刷新列表；单聊接口不触发
  f.state.startInlineEdit(f.state.memories.value[1]);
  f.state.editingContent.value = '修正后的本地记忆';
  const savingEdit = f.state.saveInlineEdit(23);
  await flush();
  requests[2].resolve({items:[{id:23,content:'修正后的本地记忆',is_local:true,is_superseded:false}],facets:{},has_more:false,offset:0});
  await savingEdit;
  f.state.deleteMemory(23);
  await flush();
  requests[3].resolve({items:[],facets:{},has_more:false,offset:0}); await flush();
  assert.deepEqual(groupEdits, [[42, 2, 23, '修正后的本地记忆']]);
  assert.deepEqual(groupDeletes, [[42, 2, 23]]);
  assert.equal(singleCalls.length,0);
  props.isOpen = false; await flush(); f.scope.stop();
});

test('memory modal cancels inline edit on readOnly and ignores delayed delete confirmation after switch or lock', async () => {
  const requests = [], groupDeletes = [], pendingModals = [];
  const props = vue.reactive({ isOpen: true, sessionId: 42, groupPersonaId: 1, readOnly: false });
  const f = component('MemoryManagerModal', props, {
    '@/utils/memoryGraphView': createLoader()('utils/memoryGraphView.ts'),
    '@/api/groupSessions': {
      getGroupMemberMemories: (...args) => new Promise(resolve => requests.push({ args, resolve })),
      updateGroupMemberMemory: async () => ({}),
      deleteGroupMemberMemory: async (...args) => { groupDeletes.push(args); return { deleted_memory_id: args[2], persona_id: args[1] }; },
    },
    '@/api/memories': Object.fromEntries(['getSessionMemories','createSessionMemory','updateSessionMemory','deleteSessionMemory'].map(name => [name, async () => {}])),
  }, {
    showToast: () => {},
    showLoading: () => {},
    hideLoading: () => {},
    showModal: opts => { pendingModals.push(opts); },
  });
  requests[0].resolve({ items: [{ id: 101, content: 'local card', is_local: true, is_superseded: false }], facets: {}, has_more: false, offset: 0 });
  await flush();

  f.state.startInlineEdit(f.state.memories.value[0]);
  assert.equal(f.state.editingId.value, 101);
  props.readOnly = true;
  await flush();
  assert.equal(f.state.editingId.value, null);

  props.readOnly = false;
  await flush();
  f.state.deleteMemory(101);
  props.readOnly = true;
  await flush();
  await pendingModals[0].success({ confirm: true });
  assert.equal(groupDeletes.length, 0);

  props.readOnly = false;
  await flush();
  f.state.deleteMemory(101);
  props.groupPersonaId = 2;
  await flush();
  requests[1].resolve({ items: [], facets: {}, has_more: false, offset: 0 });
  await flush();
  await pendingModals[1].success({ confirm: true });
  assert.equal(groupDeletes.length, 0);
  f.scope.stop();
});

test('shared drawer opens the selected group profile and ignores callbacks from an older member', async () => {
  const navigations = [], toasts = [];
  const member = id => ({ name: 'member-' + id, character: {id}, affection:18, mood:'平静', cognition:null });
  const props = vue.reactive({ isOpen:true, sessionId:42, profile:member(11) });
  const f = component('ChatDrawer', props, {
    '@/store/chatSettingsStore': {useChatSettingsStore: () => ({})},
    '@/api/config': {getBaseUrl: () => 'isolated'}, '@/api/characters': {getAvatarUrl: s => s},
  }, {getSystemInfoSync: () => ({platform:'test'}),navigateTo: value => navigations.push(value),showToast: value => toasts.push(value)});
  f.state.openCharacterProfile(); f.state.openCharacterProfile();
  assert.equal(navigations.length,1); assert.equal(navigations[0].url,'/pages/character/detail?id=11');
  props.profile = member(12); await flush(); f.state.openCharacterProfile();
  assert.equal(navigations[1].url,'/pages/character/detail?id=12');
  navigations[0].fail(); navigations[0].complete();
  assert.equal(toasts.length,0); assert.equal(f.state.isOpeningProfile.value,true);
  navigations[1].complete(); assert.equal(f.state.isOpeningProfile.value,false);
  f.scope.stop();
});

test('shared scroll shell measures viewport and emits normalized scroll metrics', () => {
  let measuredSelector = null;
  const f = component('ChatScrollShell', { scrollTop: 0, scrollIntoViewId: '', scrollWithAnimation: false }, {}, {
    createSelectorQuery: () => ({
      in() { return this; },
      select(selector) { measuredSelector = selector; return this; },
      boundingClientRect(cb) { cb({ height: 640 }); return this; },
      exec() {},
    }),
  });
  f.exposed.measureViewport();
  assert.equal(measuredSelector, '.chat-scroll-area');
  f.state.onScroll({ detail: { scrollTop: 120, scrollHeight: 1400 } });
  assert.deepEqual(JSON.parse(JSON.stringify(f.emitted)), [{ event: 'scroll-metrics', args: [{ scrollTop: 120, scrollHeight: 1400, viewportHeight: 640 }] }]);
  f.state.onScroll({ detail: {} });
  assert.equal(f.emitted.length, 1);
  f.scope.stop();
});

test('single chat and group detail share chatTheme.css, ChatScrollShell, ChatBubble, and ChatActionBar without removed shells or single-chat chat.css', () => {
  const singleCss = fs.readFileSync(path.join(sourceRoot, 'pages/chat/chat.css'), 'utf8');
  const singlePage = fs.readFileSync(path.join(sourceRoot, 'pages/chat/chat.vue'), 'utf8');
  const groupDetail = fs.readFileSync(path.join(sourceRoot, 'pages/group/detail.vue'), 'utf8');
  const groupRoundList = fs.readFileSync(path.join(sourceRoot, 'components/chat/GroupRoundList.vue'), 'utf8');
  const messageList = fs.readFileSync(path.join(sourceRoot, 'components/chat/ChatMessageList.vue'), 'utf8');
  const utterances = fs.readFileSync(path.join(sourceRoot, 'components/chat/GroupUtterances.vue'), 'utf8');
  assert.match(singleCss, /@import\s+["']\.\.\/\.\.\/components\/chat\/chatTheme\.css["']/);
  assert.match(groupDetail, /@import\s+["']\.\.\/\.\.\/components\/chat\/chatTheme\.css["']/);
  assert.doesNotMatch(groupDetail, /@import\s+["']\.\.\/chat\/chat\.css["']/);
  assert.doesNotMatch(groupDetail, /chatDrawer\.css/);
  assert.match(singlePage, /<SingleChatDrawer\b/);
  assert.match(singlePage, /<ChatPortraitStage\b/);
  assert.match(singlePage, /app-theme-/);
  assert.match(singlePage, /family-/);
  assert.doesNotMatch(singlePage, /class="story-ribbon"/);
  assert.match(groupDetail, /<GroupRoundList\b/);
  assert.match(groupDetail, /:immersive="isImmersive && !isSplitStage"/);
  assert.match(groupRoundList, /<ChatScrollShell\b/);
  assert.match(groupRoundList, /<ChatBubble\b/);
  assert.match(groupRoundList, /<ChatActionBar\b/);
  assert.match(groupRoundList, /<GroupUtterances\b/);
  assert.match(groupRoundList, /<GroupRoundWaiting\b/);
  assert.match(groupDetail, /<ChatPortraitStage\b/);
  assert.match(groupDetail, /app-theme-/);
  assert.match(groupDetail, /family-/);
  assert.match(groupDetail, /<GroupChatDrawer\b/);
  assert.match(groupDetail, /<GroupCandidateModal\b/);
  assert.match(utterances, /<ChatBubble\b/);
  assert.match(messageList, /<ChatScrollShell\b/);
  assert.doesNotMatch(groupDetail, /ChatTranscriptMessage|ChatEmptyState|GroupMemberStates/);
  assert.doesNotMatch(messageList, /ChatEmptyState/);
});

test('group candidate modal resolves selected status, candidate labels and preview portraits', () => {
  const f = component('GroupCandidateModal', {
    isOpen: true,
    group: { session_id: 1, title: '群聊', user_nickname: '旅人', shared_setting: null, created_at: '', updated_at: '', can_generate: true, members: [] },
    current: { group_revision: 1, latest: { round_id: 5, candidate_id: 22, candidate_revision: 1, confirmed: false }, active_operation: null, capabilities: { can_send: true, can_regenerate: true, can_select: true, can_discard: true } },
    candidateRoundId: 5,
    candidates: [{ candidate_id: 21, version: 1, revision: 1, status: 'awaiting_confirmation', checkpoint: 'done', protocol_version: 2, selected: false, finish_reason: 'wait_user', error_code: null, can_select: true, can_resume: false }],
    loadingCandidates: false,
    candidatesError: '',
    hasMoreCandidates: false,
    preview: {
      can_generate: true,
      round: { round_id: 5, round_index: 1, user_content: 'hello', selected_candidate_id: 22, confirmed: false, discarded_at: null, created_at: '' },
      candidate: { candidate_id: 21, version: 1, revision: 1, status: 'failed', checkpoint: 'role_generation', protocol_version: 2, selected: false, finish_reason: null, error_code: 'resource_paused', can_select: false, can_resume: true },
      current: { group_revision: 1, latest: null, active_operation: null, capabilities: { can_send: true, can_regenerate: true, can_select: true, can_discard: true } },
      utterances: [],
      state_preview: { candidate_id: 21, members: [{ persona_id: 1, affection_score: 10, current_mood: '开心', role_state: { scene: '', characters: {} }, portrait: { persona_id: 1, portrait_id: 9, image_path: 'p9.png' } }] },
    },
    loadingPreview: false,
    previewError: '',
    submitting: false,
    deleting: false,
    locked: false,
    canGenerate: true,
  }, {});
  assert.equal(f.state.isSelected(22), true);
  assert.equal(f.state.isSelected(21), false);
  assert.equal(f.state.activeCandidateId.value, 21);
  assert.equal(f.state.activeCandidate.value.candidate_id, 21);
  assert.equal(f.state.candidateStatus('failed', 'resource_paused'), '已暂停');
  assert.equal(f.state.candidateStatus('failed', 'timeout'), '未完成');
  assert.equal(f.state.candidateStatus('awaiting_confirmation', null), '完整结果');
  assert.deepEqual(JSON.parse(JSON.stringify(f.state.previewPortraits.value)), [{ persona_id: 1, portrait_id: 9, image_path: 'p9.png' }]);
  f.scope.stop();
});

test('shared drawer defaults to story tab, supports switching, and resets on reopen or session switch', async () => {
  const props = vue.reactive({ isOpen: true, sessionId: 10, backgroundMode: 'clean', profile: { name: '甲', character: { id: 1 }, affection: 20, mood: '平静', cognition: null } });
  const f = component('ChatDrawer', props, {
    '@/store/chatSettingsStore': { useChatSettingsStore: () => ({}) },
    '@/api/config': { getBaseUrl: () => 'isolated' },
    '@/api/characters': { getAvatarUrl: s => s },
  }, { getSystemInfoSync: () => ({ platform: 'test' }) });
  assert.equal(f.state.activeTab.value, 'story');
  assert.equal(f.state.showDebugTools.value, false);
  f.state.activeTab.value = 'settings';
  f.state.showDebugTools.value = true;
  props.sessionId = 11;
  await flush();
  assert.equal(f.state.activeTab.value, 'story');
  assert.equal(f.state.showDebugTools.value, false);
  f.state.activeTab.value = 'settings';
  props.isOpen = false;
  await flush();
  assert.equal(f.state.activeTab.value, 'story');
  f.scope.stop();
});

test('group utterances fold avatar and name only for consecutive utterances from the same speaker', () => {
  const groupDetailView = createLoader()('utils/groupDetailView.ts');
  const f = component('GroupUtterances', {
    utterances: [
      { item_id: 1, speaker_persona_id: 10, speaker_name: '甲', content: '一' },
      { item_id: 2, speaker_persona_id: 10, speaker_name: '甲', content: '二' },
      { item_id: 3, speaker_persona_id: 20, speaker_name: '乙', content: '三' },
      { item_id: 4, speaker_persona_id: 10, speaker_name: '甲', content: '四' },
    ],
    members: [
      { persona_id: 10, slot: 1, character: { avatar_path: 'a.png' } },
      { persona_id: 20, slot: 2, character: { avatar_path: 'b.png' } },
    ],
  }, {
    '@/api/characters': { getAvatarUrl: path => path },
    '@/utils/groupDetailView': groupDetailView,
  });
  assert.equal(f.state.shouldShowSpeaker(0), true);
  assert.equal(f.state.shouldShowSpeaker(1), false);
  assert.equal(f.state.shouldShowSpeaker(2), true);
  assert.equal(f.state.shouldShowSpeaker(3), true);
  assert.notEqual(f.state.speakerAccent(10).light, f.state.speakerAccent(20).light);
  f.scope.stop();
});

test('memory item card formats labels, source ranges, and propagates inline edits', () => {
  const realMemoryGraphView = createLoader()('utils/memoryGraphView.ts');
  const f = component('MemoryItemCard', {
    item: {
      id: 7,
      content: '喜欢下雨天散步',
      memory_type: 'Preference',
      importance_score: 0.8,
      is_local: true,
      source_start_message_id: 12,
      source_message_id: 15,
    },
    isEditing: true,
    editingContent: '原始内容',
    editable: true,
  }, {
    '@/utils/memoryGraphView': realMemoryGraphView,
  });
  assert.equal(f.state.getMemoryTypeLabel('Preference'), '偏好');
  assert.equal(f.state.getMemoryTypeLabel('unknown_type'), '其他');
  assert.equal(f.state.formatMemorySource({ source_start_message_id: 12, source_message_id: 15 }), '消息 #12–#15');
  assert.equal(f.state.formatMemorySource({ source_message_id: 15 }), '消息 #15');
  f.state.draftContent.value = '修改后的记忆';
  assert.deepEqual(JSON.parse(JSON.stringify(f.emitted)), [
    { event: 'update:editing-content', args: ['修改后的记忆'] },
  ]);
  f.scope.stop();
});

test('chat thought block tracks thinking state, previews last line, and clears interval on unmount', async () => {
  const realChatDisplay = createLoader()('utils/chatDisplay.ts');
  const props = vue.reactive({
    thought: '# 思路\n第一行\n- 最后一行推理',
    renderedThought: '<p>rendered</p>',
    isStreaming: true,
    hasReply: false,
  });
  const f = component('ChatThoughtBlock', props, {
    '@/utils/chatDisplay': realChatDisplay,
  });
  assert.equal(f.state.isThinking.value, true);
  assert.equal(f.state.thoughtPreview.value, '最后一行推理');
  assert.match(f.state.thoughtTitle.value, /^思考中/);
  assert.equal(f.state.isThoughtExpanded.value, false);
  f.state.isThoughtExpanded.value = true;
  assert.equal(f.state.isThoughtExpanded.value, true);
  props.hasReply = true;
  props.isStreaming = false;
  await flush();
  assert.equal(f.state.isThinking.value, false);
  assert.match(f.state.thoughtTitle.value, /^已思考/);
  f.scope.stop();
});

test('group detail view helpers compute waiting text, round actions, and tab switching consistently', () => {
  const view = createLoader()('utils/groupDetailView.ts');
  const round = {
    round_id: 7,
    round_index: 1,
    candidate_id: 11,
    status: 'failed',
    confirmed: false,
    error_code: 'resource_paused',
    user_content: 'hi',
    created_at: '',
    utterances: [{ item_id: 1, sequence: 1, speaker_persona_id: 2, speaker_name: '乙', content: 'old' }],
    pending_candidate: {
      candidate_id: 12,
      status: 'failed',
      error_code: 'resource_paused',
      utterances: [{ item_id: 2, sequence: 1, speaker_persona_id: 2, speaker_name: '乙', content: 'draft' }],
    },
  };
  const ctx = {
    current: { group_revision: 1, latest: { round_id: 7, candidate_id: 11, candidate_revision: 1, confirmed: false }, active_operation: null, capabilities: { can_send: true, can_regenerate: true, can_select: true, can_discard: true } },
    chronologicalRounds: [round],
    operationBusy: false,
    operationError: '',
    activeOperationKind: null,
    hasPersistedNewSendRound: false,
    activeSpeakerName: '乙',
    memberNames: '甲 · 乙',
    callCount: 2,
    submitting: false,
    deleting: false,
    loading: false,
    locked: false,
    canGenerate: true,
    loadingCandidates: false,
    canRegenerate: true,
    canDiscard: true,
  };
  assert.equal(view.resolveActiveRoundTab(round, {}, ctx), 'pending');
  assert.equal(view.resolveDisplayedUtterances(round, 'pending')[0].content, 'draft');
  assert.equal(view.resolveDisplayedUtterances(round, 'adopted')[0].content, 'old');
  assert.equal(view.buildGroupWaitingSubtitle(round, ctx), '乙 正在接话…');
  assert.equal(view.buildGroupContinuationCopy(1, null), '已有 1 条角色发言，下一位角色正在回应…');
  assert.deepEqual(
    JSON.parse(JSON.stringify(view.buildGroupRoundActions(round, ctx).map(item => item.key))),
    ['candidates', 'resume', 'regenerate', 'discard']
  );

  const members = [
    { persona_id: 1, slot: 1, character: { name: '甲', avatar_path: 'a.png' } },
    { persona_id: 2, slot: 2, character: { name: '乙', avatar_path: null } },
    { persona_id: 3, slot: 3, character: { name: '丙', avatar_path: 'c.png' } },
    { persona_id: 4, slot: 4, character: { name: '丁', avatar_path: 'd.png' } },
  ];
  assert.deepEqual(
    JSON.parse(JSON.stringify(view.buildGroupHeaderAvatars(members, p => `/thumb/${p}`))),
    [
      { name: '甲', avatarUrl: '/thumb/a.png' },
      { name: '乙', avatarUrl: '' },
      { name: '丙', avatarUrl: '/thumb/c.png' },
    ]
  );
  assert.notEqual(view.resolveGroupSpeakerAccent(1, members).light, view.resolveGroupSpeakerAccent(2, members).light);
});

test('buildGroupStageMembers resolves focus priority, portrait fallback, mood, and speaker flags', () => {
  const view = createLoader()('utils/groupDetailView.ts');
  assert.deepEqual(
    JSON.parse(JSON.stringify(view.buildGroupStageMembers({
      members: [],
      portraitLayers: [],
      adoptedStates: null,
      focusedPersonaId: null,
      activeSpeakerPersonaId: null,
      lastSpeakerPersonaId: null,
      failedUrls: [],
      resolveUrl: p => `/img/${p}`,
    }))),
    []
  );

  const members = [
    { persona_id: 1, slot: 1, character: { name: '甲', avatar_path: 'a.png' }, state: { current_mood: '平静' } },
    { persona_id: 2, slot: 2, character: { name: '乙', avatar_path: 'b.png' }, state: { current_mood: '微醺' } },
    { persona_id: 3, slot: 3, character: { name: '丙', avatar_path: 'c.png' }, state: { current_mood: '警惕' } },
    { persona_id: 4, slot: 4, character: { name: '丁', avatar_path: 'd.png' }, state: { current_mood: '微笑' } },
  ];

  // Focus priority: focusedPersonaId > activeSpeakerPersonaId > lastSpeakerPersonaId > members[0]
  // When > 3 members and active is outside first 3, includes [0, 1, active]
  const pinnedStage = JSON.parse(JSON.stringify(view.buildGroupStageMembers({
    members,
    portraitLayers: [
      [{ persona_id: 4, image_path: 'd-portrait.png' }],
      [{ persona_id: 1, image_path: 'a-portrait.png' }],
    ],
    adoptedStates: [{ persona_id: 4, current_mood: '惊喜' }],
    focusedPersonaId: 4,
    activeSpeakerPersonaId: 2,
    lastSpeakerPersonaId: 1,
    failedUrls: ['/img/d-portrait.png'],
    resolveUrl: p => `/img/${p}`,
  })));
  assert.deepEqual(pinnedStage.map(item => item.personaId), [1, 2, 4]);
  assert.equal(pinnedStage[0].imageUrl, '/img/a-portrait.png');
  assert.equal(pinnedStage[1].isSpeaking, true);
  assert.equal(pinnedStage[1].isActive, false);
  // Failed portrait falls back to avatar
  assert.equal(pinnedStage[2].imageUrl, '/img/d.png');
  assert.equal(pinnedStage[2].mood, '惊喜');
  assert.equal(pinnedStage[2].isActive, true);
  assert.equal(pinnedStage[2].isPinned, true);

  // Without manual focus, activeSpeakerPersonaId takes active spotlight; falls back to lastSpeakerPersonaId when idle
  const speakingStage = JSON.parse(JSON.stringify(view.buildGroupStageMembers({
    members: members.slice(0, 3),
    portraitLayers: [],
    adoptedStates: null,
    focusedPersonaId: null,
    activeSpeakerPersonaId: 2,
    lastSpeakerPersonaId: 3,
    failedUrls: [],
    resolveUrl: p => `/img/${p}`,
  })));
  assert.equal(speakingStage[1].isActive, true);
  assert.equal(speakingStage[1].isSpeaking, true);
  assert.equal(speakingStage[1].isPinned, false);

  const idleLastSpeakerStage = JSON.parse(JSON.stringify(view.buildGroupStageMembers({
    members: members.slice(0, 3),
    portraitLayers: [],
    adoptedStates: null,
    focusedPersonaId: null,
    activeSpeakerPersonaId: null,
    lastSpeakerPersonaId: 3,
    failedUrls: [],
    resolveUrl: p => `/img/${p}`,
  })));
  assert.equal(idleLastSpeakerStage[2].isActive, true);
  assert.equal(idleLastSpeakerStage[2].isSpeaking, false);

  // Relay helpers: mergeGroupRoundUtterances, resolveRoundLiveUtterance, buildGroupRelayCopy
  assert.equal(view.buildGroupRelayCopy(1, null, 'director'), '正在倾听下文，准备下一位回应…');
  assert.equal(view.buildGroupRelayCopy(1, null, 'finishing'), '本轮对话即将收尾…');
  assert.equal(view.buildGroupRelayCopy(1, '乙', 'speaking'), '乙 正在接话…');

  const merged = view.mergeGroupRoundUtterances(
    [{ item_id: 1, sequence: 1, speaker_persona_id: 10, speaker_name: '甲', content: 'A', created_at: '' }],
    [
      { item_id: 1, sequence: 1, speaker_persona_id: 10, speaker_name: '甲', content: 'A', created_at: '' },
      { item_id: 2, sequence: 2, speaker_persona_id: 20, speaker_name: '乙', content: 'B', created_at: '' },
    ]
  );
  assert.deepEqual(JSON.parse(JSON.stringify(merged.map(u => u.sequence))), [1, 2]);
  assert.equal(
    view.resolveRoundLiveUtterance(
      { round_id: 7, candidate_id: 11 },
      'adopted',
      { round_id: 7, candidate_id: 11, sequence: 2, speaker_persona_id: 20, speaker_name: '乙', content: '已保存', reasoning: '' },
      merged
    ),
    null
  );
  const activeLive = { round_id: 7, candidate_id: 11, sequence: 3, speaker_persona_id: 10, speaker_name: '甲', content: '新发言', reasoning: '' };
  assert.equal(view.resolveRoundLiveUtterance({ round_id: 7, candidate_id: 11 }, 'adopted', activeLive, merged), activeLive);

  // During regenerate on pending tab, activeCandidateId takes precedence even when pending_candidate is null or stale
  const regenLive = { round_id: 7, candidate_id: 15, sequence: 1, speaker_persona_id: 20, speaker_name: '乙', content: '重生成中', reasoning: '' };
  assert.equal(
    view.resolveTargetRoundCandidateId({ candidate_id: 11, pending_candidate: { candidate_id: 12 } }, 'pending', 15),
    15
  );
  assert.equal(
    view.resolveRoundLiveUtterance({ round_id: 7, candidate_id: 11, pending_candidate: { candidate_id: 12 } }, 'pending', regenLive, [], 15),
    regenLive
  );

  // GroupUtterances folding check with liveUtterance
  const liveFold = component('GroupUtterances', {
    utterances: [
      { item_id: 1, sequence: 1, speaker_persona_id: 10, speaker_name: '甲', content: '一', created_at: '' },
    ],
    members: [
      { persona_id: 10, slot: 1, character: { avatar_path: 'a.png' } },
      { persona_id: 20, slot: 2, character: { avatar_path: 'b.png' } },
    ],
    liveUtterance: { round_id: 1, candidate_id: 2, sequence: 2, speaker_persona_id: 20, speaker_name: '乙', content: '接话', reasoning: '' },
  }, {
    '@/api/characters': { getAvatarUrl: path => path },
    '@/utils/groupDetailView': view,
  });
  assert.equal(liveFold.state.shouldShowLiveSpeaker.value, true);
  liveFold.scope.stop();
});

test('single story graph filters pairs, resets on entity jumps and discards stale refreshes', async () => {
  const pending = [];
  const props = vue.reactive({ sessionId: 7, refreshToken: 0, jump: null });
  const f = component('MemoryGraphPanel', props, {
    '@/utils/memoryGraphView': createLoader()('utils/memoryGraphView.ts'),
    '@/api/memories': { getSessionKnowledgeGraph: () => new Promise(resolve => pending.push(resolve)) },
  });
  const graph = {
    session_id: 7, default_focus_key: 'a', evidence_memories: [],
    entities: ['a', 'b', 'c'].map(key => ({ key, name: key, degree: 2 })),
    relations: ['b', 'c'].map((key, i) => ({
      id: i, source_key: 'a', target_key: key, memory_ids: [i], importance: 0.8,
      temporal_status: i ? 'current' : 'historical',
    })),
  };
  pending.shift()(graph);
  await flush();
  const s = f.state;
  s.showProfile(graph.entities[1]);
  assert.equal(s.records.value.length, 1);
  s.changePeriod({ detail: { value: '1' } });
  assert.equal(s.periodIndex.value, 1);
  await flush();
  assert.equal(s.records.value.length, 0);
  props.jump = { key: 'b', sequence: 1 };
  await flush();
  assert.equal(s.focusKey.value, 'b');
  assert.equal(s.pair.value, null);
  assert.equal(s.period.value, 'all');
  props.refreshToken++;
  await flush();
  props.sessionId = 8;
  await flush();
  pending[1]({ ...graph, session_id: 8 });
  pending[0](graph);
  await flush();
  assert.equal(s.graph.value.session_id, 8);
  assert.deepEqual(f.emitted.map(e => e.args[0].session_id), [7, 8]);
  f.scope.stop();
});

test('memory reader navigates original cards without accepting late results after switching stories', async () => {
  const pending = [];
  const props = vue.reactive({ sessionId: 7, memoryId: 15, graph: null });
  const f = component('MemoryDetailPanel', props, {
    '@/utils/memoryGraphView': createLoader()('utils/memoryGraphView.ts'),
    '@/api/memories': { getMemoryDetail: (session_id, id) => new Promise(resolve =>
      pending.push(() => resolve({ session_id, memory: { id } }))) },
  });
  pending.shift()();
  await flush();
  f.state.openOrigin(12);
  pending.shift()();
  await flush();
  assert.equal(f.state.detail.value.memory.id, 12);
  f.state.back();
  props.sessionId = 8;
  props.memoryId = 22;
  await flush();
  pending[1]();
  pending[0]();
  await flush();
  assert.equal(f.state.detail.value.memory.id, 22);
  f.state.back();
  assert.equal(f.emitted[0].event, 'close');
  f.scope.stop();
});
