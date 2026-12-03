import type { Config } from "@netlify/functions";

export default async () => {
  const apiKey = (Netlify.env.get("GEMINI_API_KEY") || "").trim();
  const model = Netlify.env.get("GEMINI_MODEL") || "gemini-3.5-flash-lite";
  const embeddingModel = Netlify.env.get("GEMINI_EMBEDDING_MODEL") || "gemini-embedding-001";

  return Response.json({
    status: "healthy",
    app_name: "CogniRAG Browser Intelligence Platform",
    version: "1.0.0",
    embedding_provider: "gemini",
    embedding_model: embeddingModel,
    vector_store: "browser-memory",
    indexed_vectors_count: 0,
    gemini_model: model,
    gemini_api_configured: Boolean(apiKey && apiKey !== "your_gemini_api_key_here"),
    storage_path: "browser-session",
  });
};

export const config: Config = {
  path: "/health",
  method: "GET",
};
