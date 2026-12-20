import { request, USE_MOCK } from "./config";
import { getMockTokenUsageDashboard } from "./mock/dashboard";
import type {
  TokenUsageDashboardResponse,
  TokenUsageQueryParams,
} from "../types/dashboard";

export async function getTokenUsageDashboard(
  params: TokenUsageQueryParams = {},
): Promise<TokenUsageDashboardResponse> {
  const days = params.days ?? 15;
  const tzOffsetMinutes =
    params.tzOffsetMinutes ?? -new Date().getTimezoneOffset();
  const endDate =
    days > 0 && params.endDate && params.endDate.trim()
      ? params.endDate.trim()
      : null;

  if (USE_MOCK) {
    return getMockTokenUsageDashboard({
      days,
      endDate,
      tzOffsetMinutes,
      taskType: params.taskType ?? null,
      model: params.model ?? null,
    });
  }

  const queryParts: string[] = [
    `days=${encodeURIComponent(String(days))}`,
    `tz_offset_minutes=${encodeURIComponent(String(tzOffsetMinutes))}`,
  ];
  if (endDate) {
    queryParts.push(`end_date=${encodeURIComponent(endDate)}`);
  }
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
