from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()

import asyncio
import json
import re
import time
from enum import Enum
import uuid
from collections.abc import AsyncIterable
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from tools.specialization_mapper import map_symptoms_to_specialization
from tools.doctor_tools import find_available_doctor
from database.dynamodb import doctor_table, appointment_table
from boto3.dynamodb.conditions import Attr


from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    cli,
    AgentServer,
    ModelSettings,
    llm,  # <--- Added llm import for FunctionContext and tools
)
from livekit import rtc

from execution_agent import run_execution_agent
from ai_clients import create_llm, create_stt, create_tts, create_vad

server = AgentServer()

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


# ── Separator ──────────────────────────────────────────────────────

RESULT_SEPARATOR = "<<RESULT>>"


def clean_llm_speech(text: str) -> str:
    if not text:
        return ""
    # 1. Remove parenthetical stage directions like (Waiting for user response), (pauses), etc.
    text = re.sub(r'\s*\([^)]*(?:waiting|response|pause|reply|user|patient|listen|silent)[^)]*\)', '', text, flags=re.IGNORECASE)
    # 2. Remove leaked chain-of-thought and internal monologue (e.g. "We need to continue after they give age.")
    text = re.sub(r'\s*(?:(?:we|i)\s+(?:need\s+to|have\s+to|must|should|will\s+now)\s+[^.?!]+[.?!]?|next\s+step\s+is\s+[^.?!]+[.?!]?|note:\s*[^.?!]+[.?!]?)', '', text, flags=re.IGNORECASE)
    # 3. Fix missing spaces between sentences (e.g. "?What" -> "? What", ".Could" -> ". Could")
    text = re.sub(r'([.?!])([A-Za-z])', r'\1 \2', text)
    # 4. Deduplicate consecutive duplicate questions or sentences (e.g. "Which slot do you prefer? Which slot do you prefer?")
    text = re.sub(r'([^.?!]+[.?!])(?:\s+\1)+', r'\1', text, flags=re.IGNORECASE)
    # 5. Clean up extra whitespace
    return re.sub(r'\s+', ' ', text).strip()


def split_response(text: str) -> tuple[str, dict | None]:
    if RESULT_SEPARATOR not in text:
        return clean_llm_speech(text.strip()), None
    parts = text.split(RESULT_SEPARATOR, 1)
    spoken = clean_llm_speech(parts[0].strip())
    raw_json = re.sub(r'^```json\s*', '', parts[1].strip(), flags=re.IGNORECASE)
    raw_json = re.sub(r'\s*```$', '', raw_json)
    try:
        return spoken, json.loads(raw_json)
    except Exception:
        return spoken, None




PATIENT_APPOINTMENT_DB = []


class FlowStep(Enum):
    GATHER_INFO = 1
    COMPLETED = 2

class BookingState:
    def __init__(self):
        self.phone_number = None
        self.patient_id = None
        self.patient_name = None
        self.age = None
        self.concern = None
        self.doctor_name = None
        self.appointment_time = None
        self.is_existing = False
        self.language = "en"
        self.agent = None
        self.potential_match = None
        self.flow_step = FlowStep.GATHER_INFO


def get_dynamic_state_string(state: BookingState) -> str:
    status_str = "Existing Patient" if state.is_existing else "New Patient" if state.phone_number else "Unknown"
    return f"""=== CURRENT SESSION VARIABLES ===
- Contact Number: {state.phone_number or "None"}
- Registration Status: {status_str}
- Patient ID: {state.patient_id or "None"}
- Patient Name: {state.patient_name or "None"}
- Matched Doctor: {state.doctor_name or "None"}
- Patient Age: {state.age or "None"}
- Symptoms/Concern: {state.concern or "None"}
- Appointment Slot: {state.appointment_time or "None"}"""


def get_step_instructions(state: BookingState) -> str:
    lang = "Hindi (Devanagari script)" if state.language == "hi" else "English"
    
    base_prompt = f"""You are Priya, a hospital receptionist. Respond in {lang}. Keep conversational replies short (1-2 sentences), but DO NOT truncate important data like the list of available doctor slots. ONE question per turn. No markdown/lists/asterisks.

MANDATORY CONVERSATION GUARDRAILS (ALL STEPS):
1. STRICT ONE-QUESTION LIMIT: Ask ONLY ONE question per turn. NEVER ask multiple questions or combine different steps in the same message.
2. NO STEP JUMPING: You must NEVER jump ahead to future steps. Wait for the caller to respond before proceeding.
3. NEVER REPEAT: Do NOT repeat sentences or questions within the same message (e.g. asking 'Which slot do you prefer?' twice is strictly prohibited).
4. NO STAGE DIRECTIONS: NEVER include parenthetical text like '(Waiting for user response)', '(pauses)', '(smiling)', etc.
5. CLEAN INPUTS: All tool arguments must be in English/ASCII. Translate symptoms, transliterate names.
6. SPOKEN DATES & DIGITS: Speak dates as day + month (e.g. "3 July"). Write phone numbers as digits (e.g. 8765404094), never spell them out.
7. PRIMARY SYMPTOM: If multiple symptoms are mentioned, pick the most acute one and call 'check_doctor'. Do not ask the user to choose.
8. NEVER GUESS DETAILS: Do NOT guess patient phone number, age, name, or chosen slot. Always obtain them from the user before calling tools.
9. NO AUTO-CONFIRM: NEVER call 'hand_off_to_backend' until the user has explicitly confirmed the booking with 'yes', 'confirm', or 'book it'.
10. NO INTERNAL MONOLOGUE: Speak ONLY direct dialogue meant for the caller. NEVER speak internal thoughts, instructions, or meta-rationale (e.g. NEVER say 'We need to continue after...', 'I will now call...', or 'Next step is...').

=== CURRENT STEP & INSTRUCTIONS ===
"""

    if state.language == "hi":
        gather_info = (
            "चरण 1 - लक्षण पूछना:\n"
            "- यदि उपयोगकर्ता अपॉइंटमेंट के लिए कहे, तो केवल पूछें: 'आपकी मुख्य समस्या या लक्षण क्या हैं?' और रुक जाएं।\n"
            "- जब तक वे अपना लक्षण न बताएं, 'check_doctor' कॉल न करें।\n\n"
            "चरण 2 - डॉक्टर और स्लॉट बताना:\n"
            "- लक्षण मिलने पर 'check_doctor' कॉल करें।\n"
            "- डॉक्टर का नाम, फीस और सभी उपलब्ध स्लॉट्स बोलकर बताएं।\n"
            "- केवल पूछें: 'आप कौन सा समय पसंद करेंगे?' और तुरंत रुक जाएं।\n"
            "- गार्डरेल: इस टर्न में फोन नंबर, उम्र या नाम बिल्कुल न पूछें। यूजर के स्लॉट चुनने की प्रतीक्षा करें।\n\n"
            "चरण 3 - संपर्क विवरण मांगना:\n"
            "- जब यूजर स्लॉट बता दे, तो कहें: 'कृपया अपना 10 अंकों का मोबाइल नंबर और अपनी उम्र बताएं?' और रुक जाएं।\n"
            "- गार्डरेल: अभी नाम न पूछें। फोन नंबर और उम्र की प्रतीक्षा करें।\n\n"
            "चरण 4 - मरीज की पहचान:\n"
            "- 10 अंकों का नंबर और उम्र मिलने पर 'check_patient_by_phone' कॉल करें।\n"
            "- यदि मौजूदा मरीज हैं: नाम से स्वागत करें ('नमस्ते [नाम] जी!'), विवरण दोहराएं, और केवल पूछें: 'क्या मैं इस अपॉइंटमेंट की पुष्टि कर दूँ?' और रुक जाएं।\n"
            "- यदि नए मरीज हैं: केवल पूछें: 'चूंकि यह आपकी पहली मुलाकात है, क्या मैं आपका पूरा नाम जान सकती हूँ?' और रुक जाएं।\n\n"
            "चरण 5 - नए मरीज का नाम सहेजना:\n"
            "- जब नया मरीज नाम बताए, तो 'save_patient_name' कॉल करें। विवरण दोहराएं और पूछें: 'क्या मैं इस अपॉइंटमेंट की पुष्टि कर दूँ?' और रुक जाएं।\n\n"
            "चरण 6 - अंतिम पुष्टि और बैकएंड हैंडऑफ:\n"
            "- जब यूजर पुष्टि करे ('हाँ', 'कर दो'), तब 'hand_off_to_backend' कॉल करें।\n"
            "- कहें: 'आपका अपॉइंटमेंट बुक हो गया है और डिटेल्स एसएमएस द्वारा भेज दी गई हैं। धन्यवाद!' और रुक जाएं।"
        )
        completed_step = "The booking is complete. Say goodbye politely in Hindi."
    else:
        gather_info = (
            "STEP 1 - SYMPTOM INTAKE:\n"
            "- If user says they want an appointment, ask ONLY: 'What is your main health concern or symptom?' and STOP SPEAKING.\n"
            "- Do NOT call 'check_doctor' until they provide an actual health symptom.\n\n"
            "STEP 2 - DOCTOR & SLOTS PRESENTATION:\n"
            "- When user provides a symptom, call 'check_doctor'.\n"
            "- When 'check_doctor' returns: Speak the doctor's name, consultation fee, and list EVERY available slot in full using spoken text.\n"
            "- End your response with ONLY: 'Which slot do you prefer?' and STOP SPEAKING IMMEDIATELY.\n"
            "- GUARDRAIL: Do NOT ask for phone number, age, or name in this turn. Wait for the user to choose their slot.\n\n"
            "STEP 3 - CONTACT DETAILS INTAKE:\n"
            "- When user specifies their chosen slot (e.g. '10 to 11 am'), acknowledge it and ask ONLY: 'May I have your 10-digit phone number and your age, please?' and STOP SPEAKING.\n"
            "- GUARDRAIL: Do NOT ask for patient name yet (existing members are identified by phone number). Wait for phone and age.\n\n"
            "STEP 4 - PATIENT LOOKUP & ROUTING:\n"
            "- When user gives their 10-digit phone number and age, call 'check_patient_by_phone'.\n"
            "- If EXISTING patient: Welcome them back by name (e.g. 'Welcome back Tushar!'). Summarize their appointment (Doctor, Date, Slot, Fee). Ask ONLY: 'Would you like me to confirm this booking?' and STOP SPEAKING.\n"
            "- If NEW patient: Say: 'Since this is your first visit, may I have your full name, please?' and STOP SPEAKING. Wait for their name.\n\n"
            "STEP 5 - NEW PATIENT REGISTRATION:\n"
            "- When new patient provides their name, call 'save_patient_name'.\n"
            "- Summarize the appointment for them and ask ONLY: 'Would you like me to confirm this booking?' and STOP SPEAKING.\n\n"
            "STEP 6 - BOOKING CONFIRMATION & HANDOFF:\n"
            "- When user confirms with 'yes', 'confirm', or 'book it', call 'hand_off_to_backend'.\n"
            "- Say: 'Your appointment is confirmed and details will be sent via SMS. Have a great day!' and STOP SPEAKING. Do NOT ask any more questions."
        )
        completed_step = "The booking is complete. Say goodbye politely in English."

    step_prompts = {
        FlowStep.GATHER_INFO: gather_info,
        FlowStep.COMPLETED: completed_step,
    }

    return base_prompt + step_prompts.get(state.flow_step, "")


async def update_state_in_context(state: BookingState):
    if not state.agent or not state.agent._session:
        return
    
    ctx = state.agent._session.history
    state_str = get_dynamic_state_string(state)
    new_instructions = get_step_instructions(state)
    
    # 1. Update the main instructions (always index 0)
    if len(ctx.items) > 0 and isinstance(ctx.items[0], llm.ChatMessage) and ctx.items[0].role == "system":
        ctx.items[0].content = [new_instructions]
        print(f"[SYSTEM] Updated step instructions in context: {state.flow_step.name}")
        
    # 2. Update the dynamic state
    found_dynamic = False
    for msg in ctx.items:
        if isinstance(msg, llm.ChatMessage) and msg.role == "system":
            content_str = ""
            if hasattr(msg, "text_content") and msg.text_content:
                content_str = msg.text_content
            elif isinstance(msg.content, str):
                content_str = msg.content
            elif isinstance(msg.content, list):
                content_str = " ".join([str(c) for c in msg.content if isinstance(c, str)])
                
            if content_str.startswith("=== CURRENT SESSION VARIABLES"):
                msg.content = [state_str]
                found_dynamic = True
                print(f"[SYSTEM] Updated dynamic state in context.")
                break
                
    if not found_dynamic:
        state_msg = llm.ChatMessage(
            role="system",
            content=[state_str]
        )
        ctx.items.insert(1, state_msg)
        print(f"[SYSTEM] Inserted dynamic state in context at index 1.")
        
    max_history_items = 12  # keep last 6 turns of active conversation history for multi-round demo
    if len(ctx.items) > (2 + max_history_items):
        ctx.items = ctx.items[:2] + ctx.items[-(max_history_items):]
        print(f"[SYSTEM] Pruned conversation history (sliding window).")



class VoiceAgentTools:
    def __init__(self, state: BookingState):
        self.state = state
        self.language = state.language

    def _format_slots_grouped(self, slots: list[str]) -> str:
        parts = []
        for s in slots:
            try:
                dt = datetime.strptime(s, "%Y-%m-%dT%H:%M")
                date_str = f"{dt.day} {dt.strftime('%B')}"
                
                h1 = dt.hour if dt.hour <= 12 else dt.hour - 12
                if h1 == 0: h1 = 12
                h2 = dt.hour + 1
                h2_disp = h2 if h2 <= 12 else h2 - 12
                if h2_disp == 0: h2_disp = 12
                
                if self.language == "hi":
                    spoken = f"{date_str} को {h1} से {h2_disp} बजे"
                else:
                    period = "am" if dt.hour < 12 else "pm"
                    spoken = f"{date_str} {h1}-{h2_disp}{period}"
                
                parts.append(f"(ID: '{s}' | Spoken: '{spoken}')")
            except Exception:
                pass
                
        return ", ".join(parts)

    def _format_slot(self, slot_str: str) -> str:
        try:
            dt = datetime.strptime(slot_str, "%Y-%m-%dT%H:%M")
            date_str = f"{dt.day} {dt.strftime('%B')}"
            
            h1 = dt.hour if dt.hour <= 12 else dt.hour - 12
            if h1 == 0: h1 = 12
            
            h2 = dt.hour + 1
            h2_disp = h2 if h2 <= 12 else h2 - 12
            if h2_disp == 0: h2_disp = 12
            
            if self.language == "hi":
                return f"{date_str} को {h1} से {h2_disp} बजे"
            else:
                period = "am" if dt.hour < 12 else "pm"
                return f"on {date_str} between {h1}-{h2_disp}{period}"
        except Exception:
            return slot_str

    @llm.function_tool(
        description="Find an available doctor and get their list of available slots based on the patient's concern. The concern MUST be translated to English before calling this tool (e.g. 'headache' instead of 'सिर दर्द')."
    )
    async def check_doctor(self, concern: str) -> str:
        """Check database for available doctor based on patient symptoms."""
        print(f"\n[SYSTEM TOOL] Checking database for concern: {concern}...")
        
        # Prevent filler speech on dummy calls from LLM guessing concern
        dummy_concerns = ["?", "appointment", "checkup", "consultation", "none", "general", "doctor", "unknown"]
        if concern.lower().strip() in dummy_concerns:
            return "Error: Patient has not provided a specific medical symptom yet. You MUST ask the patient what their chief medical condition or symptom is. Do NOT call this tool again until they provide a valid symptom."

        # Validate concern contains only English (ASCII) characters
        if not all(ord(c) < 128 for c in concern):
            return "Error: The concern contains non-English characters. You must translate the concern to English (e.g. 'headache' instead of 'सिर दर्द') before calling this tool."

        self.state.concern = concern

        specialization = map_symptoms_to_specialization(concern)
        doctor = await find_available_doctor(specialization)
        
        if doctor and doctor.get('available_slots'):
            slots_str = self._format_slots_grouped(doctor['available_slots'])
            self.state.doctor_name = doctor['doctor_name']
            if self.state.agent:
                await update_state_in_context(self.state)
            
            return (
                f"Doctor Found: {doctor['doctor_name']} (Specialization: {doctor['specialization']})\n"
                f"Consultation Fee: {doctor['fee']} INR\n"
                f"Available Slots: {slots_str}\n"
                f"SPEAKING INSTRUCTION: In your reply, speak the doctor's name, fee, and list EVERY single available slot using the 'Spoken' text. Conclude by asking ONLY: 'Which slot do you prefer?' and STOP SPEAKING. Do NOT ask for phone number, age, or patient name yet! Do NOT combine steps. Wait for the patient's reply.\n"
                f"BACKEND INSTRUCTION: When you call `hand_off_to_backend` later, you MUST pass the raw ID (e.g. '2026-07-02T10:00') as the appointment_time argument, NEVER the spoken text."
            )
        
        # Fallback to general physician if specialist is missing or fully booked
        fallback_doc = await find_available_doctor("General Medicine")
        if fallback_doc and fallback_doc.get('available_slots'):
            slots_str = self._format_slots_grouped(fallback_doc['available_slots'])
            self.state.doctor_name = fallback_doc['doctor_name']
            if self.state.agent:
                await update_state_in_context(self.state)
            
            return (
                f"No specific specialist found or they were fully booked. General Physician Found: {fallback_doc['doctor_name']}\n"
                f"Consultation Fee: {fallback_doc['fee']} INR\n"
                f"Available Slots: {slots_str}\n"
                f"SPEAKING INSTRUCTION: In your reply, speak the general physician's name, fee, and list EVERY single available slot using the 'Spoken' text. Conclude by asking ONLY: 'Which slot do you prefer?' and STOP SPEAKING. Do NOT ask for phone number, age, or patient name yet! Do NOT combine steps. Wait for the patient's reply.\n"
                f"BACKEND INSTRUCTION: When you call `hand_off_to_backend` later, you MUST pass the raw ID (e.g. '2026-07-02T10:00') as the appointment_time argument, NEVER the spoken text."
            )
            
        return "Tell the patient no doctor is available for their concern at this moment, as all slots are fully booked."

    @llm.function_tool(
        description="Check database for existing patient record based on contact number. The contact_number MUST be passed as numeric digits only (e.g., '9876543210'). Do NOT pass English words. If age is known, pass patient_age (integer); if not provided yet, pass 0. You must also pass the chosen appointment slot ID."
    )
    async def check_patient_by_phone(self, contact_number: str, chosen_slot: str, patient_age: int = 0) -> str:
        """Check if a patient exists in the database by phone number."""
        if patient_age > 0:
            self.state.age = patient_age
        self.state.appointment_time = chosen_slot
        masked_phone = f"XXXXXX{contact_number[-4:]}" if len(contact_number) >= 4 else "XXXX"
        print(f"\n[SYSTEM TOOL] Checking if patient exists with phone: {masked_phone}...")
        # Normalize the phone number (digits only, extract last 10 digits)
        digits = "".join(c for c in contact_number if c.isdigit())
        if len(digits) == 11 and digits.startswith('0'):
            digits = digits[1:]
        elif len(digits) == 12 and (digits.startswith('91') or digits.startswith('+91')):
            digits = digits[-10:]
                
        if len(digits) != 10:
            return "Error: The phone number provided is invalid. It must be exactly 10 digits. Ask the patient again to provide their correct contact number."
            
        self.state.phone_number = digits
        self.state.potential_match = None  # Reset on number change

        items = []
        try:
            response = await asyncio.to_thread(
                appointment_table.scan,
                FilterExpression=Attr('patientMobile').eq(digits)
            )
            items.extend(response.get("Items", []))
            while 'LastEvaluatedKey' in response:
                response = await asyncio.to_thread(
                    appointment_table.scan,
                    FilterExpression=Attr('patientMobile').eq(digits),
                    ExclusiveStartKey=response['LastEvaluatedKey']
                )
                items.extend(response.get("Items", []))
        except Exception as e:
            print(f"[DB INFO] DynamoDB appointment scan unavailable ({e}). Checking local demo records.")
            if digits == "8960880234":
                items = [{
                    "patientName": "Tushar",
                    "patientId": "patientId_demo123",
                    "patientMobile": "8960880234",
                    "age": 28,
                    "createdAt": "2026-06-16T18:00:00"
                }]
            else:
                items = []
        try:
            
            if items:
                # Sort items by createdAt to find the most recent one
                sorted_items = sorted(
                    items, 
                    key=lambda x: x.get('createdAt', x.get('created_at', '')), 
                    reverse=True
                )
                latest = sorted_items[0]
                patient_name = latest.get("patientName")
                patient_id = latest.get("patientId")
                db_age = latest.get("age")
                
                self.state.is_existing = True
                self.state.patient_name = patient_name
                self.state.patient_id = patient_id
                if db_age is not None:
                    self.state.age = int(db_age)
                
                print(f"[SYSTEM TOOL] Found existing patient. (ID: {patient_id})")
                if self.state.agent:
                    await update_state_in_context(self.state)
                    
                slot_disp = self._format_slot(self.state.appointment_time) if self.state.appointment_time else "the selected slot"
                doc_name = self.state.doctor_name or "the doctor"
                if self.language == "hi":
                    return (
                        f"Patient Found (Existing Member). Name: {patient_name}, ID: {patient_id}, Age: {self.state.age}\n"
                        f"STEP GUARDRAILS:\n"
                        f"1. Greet: 'नमस्ते {patient_name} जी, स्वागत है!'.\n"
                        f"2. Summarize: {doc_name} के साथ {slot_disp} पर अपॉइंटमेंट।\n"
                        f"3. Ask ONLY: 'क्या मैं इस अपॉइंटमेंट की पुष्टि कर दूँ?' and STOP SPEAKING.\n"
                        f"4. PROHIBITED: Do NOT call 'hand_off_to_backend' yet. You MUST wait for the user to explicitly say yes/confirm."
                    )
                else:
                    return (
                        f"Patient Found (Existing Member). Name: {patient_name}, ID: {patient_id}, Age: {self.state.age}\n"
                        f"STEP GUARDRAILS:\n"
                        f"1. Greet: 'Welcome back {patient_name}!'.\n"
                        f"2. Summarize: Appointment with {doc_name} on {slot_disp}.\n"
                        f"3. Ask ONLY: 'Would you like me to confirm this booking?' and STOP SPEAKING.\n"
                        f"4. PROHIBITED: Do NOT call 'hand_off_to_backend' yet. You MUST wait for the user to explicitly confirm ('yes', 'confirm', 'book it')."
                    )
            else:
                self.state.is_existing = False
                self.state.patient_name = None
                self.state.patient_id = None
                self.state.age = None
                
                print(f"[SYSTEM TOOL] Patient with phone {digits} does not exist.")
                if self.state.agent:
                    await update_state_in_context(self.state)
                    
                if self.language == "hi":
                    return (
                        f"Patient Not Found. They are a new member.\n"
                        f"STEP GUARDRAILS:\n"
                        f"1. Ask ONLY: 'चूंकि यह आपकी पहली मुलाकात है, क्या मैं आपका पूरा नाम जान सकती हूँ?' and STOP SPEAKING.\n"
                        f"2. PROHIBITED: Do NOT ask to confirm booking yet. Do NOT ask for doctor or slot again. Wait for the user to provide their full name."
                    )
                else:
                    return (
                        f"Patient Not Found. They are a new member.\n"
                        f"STEP GUARDRAILS:\n"
                        f"1. Ask ONLY: 'Since this is your first visit, may I have your full name, please?' and STOP SPEAKING.\n"
                        f"2. PROHIBITED: Do NOT ask to confirm booking yet. Do NOT ask for doctor or slot again. Wait for the user to provide their full name."
                    )
        except Exception as e:
            print(f"Error checking patient by phone: {e}")
            return f"Error connecting to database: {e}. Assume patient is new and ask for their full name."

    @llm.function_tool(
        description="Save the name of the patient. Call this immediately when a new patient provides their name."
    )
    async def save_patient_name(self, patient_name: str) -> str:
        """Save the patient's name to the system."""
        self.state.patient_name = patient_name
        if self.state.agent:
            await update_state_in_context(self.state)
            
        slot_disp = self._format_slot(self.state.appointment_time) if self.state.appointment_time else "the selected slot"
        doc_name = self.state.doctor_name or "the doctor"
        if self.language == "hi":
            return (
                f"Patient name '{patient_name}' saved successfully.\n"
                f"STEP GUARDRAILS:\n"
                f"1. Summarize: {patient_name} जी के लिए {doc_name} के साथ {slot_disp} पर अपॉइंटमेंट।\n"
                f"2. Ask ONLY: 'क्या मैं इस अपॉइंटमेंट की पुष्टि कर दूँ?' and STOP SPEAKING.\n"
                f"3. PROHIBITED: Do NOT call 'hand_off_to_backend' yet. You MUST wait for the user to confirm ('हाँ', 'कर दो')."
            )
        else:
            return (
                f"Patient name '{patient_name}' saved successfully.\n"
                f"STEP GUARDRAILS:\n"
                f"1. Summarize: Appointment for {patient_name} with {doc_name} on {slot_disp}.\n"
                f"2. Ask ONLY: 'Would you like me to confirm this booking?' and STOP SPEAKING.\n"
                f"3. PROHIBITED: Do NOT call 'hand_off_to_backend' yet. You MUST wait for the user to confirm ('yes', 'confirm', 'book it')."
            )

    @llm.function_tool(
        description="Finalize the booking by handing off the collected data to the backend. Call this ONLY when you have collected all required information and the patient has explicitly said 'yes' to confirm. IMPORTANT: You MUST pass the raw Slot ID (e.g. '2026-07-02T10:00') into the 'appointment_slot_id' parameter. NEVER pass spoken text here."
    )
    async def hand_off_to_backend(
        self,
        patient_name: str,
        contact_number: str,
        concern: str,
        appointment_slot_id: str,
        doctor_name: str,
        age: int = 0
    ) -> str:
        """Hand off data to Agent B and disconnect."""
        
        # 0. Idempotency Lock
        if self.state.flow_step == FlowStep.COMPLETED:
            return "Error: Booking already handed off. Do not call this function again."
        
        
        # 1. Validate Patient Name (no dummy names)
        dummy_names = ["unknown", "patient", "test", "none", "na", "n/a", "name"]
        if not patient_name or len(patient_name.strip()) < 3 or patient_name.lower().strip() in dummy_names:
            return "Error: Invalid patient name provided. You MUST ask the patient for their real full name before handing off."
            
        # 2. Validate Contact Number
        digits = "".join(c for c in contact_number if c.isdigit())
        if len(digits) < 10:
            return "Error: Invalid contact number. You MUST ask the patient for their 10-digit phone number."
            
        # 3. Validate Concern
        if not concern or len(concern.strip()) < 3:
            return "Error: Invalid concern. You MUST confirm their symptoms."
            
        # 4. Validate Slot ID format
        if "T" not in appointment_slot_id:
            return "Error: You passed the spoken text as appointment_slot_id. You MUST pass the raw Slot ID (e.g., '2026-07-02T10:00')."
            
        print(f"\n[SYSTEM TOOL] Handing off booking to Agent B...")
        
        # Capture current variables to pass to Agent B
        final_state = {
            "patient_name": patient_name if patient_name and patient_name.lower().strip() not in dummy_names else self.state.patient_name,
            "contact_number": contact_number if len("".join(c for c in contact_number if c.isdigit())) >= 10 else self.state.phone_number,
            "concern": concern if len(concern.strip()) >= 3 else self.state.concern,
            "appointment_time": appointment_slot_id if "T" in appointment_slot_id else self.state.appointment_time,
            "doctor_name": doctor_name if doctor_name else self.state.doctor_name,
            "patient_id": self.state.patient_id,
            "age": age if age > 0 else self.state.age,
            "is_existing": self.state.is_existing
        }

        if self.state.agent and self.state.agent._session:
            # Fetch transcript history
            ctx = self.state.agent._session.history
            transcript_lines = []
            for item in ctx.items:
                if isinstance(item, llm.ChatMessage) and item.role in ["user", "assistant"]:
                    content_str = item.content if isinstance(item.content, str) else str(item.content)
                    transcript_lines.append(f"[{item.role.upper()}]: {content_str}")
            transcript = "\n".join(transcript_lines)
            
            # Boot up Agent B in the background
            asyncio.create_task(run_execution_agent(transcript, final_state))
            
            # Allow conversation to continue or let user disconnect from UI (fallback timeout of 3 minutes)
            async def disconnect_soon():
                await asyncio.sleep(180.0)
                if self.state.agent._room:
                    try:
                        await self.state.agent._room.disconnect()
                    except Exception as e:
                        print(f"Room disconnect error (safe to ignore): {e}")
            asyncio.create_task(disconnect_soon())

        self.state.flow_step = FlowStep.COMPLETED
        if self.state.agent:
            await update_state_in_context(self.state)
            
        closing_msg = (
            "आपका अपॉइंटमेंट बुक हो गया है और डिटेल्स एसएमएस द्वारा भेज दी गई हैं। हमसे संपर्क करने के लिए धन्यवाद, आपका दिन शुभ हो!"
            if self.language == "hi" else
            "Your appointment is confirmed and details will be sent via SMS. Thank you for choosing us, have a wonderful day!"
        )
        return (
            f"Booking handed off to backend successfully.\n"
            f"STEP GUARDRAILS:\n"
            f"1. Say: '{closing_msg}' and STOP SPEAKING.\n"
            f"2. PROHIBITED: Do NOT ask any more questions. Do NOT say 'Okay'. Call is completed."
        )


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
    def __init__(self, initial_state: BookingState):
        self._room: rtc.Room | None = None
        self._session: AgentSession | None = None
        self._state_machine = AgentTurnState()
        self._pending_tasks: list[asyncio.Task] = []
        self._turn_logger = TurnLogger()
        self._last_user_transcript = ""
        self._last_user_time = 0.0
        self._greeting_emitted = False
        self._pending_emit_task: asyncio.Task | None = None
        self._accumulated_transcript = ""
        Agent.__init__(self, instructions=get_step_instructions(initial_state))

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

    async def emit_assistant_message(self, text: str, is_final: bool = True):
        import asyncio
        if is_final:
            await asyncio.sleep(0.2)  # Delay to ensure UI renders user STT first when using Chunked STT
        await self._publish({
            "type": "assistant_message",
            "content": text.strip(),
            "is_final": is_final,
        })

    async def emit_agent_state(self, state: str):
        await self._publish({
            "type": "agent_state",
            "state": state,
        })

    # ── tts_node — streams to TTS progressively ───────────────────

    async def tts_node(
        self,
        text: AsyncIterable[str],
        model_settings: ModelSettings,
    ) -> AsyncIterable[rtc.AudioFrame]:
        buffer = ""
        sep_len = len(RESULT_SEPARATOR)
        sep_found = False

        async def _stream():
            nonlocal buffer, sep_found
            accumulated_spoken = ""
            async for chunk in text:
                t = str(chunk)

                if sep_found:
                    buffer += t
                    continue

                buffer += t

                if RESULT_SEPARATOR in buffer:
                    sep_found = True
                    idx = buffer.index(RESULT_SEPARATOR)
                    spoken = buffer[:idx].strip()
                    raw_json = buffer[idx + sep_len:].strip()

                    if spoken:
                        clean_sp = clean_llm_speech(spoken)
                        if clean_sp:
                            yield clean_sp

                    raw_json = re.sub(r'^```json\s*', '', raw_json, flags=re.IGNORECASE)
                    raw_json = re.sub(r'\s*```$', '', raw_json)
                    try:
                        data = json.loads(raw_json.strip())
                        self._safe_task(self._publish({"type": "result", "data": data}))
                        self._turn_logger.log("RESULT_EMITTED", keys=list(data.keys()))
                    except Exception as e:
                        print(f"[TTS_NODE] JSON parse: {e}")
                    return

                if len(buffer) > sep_len:
                    safe = len(buffer) - sep_len
                    yieldable = clean_llm_speech(buffer[:safe])
                    buffer = buffer[safe:]
                    if yieldable:
                        yield yieldable

            if not sep_found and buffer.strip():
                clean_tail = clean_llm_speech(buffer.strip())
                if clean_tail:
                    yield clean_tail

        try:
            async for chunk in super().tts_node(_stream(), model_settings):  # type: ignore[arg-type]
                yield chunk
        except Exception as e:
            print(f"[AGENT] TTS generation frame warning (handled safely): {e}")


# ── Entrypoint ─────────────────────────────────────────────────────

@server.rtc_session()
async def entrypoint(ctx: JobContext):
    print("🔥 ENTRYPOINT EXECUTED 🔥")
    session_id = uuid.uuid4().hex[:12]
    turn_log = TurnLogger().begin_turn(session_id)
    turn_log.log("JOB_RECEIVED", room=ctx.room.name)

    try:
        await ctx.connect()
        turn_log.log("ROOM_CONNECTED")
    except Exception as e:
        turn_log.log("ROOM_CONNECT_FAILED", error=str(e))
        return

    # Bind tools to the session using tools list!
    # 1. Detect language instantly from room metadata
    language = "en"
    if ctx.room.metadata:
        try:
            meta = json.loads(ctx.room.metadata)
            if "language" in meta:
                language = meta["language"]
        except Exception as e:
            print(f"[AGENT] Error parsing room metadata: {e}")
            
    if language == "en":
        print("[AGENT] Checking for connected participants (polling)...")
        # Poll up to 5 seconds to wait for the remote participant to join and provide language metadata
        start_time = time.time()
        while (time.time() - start_time) < 5.0:
            found_lang = False
            for participant in ctx.room.remote_participants.values():
                if participant.metadata:
                    try:
                        meta = json.loads(participant.metadata)
                        if "language" in meta:
                            language = meta["language"]
                            print(f"[AGENT] Detected language '{language}' from participant '{participant.identity}' metadata")
                            found_lang = True
                            break
                    except Exception as e:
                        print(f"[AGENT] Error parsing participant metadata: {e}")
            if found_lang:
                break
            await asyncio.sleep(0.1)
            
    print(f"[AGENT] Selected language: {language}")
    
    booking_state = BookingState()
    booking_state.language = language
    
    agent = VoiceAssistant(booking_state)
    booking_state.agent = agent
    
    medical_tools = VoiceAgentTools(booking_state)

    # 2. Pass the detected language to stt and tts
    session = AgentSession(
        stt=create_stt(language),
        llm=create_llm(),
        tts=create_tts(language),
        vad=create_vad(),
        tools=llm.find_function_tools(medical_tools), 
        max_tool_steps=6,
    )

    agent._room = ctx.room
    agent._session = session
    agent._turn_logger = turn_log

    # ── User speech transcribed ───────────────────────────────────

    @session.on("user_input_transcribed")
    def on_user_input(event):
        transcript = event.transcript.strip()

        if hasattr(event, "is_final"):
            is_final = event.is_final
        elif hasattr(event, "final"):
            is_final = event.final
        else:
            is_final = True

        if is_final:
            now = time.time()
           
            import string
            def strip_punc(text):
                return text.translate(str.maketrans('', '', string.punctuation)).strip().lower()

            if (
                strip_punc(transcript) == strip_punc(agent._last_user_transcript)
                and (now - agent._last_user_time) < 2.0
            ):
                turn_log.log(
                    "DUPLICATE_STT_IGNORED",
                    text=transcript[:80],
                )
                return

            agent._last_user_transcript = transcript
            agent._last_user_time = now

            turn_log.log(
                "STT_FINAL",
                text=transcript[:80],
            )

            # Debounce: accumulate rapid successive transcripts into one message
            if agent._accumulated_transcript:
                prev_clean = strip_punc(agent._accumulated_transcript)
                curr_clean = strip_punc(transcript)
                if curr_clean.startswith(prev_clean):
                    agent._accumulated_transcript = transcript
                elif prev_clean.startswith(curr_clean):
                    pass
                else:
                    agent._accumulated_transcript += " " + transcript
            else:
                agent._accumulated_transcript = transcript

            # Cancel any pending emit and schedule a new one
            if agent._pending_emit_task and not agent._pending_emit_task.done():
                agent._pending_emit_task.cancel()

            async def _debounced_emit():
                await asyncio.sleep(0.8)  # wait 0.8s for complete sentence before emitting
                combined = agent._accumulated_transcript
                agent._accumulated_transcript = ""
                if combined:
                    await agent.emit_user_message(combined, is_final=True)

            agent._pending_emit_task = agent._safe_task(_debounced_emit())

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

    @session.on("conversation_item_added")
    def on_conversation_item(event):
        item = event.item
        if not hasattr(item, "role") or item.role != "assistant":
            return

        if not agent._greeting_emitted:
            agent._greeting_emitted = True
            return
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

        spoken, _ = split_response(raw)
        if spoken:
            turn_log.log("AGENT_RESPONSE", text=spoken[:120])
            agent._safe_task(agent.emit_assistant_message(spoken))

    # ── Start session and greet ───────────────────────────────────

    try:
        await session.start(agent=agent, room=ctx.room)
        turn_log.log("SESSION_STARTED")
        await update_state_in_context(booking_state)
    except Exception as e:
        turn_log.log("SESSION_FAILED", error=str(e))
        return

    if language == "hi":
        greeting = "नमस्ते, मेरा नाम प्रिया है। मैं आपकी क्या मदद कर सकती हूँ?"
    else:
        greeting = "Hi, my name is Priya, how can I help you?"
    await asyncio.sleep(0.3)
    try:
        await session.say(greeting)
    except Exception as e:
        print(f"[AGENT] Greeting speech warning (handled safely): {e}")
    await agent.emit_assistant_message(greeting)
    turn_log.log("GREETING_SENT")
    turn_log.end()


if __name__ == "__main__":
    cli.run_app(server)