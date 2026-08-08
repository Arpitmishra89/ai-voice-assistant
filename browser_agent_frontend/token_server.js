const express = require("express");
const { AccessToken, RoomServiceClient, AgentDispatchClient } = require("livekit-server-sdk");
const cors = require("cors");
const path = require("path");

// Load .env from the Algoflow_python_agent directory
require("dotenv").config({ path: path.resolve(__dirname, "../Algoflow_python_agent/.env") });

const app = express();
app.use(cors());
app.use(express.json());

// ===== CONFIG (ENV VARS — set these to match your LiveKit project) =====
const LIVEKIT_URL = process.env.LIVEKIT_URL || "ws://localhost:7880";
const API_KEY = process.env.LIVEKIT_API_KEY || "devkey";
const API_SECRET = process.env.LIVEKIT_API_SECRET || "secret";

// ===== CLIENTS =====
const roomService = new RoomServiceClient(LIVEKIT_URL, API_KEY, API_SECRET);
const agentDispatch = new AgentDispatchClient(LIVEKIT_URL, API_KEY, API_SECRET);

// ===== TOKEN ENDPOINT =====
app.get("/token", async (req, res) => {
  try {
    const identity = "user-" + Math.floor(Math.random() * 10000);
    const roomName = "room-" + identity; // ✅ unique room per user
    const language = req.query.language || "en";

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

    res.json({ token, roomName }); // ✅ send roomName to frontend
  } catch (err) {
    console.error("❌ Token error:", err);
    res.status(500).json({ error: "Token generation failed" });
  }
});

// ===== TOKEN ENDPOINT (POST — used by arpit_frontend) =====
app.post("/token", async (req, res) => {
  try {
    const identity = "user-" + Math.floor(Math.random() * 10000);
    const roomName = "room-" + identity;
    const { language } = req.body || {};
    const userLang = language || "en";

    const at = new AccessToken(API_KEY, API_SECRET, {
      identity,
      metadata: JSON.stringify({ language: userLang }),
    });
    at.addGrant({
      roomJoin: true,
      room: roomName,
      canPublish: true,
      canSubscribe: true,
    });

    const token = await at.toJwt();
    console.log("Generated token for:", identity, "room:", roomName, "lang:", userLang);

    // Auto-dispatch agent to the same room
    try {
      // 1. Explicitly create the room first so it exists for the dispatch client
      try {
        await roomService.createRoom({
          name: roomName,
          metadata: JSON.stringify({ language: userLang })
        });
        console.log("Created room:", roomName);
      } catch (roomErr) {
        console.warn("Room creation check completed:", roomErr.message);
      }
      // 2. Now dispatch the agent
      await agentDispatch.createDispatch(roomName, "voice-bot");
      console.log("Agent dispatched to room:", roomName);
    } catch (e) {
      console.warn("Agent dispatch failed (agent not running?):", e.message);
    }
    res.json({ token, roomName });
  } catch (err) {
    console.error("Token error:", err);
    res.status(500).json({ error: "Token generation failed" });
  }
});

// ===== DISPATCH ENDPOINT =====
app.post("/start-agent", async (req, res) => {
  try {
    const { roomName } = req.body; // ✅ use room from frontend
    console.log("📡 Dispatching agent to room:", roomName);

    const dispatches = await agentDispatch.listDispatch(roomName);
    if (dispatches && dispatches.length > 0) {
      console.log("Agent already dispatched to room:", roomName);
    } else {
      await agentDispatch.createDispatch(roomName, "voice-bot");
      console.log("🚀 Agent dispatch sent");
    }
    res.json({ success: true });
  } catch (err) {
    console.error("❌ Dispatch error:", err.message);
    res.status(500).json({ error: err.message });
  }
});

// ===== HEALTH CHECK =====
app.get("/", (req, res) => {
  res.send("Server is running");
});

// ===== START SERVER =====
const PORT = process.env.PORT || 3001;
app.listen(PORT, "0.0.0.0", () => {
  console.log(`🚀 Server running on port ${PORT}`);
});