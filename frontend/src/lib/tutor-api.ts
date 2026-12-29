export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8005";
export const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL || "ws://127.0.0.1:8005";

export type RobotState = "idle" | "listening" | "thinking" | "speaking";
export type TutorMode = "guided" | "quick_qa" | "assessment";
export type AppLang = "en-IN" | "hi-IN";

export interface ProductItem {
  code: string;
  name: string;
  hindi_name?: string;
  short_description?: string;
  variants: string[];
  sequence_order: number;
}

export interface TopicItem {
  slug: string;
  name: string;
  hindi_name?: string;
  printed_page_range?: string;
  physical_pdf_page_range?: string;
}

export interface SourceRef {
  label: string;
  printed_page: string;
  physical_pdf_page: number;
}

export interface ProgressItem {
  product_code: string;
  topic_slug: string;
  status: string;
  mastery_score: number;
  interactions_count: number;
  quiz_attempts: number;
  quiz_correct: number;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  intent?: string;
  sources?: SourceRef[];
  tools_used?: string[];
  conflicts?: string[];
  suggested_options?: string[];
  latency_ms?: number;
}

export async function fetchProducts(): Promise<ProductItem[]> {
  const res = await fetch(`${API_BASE}/api/v1/products`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.products || [];
}

export async function fetchTopics(productCode: string): Promise<TopicItem[]> {
  const res = await fetch(`${API_BASE}/api/v1/products/${productCode}/topics`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.topics || [];
}

export async function fetchProgress(sessionId: string): Promise<ProgressItem[]> {
  const res = await fetch(`${API_BASE}/api/v1/progress/${sessionId}`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.progress || [];
}

export async function sendChatRest(
  sessionId: string,
  message: string,
  language: AppLang,
  mode: TutorMode
) {
  const res = await fetch(`${API_BASE}/api/v1/tutor/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, message, language, mode }),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

export async function resetTutorSession(sessionId: string) {
  await fetch(`${API_BASE}/api/v1/tutor/session/${sessionId}/reset`, { method: "POST" });
}
