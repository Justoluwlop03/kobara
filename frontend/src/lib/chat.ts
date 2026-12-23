export type ChatSender = "customer" | "ai" | "staff" | "system" | "tool";

export type ChatMessage = {
  id: number; // negative = not yet confirmed by the server
  sender: ChatSender;
  content: string;
  created_at: string;
  staff_name?: string | null;
};

export type ChatState = {
  mode: "ai" | "staff";
  staff_name: string | null;
  messages: ChatMessage[];
};

/** Merge server messages into the list, dropping optimistic (negative id) ones once confirmed. */
export function mergeMessages(prev: ChatMessage[], incoming: ChatMessage[], dropPending = false): ChatMessage[] {
  const base = dropPending ? prev.filter((m) => m.id > 0) : prev;
  const seen = new Set(base.map((m) => m.id));
  return [...base, ...incoming.filter((m) => !seen.has(m.id))];
}

export function lastServerId(messages: ChatMessage[]): number {
  return messages.reduce((max, m) => (m.id > max ? m.id : max), 0);
}
