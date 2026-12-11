import { APP_CONFIG } from "@/lib/constants";
import type { ChatSession, Message } from "@/lib/chat-types";

const baseUrl = APP_CONFIG.API_URL;
const authHeaders = (token: string) => ({ Authorization: `Bearer ${token}` });

export function listChatSessions(token: string): Promise<Response> {
  return fetch(`${baseUrl}/chat/sessions`, { headers: authHeaders(token) });
}

export function listChatMessages(token: string, sessionId: string): Promise<Response> {
  return fetch(`${baseUrl}/chat/sessions/${sessionId}/messages`, {
    headers: authHeaders(token),
  });
}

export function deleteChatSession(token: string, sessionId: string): Promise<Response> {
  return fetch(`${baseUrl}/chat/sessions/${sessionId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}

export function clearChatSessions(token: string): Promise<Response> {
  return fetch(`${baseUrl}/chat/sessions`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}

export function sendChatMessage(
  token: string,
  sessionId: ChatSession["id"],
  question: string,
  history: Message[],
): Promise<Response> {
  return fetch(`${baseUrl}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify({
      session_id: sessionId,
      user_question: question,
      chat_history: history.map((message) => ({ role: message.role, content: message.content })),
    }),
  });
}
