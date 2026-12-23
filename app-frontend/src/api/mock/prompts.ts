import type { CompiledPromptResponse } from "../../types/prompts";

export async function getCompiledPrompt(
  sessionId: number
): Promise<CompiledPromptResponse> {
  const messages = [
    { role: "system", content: "【核心扮演指令】你是旧城书店的店主。" },
    { role: "user", content: "今天书店开门吗？" },
    { role: "system", content: "【重要：输出格式要求】请依次输出 reply、status、state_update。" }
  ];
  const sources = ["character", "current_user_message", "output_format"].map((section, message_index) => {
    const characters = Array.from(messages[message_index].content).length;
    return { section, message_index, offset: 0, characters, estimated_tokens: Math.ceil(characters * 0.8),
      lower_bound: Math.ceil(characters / 2), upper_bound: Math.ceil(characters * 1.5) };
  });
  const sections = Object.fromEntries(sources.map(({section, message_index, offset, ...detail}) => [section, detail]));
  const total = (key: "characters" | "estimated_tokens" | "lower_bound" | "upper_bound") =>
    sources.reduce((sum, part) => sum + part[key], 0);
  return { messages, token_estimate: {
    method: "mock", is_exact: false, sources, sections,
    characters: total("characters"), estimated_tokens: total("estimated_tokens"),
    lower_bound: total("lower_bound"), upper_bound: total("upper_bound")
  } };
}
