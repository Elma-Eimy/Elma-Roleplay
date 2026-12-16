import { request, USE_MOCK } from "./config";
import { getMockTokenUsageDashboard } from "./mock/dashboard";
import type {
  TokenUsageDashboardResponse,
  TokenUsageQueryParams,
} from "../types/dashboard";

export async function getTokenUsageDashboard(
  params: TokenUsageQueryParams = {},
): Promise<TokenUsageDashboardResponse> {
  const days = params.days ?? 30;
  const tzOffsetMinutes =
    params.tzOffsetMinutes ?? -new Date().getTimezoneOffset();

  if (USE_MOCK) {
    return getMockTokenUsageDashboard({
      days,
      tzOffsetMinutes,
      taskType: params.taskType ?? null,
      model: params.model ?? null,
    });
  }

  const queryParts: string[] = [
    `days=${encodeURIComponent(String(days))}`,
    `tz_offset_minutes=${encodeURIComponent(String(tzOffsetMinutes))}`,
  ];
  if (params.taskType) {
    queryParts.push(`task_type=${encodeURIComponent(params.taskType)}`);
  }
  if (params.model) {
    queryParts.push(`model=${encodeURIComponent(params.model)}`);
  }

  return request<TokenUsageDashboardResponse>(
    `/utils/dashboard/token-usage?${queryParts.join("&")}`,
  );
}
