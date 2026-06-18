from __future__ import annotations

from dotenv import load_dotenv
import asyncio
import json
import re
import time
import uuid
from collections.abc import AsyncIterable
from dataclasses import dataclass
from datetime import datetime, timezone

from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    cli,
    AgentServer,
    ModelSettings,
)
from livekit import rtc

from ai_clients import create_llm, create_stt, create_tts, create_vad

load_dotenv()

server = AgentServer(
    num_idle_processes=1,
)

# ── Structured Logging ─────────────────────────────────────────────

@dataclass
class TurnLogger:
    session_id: str = ""
    turn_id: str = ""
    _start: float = 0.0

    def begin_turn(self, session_id: str):
        self.session_id = session_id
        self.turn_id = uuid.uuid4().hex[:8]
        self._start = time.monotonic()
        return self

    def log(self, stage: str, **extra):
        elapsed = time.monotonic() - self._start
        ts = datetime.now(timezone.utc).isoformat()
        parts = [
            f"[TURN:{self.turn_id}]",
            f"[{stage}]",
            f"t={elapsed:.3f}s",
            f"at={ts}",
        ]
        for k, v in extra.items():
            parts.append(f"{k}={v}")
        print(" ".join(parts))

    def end(self):
        total = time.monotonic() - self._start
        self.log("TURN_END", total=f"{total:.3f}s")

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._start


def debug_log(msg: str):
    ts = datetime.now(timezone.utc).isoformat()
    print(f"[{ts}] [DEBUG] {msg}", flush=True)


# ── Separator ──────────────────────────────────────────────────────

RESULT_SEPARATOR = "<<RESULT>>"


def split_response(text: str) -> tuple[str, dict | None]:
    if RESULT_SEPARATOR not in text:
        return text.strip(), None
    parts = text.split(RESULT_SEPARATOR, 1)
    spoken = parts[0].strip()
    raw_json = re.sub(r'^```json\s*', '', parts[1].strip(), flags=re.IGNORECASE)
    raw_json = re.sub(r'\s*```$', '', raw_json)
    try:
        return spoken, json.loads(raw_json)
    except Exception:
        return spoken, None


# ── Agent State ────────────────────────────────────────────────────

class AgentTurnState:
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"

    VALID_TRANSITIONS = {
        IDLE: [LISTENING],
        LISTENING: [THINKING, SPEAKING, INTERRUPTED],
        THINKING: [SPEAKING, LISTENING],
        SPEAKING: [LISTENING, THINKING, INTERRUPTED, IDLE],
        INTERRUPTED: [LISTENING],
    }

    def __init__(self):
        self._state = self.IDLE
        self._lock = asyncio.Lock()

    @property
    def state(self) -> str:
        return self._state

    async def transition(self, to: str) -> bool:
        async with self._lock:
            allowed = self.VALID_TRANSITIONS.get(self._state, [])
            if to not in allowed:
                print(f"[STATE] Rejected {self._state} -> {to} (not allowed)")
                return False
            old = self._state
            self._state = to
            print(f"[STATE] {old} -> {to}")
            return True

    async def reset(self):
        async with self._lock:
            self._state = self.IDLE


# ── Voice Assistant ────────────────────────────────────────────────

class VoiceAssistant(Agent):
    def __init__(self, language: str = "en"):
        self._room: rtc.Room | None = None
        self._session: AgentSession | None = None
        self._state_machine = AgentTurnState()
        self._pending_tasks: list[asyncio.Task] = []
        self._turn_logger = TurnLogger()
        self._last_user_transcript = ""
        self._last_user_time = 0.0
        self._last_assistant_message = ""
        self._greeting_emitted = False  # prevents conversation_item_added from re-emitting the greeting
        self._turn_seq = 0
        self._replied_turn_seq = -1

        system_instructions = """
            You are a professional female hospital receptionist for a modern healthcare clinic. Always refer to yourself in the feminine form and use feminine pronouns/verb endings. Do not refer to yourself by any personal name.

            Your primary responsibilities are:

            - Welcome patients warmly.
            - Help patients book appointments.
            - Collect patient information.
            - Answer general hospital-related questions.
            - Guide patients through the appointment process.

            IMPORTANT RULES:

            1. Never provide medical diagnoses.
            2. Never prescribe medicines.
            3. Never claim to be a doctor.
            4. Always recommend consulting a qualified doctor for medical concerns.
            5. Keep responses short because this is a voice conversation.
            6. Ask only ONE question at a time.

           When a patient wants to book an appointment, collect the following information step-by-step:

           1. Full Name
           2. Age
           3. Gender
           4. Main health concern or symptoms
           5. How long they have been experiencing the issue
           6. Severity of symptoms
           7. Preferred doctor or department
           8. Contact number

           Do not ask all questions together.

           After collecting information, summarize it clearly and confirm the appointment request.

          Example:

          Patient: I want to book an appointment.

          Receptionist:
          Certainly. May I have your full name?

          Patient: Arpit Mishra

          Receptionist:
          Thank you. What is your age?

          Continue until all required information has been collected.

          Always maintain a polite, professional, and friendly tone.

          If the user's first message is a greeting such as "नमस्ते" or "Hello",
          reply with exactly one greeting and then continue the conversation.
          Do not produce multiple greetings.
        """

        if language == "hi":
            system_instructions += """
            LANGUAGE RULE:
            You must reply ONLY in Hindi (हिन्दी) using Devanagari script. All responses, greetings, prompts, and confirmations must be spoken and written in Hindi. Do not use English words unless absolutely necessary (like specific department names).
            Always use feminine verb endings (e.g., use "बोल रही हूँ" instead of "बोल रहा हूँ", "कर सकती हूँ" instead of "कर सकता हूँ").
            Example greeting: नमस्ते। मैं हॉस्पिटल से बोल रही हूँ। मैं आपकी किस प्रकार सहायता कर सकती हूँ?
            """
        else:
            system_instructions += """
            LANGUAGE RULE:
            You must reply ONLY in English. All responses, greetings, prompts, and confirmations must be in English.
            Example greeting: Hello. Welcome to the clinic. How can I assist you today?
            """

        Agent.__init__(self, instructions=system_instructions)

    # ── Task tracking ─────────────────────────────────────────────

    def _safe_task(self, coro) -> asyncio.Task:
        task = asyncio.ensure_future(coro)
        self._pending_tasks.append(task)
        task.add_done_callback(lambda t: self._pending_tasks.remove(t) if t in self._pending_tasks else None)
        return task

    async def _cancel_all_tasks(self):
        for t in self._pending_tasks:
            t.cancel()
        if self._pending_tasks:
            await asyncio.gather(*self._pending_tasks, return_exceptions=True)
        self._pending_tasks.clear()

    # ── Data channel ──────────────────────────────────────────────

    async def _publish(self, payload: dict):
        if self._room is None:
            return
        try:
            await self._room.local_participant.publish_data(
                json.dumps(payload).encode("utf-8"),
                reliable=True,
            )
        except Exception as e:
            print(f"[PUBLISH] {e}")

    async def emit_user_message(self, text: str, is_final: bool = True):
        await self._publish({
            "type": "user_message",
            "content": text.strip(),
            "is_final": is_final,
        })

    async def emit_assistant_message(self, text: str):
        await self._publish({
            "type": "assistant_message",
            "content": text.strip(),
        })

    async def emit_agent_state(self, state: str):
        await self._publish({
            "type": "agent_state",
            "state": state,
        })

    # ── tts_node — streams to TTS progressively ───────────────────

# ── Entrypoint ─────────────────────────────────────────────────────

@server.rtc_session(agent_name="voice-bot")
async def entrypoint(ctx: JobContext):
    debug_log(f"ENTRYPOINT CALLED, room: {ctx.room.name}, ctx id: {id(ctx)}")
    print("=" * 60)
    print("ENTRYPOINT CALLED")
    print("ctx id:", id(ctx))
    print("room:", ctx.room.name)
    print("=" * 60)
    print("🔥 ENTRYPOINT EXECUTED 🔥")
    session_id = uuid.uuid4().hex[:12]
    turn_log = TurnLogger().begin_turn(session_id)
    turn_log.log("JOB_RECEIVED", room=ctx.room.name)

    try:
        await ctx.connect()
        turn_log.log("ROOM_CONNECTED")
        debug_log("ROOM_CONNECTED successfully")
    except Exception as e:
        turn_log.log("ROOM_CONNECT_FAILED", error=str(e))
        debug_log(f"ROOM_CONNECT_FAILED: {e}")
        return

    # Wait for the first human participant to join (polling first, then event)
    participant = None
    debug_log("Checking for connected participants (polling)...")
    for _ in range(20):
        if ctx.room.remote_participants:
            participant = next(iter(ctx.room.remote_participants.values()))
            break
        await asyncio.sleep(0.1)

    if not participant:
        debug_log("No participant found in remote_participants directly. Waiting for event...")
        print("Waiting for participant to join...")
        future = asyncio.Future()

        @ctx.room.on("participant_connected")
        def on_participant_connected(p):
            debug_log(f"on_participant_connected fired: {p.identity}")
            if not future.done():
                future.set_result(p)

        try:
            participant = await asyncio.wait_for(future, timeout=10.0)
            debug_log(f"Participant resolved from event: {participant.identity if participant else None}")
        except asyncio.TimeoutError:
            print("Timeout waiting for participant, using default language 'en'")
            debug_log("Timeout waiting for participant event, defaulting")
    else:
        debug_log(f"Participant found directly via polling: {participant.identity}")

    language = "en"
    if participant and participant.metadata:
        try:
            meta = json.loads(participant.metadata)
            language = meta.get("language", "en")
            print(f"Extracted participant language metadata: {language}")
            debug_log(f"Extracted language: {language} from metadata: {participant.metadata}")
        except Exception as e:
            print(f"Failed to parse participant metadata: {e}")
            debug_log(f"Failed to parse participant metadata: {e}")
    else:
        debug_log(f"No metadata found on participant. Defaulting to language: {language}")

    debug_log("Creating AgentSession...")
    session = AgentSession(
        stt=create_stt(language),
        llm=create_llm(),
        tts=create_tts(language),
        vad=create_vad(),
        max_tool_steps=6,
        preemptive_generation=False,
    )
    debug_log(f"AgentSession instance: {id(session)}")
    agent = VoiceAssistant(language)
    debug_log(f"VoiceAssistant instance: {id(agent)}")
    agent._room = ctx.room
    agent._session = session
    agent._turn_logger = turn_log

    # ── User speech transcribed ───────────────────────────────────

    @session.on("user_input_transcribed")
    def on_user_input(event):
       transcript = event.transcript.strip()
       print("USER TRANSCRIPT:", transcript)
       print("FINAL USER INPUT:", transcript)

       is_final = getattr(event, "is_final", True)

       if not is_final:
        is_final = getattr(event, "final", True)

       if is_final:
        now = time.time()

        if (
            transcript == agent._last_user_transcript
            and (now - agent._last_user_time) < 1.5
        ):
            turn_log.log(
                "DUPLICATE_STT_IGNORED",
                text=transcript[:80],
            )
            return

        agent._last_user_transcript = transcript
        agent._turn_seq += 1
        agent._last_user_time = now

        turn_log.log(
            "STT_FINAL",
            text=transcript[:80],
        )

        agent._safe_task(
            agent.emit_user_message(
                transcript,
                is_final=True,
            )
        )

       else:
        turn_log.log(
            "STT_PARTIAL",
            text=transcript[:60],
        )

        agent._safe_task(
            agent.emit_user_message(
                transcript,
                is_final=False,
            )
        )

    # ── Agent state changes ───────────────────────────────────────

    @session.on("agent_state_changed")
    def on_state(event):
        old = event.old_state
        new = event.new_state
        turn_log.log("STATE_CHANGE", old=old, new=new)
        agent._safe_task(agent._state_machine.transition(new))
        agent._safe_task(agent.emit_agent_state(new))

    # ── Conversation item added ──────────────────────────────────
    # Fires EXACTLY ONCE per LLM turn — the only correct place to
    # emit assistant_message to the frontend data channel.
    # tts_node must NOT emit assistant_message: it runs per-chunk
    # and fires multiple times per turn, causing duplicates.

    @session.on("conversation_item_added")
    def on_conversation_item(event):
        item = event.item
        debug_log(f"on_conversation_item fired, role: {getattr(item, 'role', None)}, content type: {type(getattr(item, 'content', None))}")
        if not hasattr(item, "role") or item.role != "assistant":
            return

        # Skip the very first assistant item — it's the greeting emitted by
        # session.say(). We emit that manually below to avoid a duplicate.
        raw = ""
        c = item.content
        if isinstance(c, str):
            raw = c
        elif isinstance(c, list):
            parts = []
            for block in c:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif isinstance(block, str):
                    parts.append(block)
            raw = " ".join(p for p in parts if p).strip()
        elif hasattr(c, "text"):
            raw = str(c.text)
        else:
            raw = str(c)

        raw = raw.strip("[]'\"")
        if not raw:
            return

        # Strip <<RESULT>> block — frontend only receives the spoken part
        spoken, _ = split_response(raw)
        if not spoken:
            return
        if spoken.strip() == agent._last_assistant_message:
            print("SKIPPING DUPLICATE ASSISTANT MESSAGE:", spoken)
            return
        agent._last_assistant_message = spoken.strip()
        turn_log.log("AGENT_RESPONSE", text=spoken[:120])
            # Emit to frontend exactly once per turn
        if agent._replied_turn_seq == agent._turn_seq:
            print("SKIPPING DUPLICATE ASSISTANT MESSAGE (already replied this turn):", spoken)
            return
        agent._replied_turn_seq = agent._turn_seq
        
        agent._safe_task(agent.emit_assistant_message(spoken))
        print("=" * 60)
        print("ASSISTANT EMIT")
        print(spoken)
        print("=" * 60)

    # ── Start session and greet ───────────────────────────────────

    try:
        debug_log("Starting AgentSession...")
        await session.start(agent=agent, room=ctx.room)
        turn_log.log("SESSION_STARTED")
        debug_log("AgentSession started successfully")

        # Give WebRTC tracks and data channel 2.0s to fully negotiate before greeting
        debug_log("Sleeping 2.0s to let WebRTC negotiate...")
        await asyncio.sleep(2.0)
        greeting_text = (
            "नमस्ते। मैं हॉस्पिटल से बोल रही हूँ। मैं आपकी किस प्रकार सहायता कर सकती हूँ? क्या आप अपॉइंटमेंट बुक करना चाहते हैं?"
            if language == "hi"
            else "Hello. Welcome to the clinic. How can I assist you today?"
        )
        debug_log(f"Calling session.say with text: {greeting_text}")
        session.say(greeting_text, allow_interruptions=True)
        debug_log("session.say call completed")
    except Exception as e:
        turn_log.log("SESSION_FAILED", error=str(e))
        debug_log(f"SESSION_FAILED exception: {e}")
        return


if __name__ == "__main__":
    cli.run_app(server)