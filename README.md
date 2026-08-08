# AlgoFlow AI Voice Assistant (Healthcare)

An intelligent, real-time bilingual voice assistant designed to automate hospital receptionist workflows. "Priya", our AI agent, seamlessly converses with patients in English and Hindi, understands their symptoms, automatically maps them to the correct medical specialization, and handles end-to-end appointment bookings. 

Built with state-of-the-art WebRTC and LLM technologies, the system provides ultra-low latency voice interactions and dynamically reads/writes from the database to give patients real-time slot availability.

## 🚀 Key Innovations & Advantages

*   **Real-Time, Low-Latency Voice (WebRTC):** Powered by LiveKit, the architecture avoids the traditional "record and send" lag, allowing for natural, interruptible, and real-time voice conversations.
*   **Bilingual & Context-Aware:** Capable of speaking and understanding English and Hindi (Devanagari). It seamlessly handles context switching and transliterations for Indian names and local terms.
*   **Intelligent Symptom-to-Specialization Routing:** Patients don't need to know which doctor they need. They just describe their problem (e.g., "my chest hurts"), and the LLM accurately maps the symptoms to the correct specialty (e.g., "Cardiologist").
*   **Best-in-Class AI Stack:** 
    *   **STT (Speech-to-Text):** Deepgram for fast, accurate transcriptions.
    *   **LLM (Reasoning & Conversation):** OpenAI / Groq for rapid decision-making and empathetic conversational responses.
    *   **VAD (Voice Activity Detection):** Silero for precise voice endpointing and barge-in support.
    *   **TTS (Text-to-Speech):** Sarvam / Google for highly natural, localized voice synthesis.
*   **Dynamic Database Integration:** Integrated directly with AWS DynamoDB. It queries live availability slots based on the matched doctor and inserts confirmed bookings and new patient profiles on the fly.
*   **Modern, Responsive Frontend:** A beautiful React + Tailwind + Framer Motion frontend that uses `livekit-client` to display real-time transcriptions, connection states, and session variables alongside the voice call.

## 🏗️ Architecture

The project is split into three main components:

1.  **Python Backend Agent (`/Algoflow_python_agent`):** The core intelligence brain. Connects to the LiveKit server, orchestrates the AI plugins (STT, LLM, TTS, VAD), and runs the state-machine for the booking flow (greeting -> symptom gathering -> matching -> slot checking -> booking -> handoff).
2.  **React Frontend (`/new_frontend`):** A modern, Vite-powered web interface where the user can initiate the voice call. Includes visual feedback for mic activity and real-time chat bubbles.
3.  **Database Integration:** Uses `boto3` to interface with DynamoDB tables (`doctor_table`, `appointment_table`) to persist and retrieve state.

## ⚙️ Prerequisites

*   Python 3.11+
*   Node.js 18+ (for frontend)
*   [LiveKit Cloud](https://livekit.io/) Project (or self-hosted server)
*   API Keys: OpenAI, Deepgram, Groq, AWS Credentials (for DynamoDB)

## 🛠️ Quick Start

### 1. Backend Setup

```bash
cd Algoflow_python_agent
# Set up virtual environment and install dependencies
python -m venv .venv
source .venv/bin/activate  # Or .venv\Scripts\activate on Windows
pip install -r requirements.txt

# Create your .env file
cp .env.example .env 
# Add your LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, DEEPGRAM_API_KEY, OPENAI_API_KEY, etc.

# Run the agent
python agent.py start
```

### 2. Frontend Setup

```bash
cd new_frontend
# Install dependencies
npm install

# Run the development server
npm run dev
```

## 🧠 How the Agent Flow Works

1.  **Greeting:** The VAD detects user presence and greets them.
2.  **Symptom Elicitation:** Asks for the main concern.
3.  **Specialization Mapping (Tool Call):** AI uses internal mapping logic to find the appropriate doctor based on the symptom.
4.  **Availability Check (Tool Call):** Queries DynamoDB for the doctor's available slots.
5.  **Slot Negotiation:** Speaks the available slots to the patient and confirms their choice.
6.  **Patient Verification (Tool Call):** Looks up patient history via phone number.
7.  **Finalization & Hand-off:** Saves the appointment into DynamoDB, finalizes the session, and triggers a graceful shutdown of the conversational loop.

---
*Developed by the AlgoFlow Team.*
