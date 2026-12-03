import type { Config } from "@netlify/functions";

interface EmbedRequestBody {
  texts?: string[];
  taskType?: "RETRIEVAL_DOCUMENT" | "RETRIEVAL_QUERY";
}

function l2Normalize(values: number[]): number[] {
  let sumSq = 0;
  for (const v of values) {
    sumSq += v * v;
  }
  const norm = Math.sqrt(sumSq);
  if (!norm || !Number.isFinite(norm)) return values;
  return values.map((v) => v / norm);
}

export default async (req: Request) => {
  const apiKey = (Netlify.env.get("GEMINI_API_KEY") || "").trim();
  if (!apiKey || apiKey === "your_gemini_api_key_here") {
    return Response.json(
      { detail: "GEMINI_API_KEY is not configured on Netlify." },
      { status: 500 }
    );
  }

  let body: EmbedRequestBody;
  try {
    body = (await req.json()) as EmbedRequestBody;
  } catch {
    return Response.json({ detail: "Invalid JSON payload." }, { status: 400 });
  }

  const texts = Array.isArray(body.texts) ? body.texts : [];
  if (texts.length === 0) {
    return Response.json({ embeddings: [] });
  }

  const taskType = body.taskType === "RETRIEVAL_QUERY" ? "RETRIEVAL_QUERY" : "RETRIEVAL_DOCUMENT";
  const model = Netlify.env.get("GEMINI_EMBEDDING_MODEL") || "gemini-embedding-001";
  const outputDimensionality = Number(Netlify.env.get("EMBEDDING_DIMENSION") || "768");

  const allEmbeddings: number[][] = [];
  const batchSize = 100;

  try {
    for (let i = 0; i < texts.length; i += batchSize) {
      const slice = texts.slice(i, i + batchSize);
      const requests = slice.map((t) => ({
        model: `models/${model}`,
        content: { parts: [{ text: t && t.trim() ? t : " " }] },
        taskType,
        outputDimensionality,
      }));

      const upstream = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:batchEmbedContents?key=${encodeURIComponent(apiKey)}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ requests }),
        }
      );

      if (!upstream.ok) {
        const errText = await upstream.text();
        return Response.json(
          { detail: `Gemini embedding failed (${upstream.status}): ${errText}` },
          { status: 502 }
        );
      }

      const data = (await upstream.json()) as {
        embeddings?: Array<{ values?: number[] }>;
      };

      for (const emb of data.embeddings || []) {
        allEmbeddings.push(l2Normalize(emb.values || []));
      }
    }

    return Response.json({
      model,
      dimension: outputDimensionality,
      embeddings: allEmbeddings,
    });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Unknown embedding error";
    return Response.json({ detail: message }, { status: 500 });
  }
};

export const config: Config = {
  path: "/api/embed",
  method: "POST",
};
