import type { Message } from "./messages";

export interface MemoryChunk {
  indexed?: boolean;
  id: number;
  content: string;
  memory_type: string;
  importance_score: number;
  is_local: boolean;
  created_at: string | null;
  origin_session_id?: number | null;
  source_start_message_id?: number | null;
  source_message_id?: number | null;
  supersedes_id?: number | null;
  is_superseded?: boolean;
  consolidation_id?: number | null;
}

export interface MemoryDetail {
  session_id: number;
  memory: MemoryChunk;
  origins: MemoryChunk[];
  source_status: "verified" | "unavailable" | "invalid";
  messages: Array<Pick<Message, "id" | "role" | "content">>;
}

export type MemoryScope = "all" | "local" | "inherited";

export type MemoryStatus = "active" | "superseded" | "all";

export interface MemoryStats {
  effective_total: number;
  local_active: number;
  inherited_active: number;
  superseded: number;
}

export interface GetSessionMemoriesParams {
  q?: string;
  scope?: MemoryScope;
  status?: MemoryStatus;
  limit?: number;
  offset?: number;
}

export interface GetSessionMemoriesResponse {
  items: MemoryChunk[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  facets: MemoryStats;
}

export interface CharacterMemoryOverviewSession {
  session_id: number;
  title: string;
  parent_session_id: number | null;
  created_at: string;
  updated_at: string;
  last_message: Pick<Message, "content" | "created_at"> | null;
  memory_stats: MemoryStats;
}

export interface CharacterMemoryOverviewResponse {
  character_id: number;
  story_count: number;
  recent_session_id: number | null;
  sessions: CharacterMemoryOverviewSession[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface MemoryProcessingStatus {
  session_id: number;
  status: "completed" | "pending" | "retrying" | "failed";
  pending_count: number;
  processing_count: number;
  error_codes: string[];
  last_completed_at: string | null;
}

export interface TriggerSummaryResponse extends MemoryProcessingStatus {
  message: string;
  /** 保留兼容；异步入队入口固定为 0，处理结果看 status 和记忆列表。 */
  extracted_count: number;
}

export interface MemoryCreateResponse {
  message: string;
  memory: MemoryChunk;
}

export interface MemoryUpdateResponse {
  message: string;
  memory: {
    id: number;
    content: string;
    importance_score: number;
    source_start_message_id?: number | null;
    source_message_id?: number | null;
    supersedes_id?: number | null;
  };
}

export interface MemoryDeleteResponse {
  message: string;
  memory_id: number;
}

export interface ConsolidationSource {
  id: number;
  content: string;
  memory_type: string;
  temporal_status?: "unknown" | "current" | "historical" | "planned";
  temporal_note?: string | null;
  importance_score: number;
  source_start_message_id: number | null;
  source_message_id: number | null;
}

export interface MemoryConsolidation {
  id: number;
  status: "preview" | "applied" | "undone";
  created_at: string | null;
  sources: ConsolidationSource[];
  review_revision?: number;
  scan_mode?: ConsolidationScanMode;
  scan_status?: ConsolidationScanStatus;
  model_checked?: boolean;
  recorded_count?: number;
  groups: { id: number; kind: "duplicate" | "event"; source_ids: number[]; content: string; reason: string;
    original_content?: string; ignored?: boolean; ignore_reason?: string; conflict?: string | null }[];
  selected_group_ids: number[];
  results: { id: number; content: string }[];
  scanned_count: number;
  remaining_count: number;
  has_more: boolean;
  next_after_id: number;
}

export interface ConsolidationReviewInput {
  expected_revision: number;
  content?: string;
  ignored: boolean;
  ignore_reason: string;
}

export interface MemoryConsolidationHistory {
  items: MemoryConsolidation[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
  scan_status?: ConsolidationScanStatus;
}

export type ConsolidationScanMode = "full" | "incremental";

export interface ConsolidationScanStatus {
  eligible_count: number;
  checked_count: number;
  pending_count: number;
}

export interface KnowledgeGraphStats {
  entity_count: number;
  relation_count: number;
  local_entity_count: number;
  inherited_entity_count: number;
}

export interface KnowledgeGraphEntity {
  key: string;
  id: number;
  /** 旧服务仅有版本 id 和当前名称 key。 */
  entity_id?: number;
  merged_entity_ids?: number[];
  name: string;
  aliases: string[];
  entity_type: string;
  description: string;
  is_local: boolean;
  degree: number;
  memory_ids: number[];
}

export interface KnowledgeGraphRelation {
  id: number;
  source_key: string;
  source_name: string;
  target_key: string;
  target_name: string;
  relation_type: string;
  relation_label?: string;
  description: string;
  importance: number;
  temporal_status: "unknown" | "current" | "historical" | "planned" | string;
  temporal_note: string | null;
  is_local: boolean;
  memory_ids: number[];
}

export interface KnowledgeGraphEvidenceMemory {
  id: number;
  content: string;
  memory_type: string;
  importance_score: number;
  is_local: boolean;
  created_at: string | null;
}

export interface SessionKnowledgeGraphResponse {
  session_id: number;
  default_focus_key: string | null;
  stats: KnowledgeGraphStats;
  entities: KnowledgeGraphEntity[];
  relations: KnowledgeGraphRelation[];
  evidence_memories: KnowledgeGraphEvidenceMemory[];
}
