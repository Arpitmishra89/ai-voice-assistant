import asyncio
import json
import uuid
from datetime import datetime, timezone
from livekit.agents import llm
from livekit.plugins.groq import LLM as GroqLLM
from database.dynamodb import doctor_table, appointment_table

class ExecutionTools:
    def __init__(self, final_state: dict):
        self.final_state = final_state

    @llm.function_tool(
        description="Save the final appointment details to the database after validating the transcript."
    )
    async def commit_booking_to_db(
        self, 
        patient_name: str, 
        contact_number: str,
        concern: str, 
        appointment_time: str, 
        doctor_name: str,
        patient_id: str | None = None,
        age: int = 0
    ) -> str:
        """Finalize and save appointment booking to database."""
        print(f"\n[AGENT B] Committing appointment to DynamoDB for {patient_name}...")
        
        # 1. Match doctor name to database records
        matched_doctor = None
        p_doc_clean = doctor_name.lower().replace("डॉ.", "").replace("dr.", "").strip()
        try:
            doctors = []
            response = await asyncio.to_thread(doctor_table.scan)
            doctors.extend(response.get("Items", []))
            while 'LastEvaluatedKey' in response:
                response = await asyncio.to_thread(doctor_table.scan, ExclusiveStartKey=response['LastEvaluatedKey'])
                doctors.extend(response.get("Items", []))
            for d in doctors:
                d_name = d.get("doctor_name", "").lower()
                if (d_name == p_doc_clean or 
                    p_doc_clean in d_name or 
                    d_name in p_doc_clean or 
                    ("सुमित" in p_doc_clean and "sumit" in d_name) or
                    ("sumit" in p_doc_clean and "sumit" in d_name)):
                    matched_doctor = d
                    break
        except Exception as scan_err:
            print(f"[AGENT B] Error scanning doctors: {scan_err}")

        if not matched_doctor:
            print(f"[AGENT B ERROR] Could not find doctor matching {doctor_name}")
            return "Error: Could not find doctor."

        # 2. Extract digits for contact number
        digits = "".join(c for c in contact_number if c.isdigit())
        if len(digits) > 10:
            digits = digits[-10:]
        # 3. Find the doctor slot and remove it from availability
        matched_slot = None
        available_slots = matched_doctor.get("available_slots", [])
        
        # Attempt loose matching on the time format
        for slot in available_slots:
            if slot == appointment_time:
                matched_slot = slot
                break
            
            # Simple fallback check if date/hour matches
            if appointment_time[:13] in slot:
                matched_slot = slot
                break

        if matched_slot:
            success = False
            for attempt in range(3):
                try:
                    # 1. Fetch latest with ConsistentRead
                    response = await asyncio.to_thread(
                        doctor_table.get_item,
                        Key={"doctor_id": matched_doctor["doctor_id"]},
                        ConsistentRead=True
                    )
                    latest_doctor = response.get("Item")
                    if not latest_doctor:
                        break
                        
                    current_slots = latest_doctor.get("available_slots", [])
                    if matched_slot not in current_slots:
                        print(f"[AGENT B ERROR] Slot {matched_slot} was already taken by someone else!")
                        return "Error: The selected slot was just booked by someone else."
                        
                    slot_index = current_slots.index(matched_slot)
                    is_available = len(current_slots) > 1
                    
                    # 2. Update with ConditionExpression
                    await asyncio.to_thread(
                        doctor_table.update_item,
                        Key={"doctor_id": matched_doctor["doctor_id"]},
                        UpdateExpression=f"REMOVE available_slots[{slot_index}] SET is_available = :avail",
                        ConditionExpression=f"available_slots[{slot_index}] = :expected_slot",
                        ExpressionAttributeValues={
                            ":avail": is_available,
                            ":expected_slot": matched_slot
                        }
                    )
                    success = True
                    print(f"[AGENT B] Successfully updated doctor {doctor_name} availability (Atomic).")
                    break
                except Exception as e:
                    print(f"[AGENT B] Race condition detected on attempt {attempt+1}, retrying... ({e})")
                    
            if not success:
                return "Error: Could not secure the appointment slot due to high traffic."
        else:
            print(f"[AGENT B WARNING] Could not match slot '{appointment_time}' in doctor's available list.")

        # 4. Split slot timestamp (e.g. "2026-07-02T10:00") into Date and Time
        slot_time = matched_slot if matched_slot else appointment_time
        date_part, time_part = "", ""
        if "T" in slot_time:
            parts = slot_time.split("T")
            date_part = parts[0]
            time_part = parts[1][:5]
        elif " " in slot_time:
            parts = slot_time.split(" ")
            date_part = parts[0]
            time_part = parts[1][:5]
            
        # 5. Resolve Patient ID
        resolved_patient_id = patient_id if patient_id else f"patientId_{uuid.uuid4().hex[:12]}"
        
        # 6. Write the new appointment
        now_iso = datetime.now(timezone.utc).isoformat()
        new_record = {
            "appointmentId": f"appointmentId_{uuid.uuid4().hex[:12]}",
            "appointmentDate": date_part,
            "appointmentTime": time_part,
            "patientId": resolved_patient_id,
            "patientName": patient_name,
            "patientMobile": digits,
            "doctorId": matched_doctor["doctor_id"],
            "doctorName": matched_doctor["doctor_name"],
            "doctorDepartment": matched_doctor["specialization"],
            "reason": concern,
            "appointmentType": "opd",
            "status": "confirmed",
            "priority": "normal",
            "consultationMode": "Physical",
            "createdAt": now_iso,
            "updatedAt": now_iso,
            "createdBy": "system_execution_agent",
            "updatedBy": "system_execution_agent",
            "age": age if age > 0 else 30 # default if missing
        }
            
        try:
            await asyncio.to_thread(appointment_table.put_item, Item=new_record)
            print(f"\n--- [AGENT B] SUCCESS: APPOINTMENT STORED ---")
            print(f"Record: {new_record}\n")
            return "SUCCESS"
        except Exception as e:
            print(f"[AGENT B] Error saving appointment to DynamoDB: {e}")
            # COMPENSATING TRANSACTION: Rollback slot removal
            if matched_slot:
                print(f"[AGENT B] Initiating compensating transaction: rolling back slot removal for '{matched_slot}'")
                try:
                    await asyncio.to_thread(
                        doctor_table.update_item,
                        Key={"doctor_id": matched_doctor["doctor_id"]},
                        UpdateExpression="SET available_slots = list_append(if_not_exists(available_slots, :empty_list), :slot), is_available = :avail",
                        ExpressionAttributeValues={
                            ":empty_list": [],
                            ":slot": [matched_slot],
                            ":avail": True
                        }
                    )
                    print(f"[AGENT B] Compensating transaction successful. Ghost slot prevented.")
                except Exception as rollback_e:
                    print(f"[AGENT B] CRITICAL: Compensating transaction failed. Ghost slot created! {rollback_e}")
            return "ERROR"

async def run_execution_agent(transcript: str, final_state: dict):
    print("\n--- [AGENT B] Booting Execution Agent ---")
    
    import os
    exec_model_name = os.getenv("EXECUTION_MODEL", "gpt-oss-120b")
    agent_llm = GroqLLM(model=exec_model_name, temperature=0.1)
    exec_tools = ExecutionTools(final_state)
    tools = llm.find_function_tools(exec_tools)
    
    prompt = f"""You are a background execution agent.
Your job is to read the transcript of a completed voice call and verify if the user successfully confirmed the appointment booking.

RULES:
1. Review the TRANSCRIPT to confirm that the user agreed to the booking (e.g. saying "yes", "book it", "okay").
2. Ensure you extract the final parameters the user agreed to. If the user changed their mind about the time slot or doctor during the call, use the FINAL agreed-upon details.
3. If they confirmed the booking, call 'commit_booking_to_db' with the final validated details.
4. If the user retracted their booking or explicitly cancelled it at the very end of the transcript, do nothing and return a simple "Cancelled" message.

PROPOSED STATE DETAILS (Use these as a base, but verify against transcript):
{json.dumps(final_state, indent=2)}

TRANSCRIPT OF CALL:
{transcript}
"""
    context = llm.ChatContext()
    context.items.append(llm.ChatMessage(role="system", content=[prompt]))
    
    try:
        # Wrap stream collection in a 30 second timeout to prevent infinite hanging
        stream = agent_llm.chat(
            chat_ctx=context,
            tools=tools
        )
        response = await asyncio.wait_for(stream.collect(), timeout=30.0)
        
        for tc in response.tool_calls:
            if tc.name == "commit_booking_to_db":
                args = tc.arguments
                if isinstance(args, str):
                    args = json.loads(args)
                    
                safe_keys = ["patient_name", "contact_number", "concern", "appointment_time", "doctor_name", "patient_id", "age"]
                safe_args = {k: v for k, v in args.items() if k in safe_keys}
                await exec_tools.commit_booking_to_db(**safe_args)
                
        print(f"[AGENT B] Processed. LLM output attached.")
    except Exception as e:
        print(f"[AGENT B] Failure running execution agent: {e}")
