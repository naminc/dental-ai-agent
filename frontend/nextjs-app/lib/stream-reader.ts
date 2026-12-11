import type { Source } from "@/lib/chat-types";

// Type Definitions
export interface StreamCallbacks {
  onToken: (accumulated: string) => void;
  onDone: (sources: Source[], rewrittenQuery: string) => void;
  onError?: (message: string) => void;
}

/**
 * Đọc SSE stream từ chat API và gọi callback tương ứng.
 * - onToken: gọi mỗi khi nhận được text chunk, truyền vào chuỗi đã tích lũy
 * - onDone: gọi khi stream kết thúc, truyền vào sources + rewrittenQuery
 */
export async function readChatStream(
  response: Response,
  { onToken, onDone, onError }: StreamCallbacks,
): Promise<void> {
  const reader = response.body?.getReader();
  if (!reader) throw new Error("Không nhận được luồng trả lời từ máy chủ");

  const decoder = new TextDecoder();
  let accumulated = "";
  let buffer = "";
  let completed = false;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const dataStr = line.slice(6).trim();
      if (!dataStr) continue;

      let data;
      try {
        data = JSON.parse(dataStr);
      } catch (e) {
        console.error("Lỗi parse JSON chunk:", e, dataStr);
        continue;
      }

      if (data.error) {
        onError?.(data.error);
        throw new Error(data.error);
      } else if (data.token) {
        accumulated += data.token;
        onToken(accumulated);
      } else if (data.done) {
        completed = true;
        onDone(data.sources ?? [], data.rewritten_query ?? "");
      }
    }
  }
  if (!completed) throw new Error("Luồng trả lời đã kết thúc trước khi hoàn tất");
}
