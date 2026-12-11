export interface Source {
  id: string;
  title: string;
  section: string;
  summary: string;
  content: string;
  source: string;
  source_name: string;
  metadata: {
    disease: string;
    source: string;
    topic: string;
  };
}

export interface Message {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  rewrittenQuery?: string;
}

export interface ChatSession {
  id: string;
  title: string;
  messages: Message[];
  updatedAt: number;
}
