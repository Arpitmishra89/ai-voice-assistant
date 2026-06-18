const { AccessToken, RoomServiceClient, AgentDispatchClient } = require("livekit-server-sdk");

// ===== CONFIG (ENV VARS) =====
const LIVEKIT_URL = process.env.LIVEKIT_URL;
const API_KEY = process.env.API_KEY;
const API_SECRET = process.env.API_SECRET;

// ===== CLIENTS =====
const roomService = new RoomServiceClient(LIVEKIT_URL, API_KEY, API_SECRET);
const agentDispatch = new AgentDispatchClient(LIVEKIT_URL, API_KEY, API_SECRET);

// ===== HELPER: normalize path =====
function normalizePath(rawPath) {
  // remove stage + base path (adjust if you change API Gateway config)
  return rawPath.replace(/^\/prod\/browser_agent/, "") || "/";
}

// ===== HANDLER =====
exports.handler = async (event) => {
  const rawPath = event.rawPath || "/";
  const method = event.requestContext?.http?.method || "GET";

  const path = normalizePath(rawPath);

  console.log("➡️ Raw path:", rawPath);
  console.log("➡️ Normalized path:", path);
  console.log("➡️ Method:", method);

  let body = {};
  try {
    if (event.body) {
      body = JSON.parse(event.body);
    }
  } catch (err) {
    console.warn("⚠️ Failed to parse JSON body:", err.message);
  }

  const isTokenRoute = path === "/token" || path.endsWith("/token") || path.endsWith("/token_server");
  const isStartAgentRoute = path === "/start-agent" || path.endsWith("/start-agent");

  try {
    // ===== OPTIONS (CORS preflight) =====
    if (method === "OPTIONS") {
      return {
        statusCode: 200,
        headers: corsHeaders(),
        body: "",
      };
    }

    // ===== TOKEN ENDPOINT =====
    if (isTokenRoute && (method === "GET" || method === "POST")) {
      const identity = "user-" + Math.floor(Math.random() * 10000);
      const roomName = "room-" + identity;

      // Extract language from body or query string
      const language = body.language || event.queryStringParameters?.language || "en";

      const at = new AccessToken(API_KEY, API_SECRET, {
        identity,
        metadata: JSON.stringify({ language }),
      });
      at.addGrant({
        roomJoin: true,
        room: roomName,
        canPublish: true,
        canSubscribe: true,
      });

      const token = await at.toJwt();
      console.log("✅ Generated token for:", identity, "room:", roomName, "lang:", language);

      // Auto-dispatch agent to the same room on POST token (matches token_server.js)
      if (method === "POST") {
        try {
          const dispatches = await agentDispatch.listDispatch(roomName);
          if (dispatches && dispatches.length > 0) {
            console.log("Agent already dispatched to room:", roomName);
          } else {
            await agentDispatch.createDispatch(roomName, "voice-bot");
            console.log("Agent dispatched to room:", roomName);
          }
        } catch (e) {
          console.warn("Agent dispatch failed (agent not running?):", e.message);
        }
      }

      return {
        statusCode: 200,
        headers: corsHeaders(),
        body: JSON.stringify({ token, roomName }),
      };
    }

    // ===== START AGENT =====
    if (isStartAgentRoute && method === "POST") {
      const { roomName } = body;

      if (!roomName) {
        return {
          statusCode: 400,
          headers: corsHeaders(),
          body: JSON.stringify({ error: "roomName is required" }),
        };
      }

      console.log("📡 Dispatching agent to room:", roomName);
      try {
        const dispatches = await agentDispatch.listDispatch(roomName);
        if (dispatches && dispatches.length > 0) {
          console.log("Agent already dispatched to room:", roomName);
        } else {
          await agentDispatch.createDispatch(roomName, "voice-bot");
          console.log("🚀 Agent dispatch sent successfully");
        }
      } catch (e) {
        console.error("❌ Agent dispatch failed:", e.message);
        return {
          statusCode: 500,
          headers: corsHeaders(),
          body: JSON.stringify({ error: "Agent dispatch failed: " + e.message }),
        };
      }

      return {
        statusCode: 200,
        headers: corsHeaders(),
        body: JSON.stringify({ success: true }),
      };
    }

    // ===== HEALTH =====
    if (path === "/" && method === "GET") {
      return {
        statusCode: 200,
        headers: corsHeaders(),
        body: "Server is running",
      };
    }

    // ===== NOT FOUND =====
    return {
      statusCode: 404,
      headers: corsHeaders(),
      body: JSON.stringify({ error: "Not found", path }),
    };

  } catch (err) {
    console.error("❌ ERROR:", err);

    return {
      statusCode: 500,
      headers: corsHeaders(),
      body: JSON.stringify({ error: err.message }),
    };
  }
};

// ===== CORS HELPER =====
function corsHeaders() {
  return {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
  };
}