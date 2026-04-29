import http from "node:http";
import {
  completion,
  LLAMA_3_2_1B_INST_Q4_0,
  loadModel,
  unloadModel,
} from "@qvac/sdk";

const HOST = process.env.QVAC_HOST || "127.0.0.1";
const PORT = Number(process.env.QVAC_PORT || 5050);
const MODEL_NAME = "LLAMA_3_2_1B_INST_Q4_0";
const DEFAULT_SYSTEM_PROMPT = "You are a helpful AI assistant";

let modelId = null;
let loadPromise = null;
let shuttingDown = false;

async function ensureModelLoaded() {
  if (modelId) return modelId;
  if (loadPromise) return loadPromise;

  console.log(`Loading model: ${MODEL_NAME}`);
  loadPromise = loadModel({
    modelSrc: LLAMA_3_2_1B_INST_Q4_0,
    modelType: "llm",
    onProgress: (progress) => {
      const percent =
        typeof progress?.percentage === "number"
          ? progress.percentage.toFixed(1)
          : "0.0";
      process.stdout.write(`\rModel loading: ${percent}%`);
    },
  })
    .then((id) => {
      modelId = id;
      process.stdout.write("\n");
      console.log("Model ready.");
      return id;
    })
    .finally(() => {
      loadPromise = null;
    });

  return loadPromise;
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    let body = "";
    req.on("data", (chunk) => {
      body += chunk.toString("utf-8");
      if (body.length > 2 * 1024 * 1024) {
        reject(new Error("Request body too large"));
      }
    });
    req.on("end", () => {
      try {
        resolve(body ? JSON.parse(body) : {});
      } catch {
        reject(new Error("Invalid JSON body"));
      }
    });
    req.on("error", reject);
  });
}

function sendJson(res, statusCode, payload) {
  const serialized = JSON.stringify(payload);
  res.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": Buffer.byteLength(serialized),
  });
  res.end(serialized);
}

async function handleChat(req, res) {
  try {
    const body = await readJsonBody(req);
    const inputMessages = Array.isArray(body.messages) ? body.messages : [];
    const temperature =
      typeof body.temperature === "number" ? body.temperature : 0.7;
    const systemPrompt =
      typeof body.system_prompt === "string" && body.system_prompt.trim()
        ? body.system_prompt.trim()
        : DEFAULT_SYSTEM_PROMPT;

    const history = [
      { role: "system", content: systemPrompt },
      ...inputMessages.filter(
        (m) =>
          m &&
          (m.role === "user" || m.role === "assistant") &&
          typeof m.content === "string"
      ),
    ];

    const id = await ensureModelLoaded();
    const result = completion({
      modelId: id,
      history,
      stream: true,
      temperature,
    });

    let text = "";
    for await (const token of result.tokenStream) {
      text += token;
    }

    sendJson(res, 200, { text: text.trim() });
  } catch (err) {
    sendJson(res, 500, {
      error: "chat_failed",
      message: String(err?.message || err),
    });
  }
}

async function handleShutdown() {
  if (shuttingDown) return;
  shuttingDown = true;
  try {
    if (modelId) {
      console.log("\nUnloading model...");
      await unloadModel({ modelId, clearStorage: false });
      console.log("Model unloaded.");
    }
  } catch (err) {
    console.error("Unload error:", err);
  } finally {
    process.exit(0);
  }
}

const server = http.createServer(async (req, res) => {
  if (!req.url || !req.method) {
    sendJson(res, 400, { error: "bad_request" });
    return;
  }

  if (req.method === "GET" && req.url === "/health") {
    sendJson(res, 200, {
      ok: true,
      provider: "qvac",
      model: MODEL_NAME,
      ready: Boolean(modelId),
    });
    return;
  }

  if (req.method === "POST" && req.url === "/chat") {
    await handleChat(req, res);
    return;
  }

  sendJson(res, 404, { error: "not_found" });
});

server.listen(PORT, HOST, async () => {
  console.log(`QVAC service listening on http://${HOST}:${PORT}`);
  try {
    await ensureModelLoaded();
  } catch (err) {
    console.error("Initial model load failed:", err);
  }
});

process.on("SIGINT", handleShutdown);
process.on("SIGTERM", handleShutdown);
