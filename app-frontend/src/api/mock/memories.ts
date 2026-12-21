import type {
  MemoryChunk,
  MemoryStats,
  GetSessionMemoriesParams,
  GetSessionMemoriesResponse,
  CharacterMemoryOverviewResponse,
  TriggerSummaryResponse,
  MemoryProcessingStatus,
  MemoryCreateResponse,
  MemoryUpdateResponse,
  MemoryDeleteResponse,
  SessionKnowledgeGraphResponse,
  MemoryDetail,
} from "../../types/memories";
import { getMockDB, setMockDB } from "../config";
import { getSessions } from "./sessions";

export async function getMemoryProcessingStatus(sessionId: number): Promise<MemoryProcessingStatus> {
  return { session_id: sessionId, status: "completed", pending_count: 0, processing_count: 0,
    error_codes: [], last_completed_at: null };
}

export async function triggerSummary(
  sessionId: number
): Promise<TriggerSummaryResponse> {
  return {
    message: "离线模式不执行记忆提纯 (Mock)",
    session_id: sessionId,
    extracted_count: 0,
    status: "completed",
    pending_count: 0,
    processing_count: 0,
    last_completed_at: null,
    error_codes: [],
  };
}

export async function getSessionMemories(
  sessionId: number,
  params: GetSessionMemoriesParams = {}
): Promise<GetSessionMemoriesResponse> {
  const {
    q = "",
    scope = "all",
    status = "active",
    limit = 20,
    offset = 0,
  } = params;

  const db = getMockDB();
  const memoriesBySession = db.memories ?? (db.memories = {});
  const sessionById = new Map(
    (db.sessions || []).map((session) => [session.id, session])
  );
  const lineageSessionIds: number[] = [];
  const boundaries = new Map<number, number | null>();
  const visited = new Set<number>();
  let currentSessionId: number | null = sessionId;
  while (currentSessionId !== null && !visited.has(currentSessionId)) {
    visited.add(currentSessionId);
    lineageSessionIds.push(currentSessionId);
    const session = sessionById.get(currentSessionId);
    currentSessionId = session?.parent_session_id ?? null;
    if (currentSessionId !== null) boundaries.set(currentSessionId, session?.fork_message_id ?? null);
  }

  let list: MemoryChunk[] = lineageSessionIds.flatMap((visibleSessionId) =>
    (memoriesBySession[visibleSessionId] || []).filter(memory => {
      const boundary = boundaries.get(visibleSessionId);
      return visibleSessionId === sessionId || memory.source_message_id == null ||
        (boundary != null && memory.source_message_id <= boundary);
    }).map((memory: MemoryChunk) => ({
      ...memory,
      is_local: visibleSessionId === sessionId,
    }))
  );
  const supersededIds = new Set<number>(
    list
      .map((memory) => memory.supersedes_id)
      .filter((id): id is number => typeof id === "number")
  );
  list = list.map((memory) => ({
    ...memory,
    is_superseded: supersededIds.has(memory.id),
  }));

  if (q && q.trim()) {
    const term = q.trim().toLowerCase();
    list = list.filter((memory) => memory.content.toLowerCase().includes(term));
  }

  const activeList = list.filter((memory) => !memory.is_superseded);
  const facets: MemoryStats = {
    effective_total: activeList.length,
    local_active: activeList.filter((memory) => memory.is_local).length,
    inherited_active: activeList.filter((memory) => !memory.is_local).length,
    superseded: list.filter((memory) => memory.is_superseded).length,
  };

  if (scope === "local") {
    list = list.filter((memory) => memory.is_local);
  } else if (scope === "inherited") {
    list = list.filter((memory) => !memory.is_local);
  }
  if (status === "active") {
    list = list.filter((memory) => !memory.is_superseded);
  } else if (status === "superseded") {
    list = list.filter((memory) => memory.is_superseded);
  }

  list.sort((a, b) => {
    const timeDiff =
      new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime();
    return timeDiff || b.id - a.id;
  });
  const items = list.slice(offset, offset + limit);
  return {
    items,
    total: list.length,
    limit,
    offset,
    has_more: offset + items.length < list.length,
    facets,
  };
}

export async function getCharacterMemoryOverview(
  characterId: number,
  limit = 50,
  offset = 0
): Promise<CharacterMemoryOverviewResponse> {
  const page = await getSessions(characterId, limit, offset, true);
  const sessions = await Promise.all(
    page.sessions.map(async (session) => {
      const memories = await getSessionMemories(session.id, {
        scope: "all",
        status: "active",
        limit: 1,
        offset: 0,
      });
      return {
        session_id: session.id,
        title: session.title,
        parent_session_id: session.parent_session_id,
        created_at: session.created_at,
        updated_at: session.updated_at,
        last_message: session.last_message,
        memory_stats: memories.facets,
      };
    })
  );
  return {
    character_id: characterId,
    story_count: page.total,
    recent_session_id: sessions[0]?.session_id ?? null,
    sessions,
    total: page.total,
    limit,
    offset,
    has_more: page.has_more,
  };
}

export async function createSessionMemory(
  sessionId: number,
  content: string,
  importanceScore: number = 0.8
): Promise<MemoryCreateResponse> {
  const db = getMockDB();
  if (!db.memories) {
    db.memories = {};
  }
  if (!db.memories[sessionId]) {
    db.memories[sessionId] = [];
  }
  const newMemory: MemoryChunk = {
    id: Date.now(),
    content,
    memory_type: "fact",
    importance_score: importanceScore,
    is_local: true,
    created_at: new Date().toISOString(),
    origin_session_id: sessionId,
  };
  db.memories[sessionId].unshift(newMemory);
  setMockDB(db);
  return {
    message: "Memory added successfully (Mock)",
    memory: newMemory,
  };
}

export async function updateSessionMemory(
  sessionId: number,
  memoryId: number,
  content: string,
  importanceScore: number
): Promise<MemoryUpdateResponse> {
  const db = getMockDB();
  if (!db.memories) {
    db.memories = {};
  }
  const list = db.memories[sessionId] || [];
  const item = list.find((m) => m.id === memoryId);
  if (item) {
    item.content = content;
    item.importance_score = importanceScore;
    setMockDB(db);
  }
  return {
    message: "Memory updated successfully (Mock)",
    memory: {
      id: memoryId,
      content,
      importance_score: importanceScore,
    },
  };
}

export async function deleteSessionMemory(
  sessionId: number,
  memoryId: number
): Promise<MemoryDeleteResponse> {
  const db = getMockDB();
  if (!db.memories) {
    db.memories = {};
  }
  const list = db.memories[sessionId] || [];
  const idx = list.findIndex((m) => m.id === memoryId);
  if (idx !== -1) {
    list.splice(idx, 1);
    setMockDB(db);
  }
  return {
    message: "Memory deleted successfully (Mock)",
    memory_id: memoryId,
  };
}

export async function getSessionKnowledgeGraph(
  sessionId: number
): Promise<SessionKnowledgeGraphResponse> {
  const page = await getSessionMemories(sessionId, {
    scope: "all",
    status: "active",
    limit: 6,
    offset: 0,
  });
  if (!page.items.length) {
    return {
      session_id: sessionId,
      default_focus_key: null,
      stats: {
        entity_count: 0,
        relation_count: 0,
        local_entity_count: 0,
        inherited_entity_count: 0,
      },
      entities: [],
      relations: [],
      evidence_memories: [],
    };
  }

  const evidenceMemories = page.items.map((item) => ({
    id: item.id,
    content: item.content,
    memory_type: item.memory_type,
    importance_score: item.importance_score,
    is_local: item.is_local,
    created_at: item.created_at,
  }));
  const firstId = evidenceMemories[0].id;
  const secondId = evidenceMemories[1]?.id ?? firstId;
  const thirdId = evidenceMemories[2]?.id ?? firstId;
  const db = getMockDB();
  const session = (db.sessions || []).find((item) => item.id === sessionId);
  const character = session
    ? (db.characters || []).find((item) => item.id === session.character_id)
    : undefined;
  const leadName = character?.name || "角色";
  const leadKey = leadName.trim().toLowerCase();

  const entities = [
    {
      key: leadKey,
      id: 1,
      name: leadName,
      aliases: ["搭档"],
      entity_type: "person",
      description: "当前故事线的主角（离线示例图谱）",
      is_local: true,
      degree: 4,
      memory_ids: [firstId, secondId],
    },
    {
      key: "用户",
      id: 2,
      name: "用户",
      aliases: ["旅人"],
      entity_type: "user",
      description: "与角色同行并共同推进故事的你",
      is_local: true,
      degree: 2,
      memory_ids: [firstId],
    },
    {
      key: "旧城书店",
      id: 3,
      name: "旧城书店",
      aliases: ["街角书肆"],
      entity_type: "location",
      description: "雨天常去避雨与翻书的安静角落",
      is_local: true,
      degree: 2,
      memory_ids: [secondId],
    },
    {
      key: "樱花书签",
      id: 4,
      name: "樱花书签",
      aliases: ["压花签"],
      entity_type: "object",
      description: "夹在旧诗集里的信物",
      is_local: false,
      degree: 1,
      memory_ids: [thirdId],
    },
    {
      key: "雨夜长谈",
      id: 5,
      name: "雨夜长谈",
      aliases: [],
      entity_type: "event",
      description: "彼此坦露心事的一次晚间对话",
      is_local: true,
      degree: 1,
      memory_ids: [firstId, thirdId],
    },
  ];
  const relations = [
    {
      id: 1,
      source_key: leadKey,
      source_name: leadName,
      target_key: "用户",
      target_name: "用户",
      relation_type: "trusts",
      relation_label: "信任",
      description: `${leadName}愿意把重要想法分享给你。`,
      importance: 0.9,
      temporal_status: "current",
      temporal_note: null,
      is_local: true,
      memory_ids: [firstId],
    },
    {
      id: 2,
      source_key: leadKey,
      source_name: leadName,
      target_key: "旧城书店",
      target_name: "旧城书店",
      relation_type: "frequents",
      relation_label: "常去",
      description: `${leadName}习惯在午后或雨天去旧城书店坐一会儿。`,
      importance: 0.78,
      temporal_status: "current",
      temporal_note: null,
      is_local: true,
      memory_ids: [secondId],
    },
    {
      id: 3,
      source_key: leadKey,
      source_name: leadName,
      target_key: "樱花书签",
      target_name: "樱花书签",
      relation_type: "cherishes",
      relation_label: "珍藏",
      description: "一直妥善收在随身带的小册子里。",
      importance: 0.82,
      temporal_status: "historical",
      temporal_note: "早期相遇",
      is_local: false,
      memory_ids: [thirdId],
    },
    {
      id: 4,
      source_key: leadKey,
      source_name: leadName,
      target_key: "雨夜长谈",
      target_name: "雨夜长谈",
      relation_type: "experienced",
      relation_label: "经历",
      description: "在那次长谈后拉近了距离。",
      importance: 0.74,
      temporal_status: "unknown",
      temporal_note: null,
      is_local: true,
      memory_ids: [firstId, thirdId],
    },
    {
      id: 5,
      source_key: "用户",
      source_name: "用户",
      target_key: "旧城书店",
      target_name: "旧城书店",
      relation_type: "promised_revisit",
      relation_label: "约定重访",
      description: "约定下次晴天一起再去旧城书店。",
      importance: 0.68,
      temporal_status: "planned",
      temporal_note: "下次见面",
      is_local: true,
      memory_ids: [secondId],
    },
  ];
  const localEntityCount = entities.filter((item) => item.is_local).length;
  return {
    session_id: sessionId,
    default_focus_key: leadKey,
    stats: {
      entity_count: entities.length,
      relation_count: relations.length,
      local_entity_count: localEntityCount,
      inherited_entity_count: entities.length - localEntityCount,
    },
    entities: entities.map(entity => ({ ...entity, entity_id: entity.id, merged_entity_ids: [] })),
    relations,
    evidence_memories: evidenceMemories,
  };
}


export async function getMemoryDetail(sessionId: number, memoryId: number): Promise<MemoryDetail> {
  const { items } = await getSessionMemories(sessionId, { status: "all", limit: Number.MAX_SAFE_INTEGER });
  const memory = items.find(item => item.id === memoryId);
  if (!memory) throw new Error("记忆不存在");
  // Mock 没有消息指纹，不用连续区间猜测来源。
  return {
    session_id: sessionId, memory, source_status: "unavailable", messages: [],
    origins: items.filter(item => item.id === memory.supersedes_id),
  };
}
