import readline from "node:readline";
import {
  completion,
  LLAMA_3_2_1B_INST_Q4_0,
  loadModel,
  unloadModel,
} from "@qvac/sdk";

let modelId = null;
let isShuttingDown = false;

// Conversation memory: starts with the required system prompt.
const history = [
  {
    role: "system",
    content: "You are a helpful AI assistant",
  },
];

const rl = readline.createInterface({
  input: process.stdin,
  output: process.stdout,
  terminal: true,
});

function ask(questionText) {
  return new Promise((resolve) => {
    rl.question(questionText, resolve);
  });
}

async function cleanupAndExit(exitCode = 0) {
  if (isShuttingDown) return;
  isShuttingDown = true;

  try {
    if (modelId) {
      console.log("\nUnloading model...");
      await unloadModel({ modelId, clearStorage: false });
      console.log("Model unloaded.");
    }
  } catch (error) {
    console.error("Failed to unload model cleanly:", error);
  } finally {
    rl.close();
    process.exit(exitCode);
  }
}

async function main() {
  try {
    console.log("Loading model: LLAMA_3_2_1B_INST_Q4_0");

    // Show loading percentage updates while the local model is prepared.
    modelId = await loadModel({
      modelSrc: LLAMA_3_2_1B_INST_Q4_0,
      modelType: "llm",
      onProgress: (progress) => {
        const percent =
          typeof progress?.percentage === "number"
            ? progress.percentage.toFixed(1)
            : "0.0";
        process.stdout.write(`\rModel loading: ${percent}%`);
      },
    });

    process.stdout.write("\n");
    console.log("Model loaded. Start chatting!");
    console.log('Type "exit" to quit.\n');

    while (true) {
      const userInput = (await ask("You: ")).trim();

      if (!userInput) {
        continue;
      }

      if (userInput.toLowerCase() === "exit") {
        await cleanupAndExit(0);
        return;
      }

      // Save user message into memory.
      history.push({ role: "user", content: userInput });

      try {
        const result = completion({
          modelId,
          history,
          stream: true,
        });

        let assistantResponse = "";
        process.stdout.write("AI: ");

        // Stream tokens in real time.
        for await (const token of result.tokenStream) {
          assistantResponse += token;
          process.stdout.write(token);
        }
        process.stdout.write("\n\n");

        // Save assistant reply back into memory.
        history.push({ role: "assistant", content: assistantResponse.trim() });
      } catch (error) {
        console.error("\nInference error:", error);
      }
    }
  } catch (error) {
    console.error("\nFailed to load or run model:", error);
    await cleanupAndExit(1);
  }
}

// Handle Ctrl+C gracefully.
process.on("SIGINT", async () => {
  console.log("\nInterrupted.");
  await cleanupAndExit(0);
});

process.on("SIGTERM", async () => {
  await cleanupAndExit(0);
});

main();
