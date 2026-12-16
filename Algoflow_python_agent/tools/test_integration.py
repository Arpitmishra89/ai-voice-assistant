import sys
import os
import asyncio
import json

# Add the parent directory of 'tools' to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import BookingState, VoiceAgentTools
from database.dynamodb import appointment_table, doctor_table
from execution_agent import ExecutionTools

async def run_tests():
    state = BookingState()
    state.language = "en"
    tools = VoiceAgentTools(state)
    
    print("==================================================")
    print("TEST 1: Check existing patient lookup")
    print("==================================================")
    exist_response = await tools.check_patient_by_phone("8960880234", "2026-07-02T10:00", 28)
    print(f"Lookup for 8960880234:\n{exist_response}")
    assert state.is_existing is True, "Should have found patient Tushar!"
    assert state.patient_name == "Tushar", "Patient name should be Tushar!"
    
    print("\n==================================================")
    print("TEST 2: Check new patient lookup")
    print("==================================================")
    new_response = await tools.check_patient_by_phone("9999999999", "2026-07-02T10:00", 25)
    print(f"Lookup for 9999999999:\n{new_response}")
    assert state.is_existing is False, "Should not have found any patient for 9999999999!"
    assert state.age == 25, "Age should be preserved for new patients!"
    
    print("\n==================================================")
    print("TEST 3: Finding an available doctor by concern")
    print("==================================================")
    doctor_response = await tools.check_doctor("I have chest pain")
    print(f"Doctor Availability Response:\n{doctor_response}")
    
    # Get initial slot counts for doctor
    doc_scan = doctor_table.scan()
    dr_ramesh = [d for d in doc_scan["Items"] if d["doctor_name"] == "Dr. Ramesh Kumar"][0]
    initial_slots = len(dr_ramesh["available_slots"])
    print(f"\nDr. Ramesh Kumar's initial slots count: {initial_slots} ({dr_ramesh['available_slots']})")
    
    print("\n==================================================")
    print("TEST 4: Booking appointment via ExecutionTools")
    print("==================================================")
    booking_time = dr_ramesh["available_slots"][0]
    print(f"Booking slot: {booking_time}")
    
    exec_tools = ExecutionTools({"doctor_name": "Dr. Ramesh Kumar"})
    book_response = await exec_tools.commit_booking_to_db(
        patient_name="Tushar",
        contact_number="8960880234",
        concern="Routine Cardiology Checkup",
        appointment_time=booking_time,
        doctor_name="Dr. Ramesh Kumar",
        patient_id=state.patient_id,
    )
    print(f"Booking output: {book_response}")
    
    # Verify doctor slot was removed
    doc_scan_after = doctor_table.scan()
    dr_ramesh_after = [d for d in doc_scan_after["Items"] if d["doctor_name"] == "Dr. Ramesh Kumar"][0]
    print(f"Dr. Ramesh Kumar's slots count after booking: {len(dr_ramesh_after['available_slots'])} ({dr_ramesh_after['available_slots']})")
    assert len(dr_ramesh_after["available_slots"]) == initial_slots - 1, "Slot should have been removed!"
    
    print("\n==================================================")
    print("TEST 5: Verify schema fields in sahaiAppointments")
    print("==================================================")
    # Check the latest appointment in DynamoDB
    appt_scan = appointment_table.scan()
    # Find our newly created appointment (filter by reason/concern)
    our_appt = [a for a in appt_scan["Items"] if a.get("reason") == "Routine Cardiology Checkup"][0]
    
    print("Stored Item in DynamoDB:")
    for key, val in sorted(our_appt.items()):
        print(f"  - {key}: {val}")
        
    # Verify exact schema keys
    expected_keys = [
        "appointmentId", "appointmentDate", "appointmentTime", 
        "patientId", "patientName", "patientMobile", 
        "doctorId", "doctorName", "doctorDepartment", "reason", 
        "appointmentType", "status", "priority", "consultationMode", 
        "createdAt", "updatedAt", "createdBy", "updatedBy"
    ]
    
    print("\nChecking fields:")
    missing_keys = []
    for k in expected_keys:
        if k not in our_appt:
            missing_keys.append(k)
            print(f"  [MISSING] Missing field: {k}")
        else:
            print(f"  [OK] {k}: {our_appt[k]}")
            
    if not missing_keys:
        print("\n[SUCCESS] ALL 18 FIELDS CORRESPOND PERFECTLY TO THE PRODUCTION SCHEMA!")
    else:
        print(f"\n[FAIL] Missing {len(missing_keys)} fields!")

if __name__ == "__main__":
    asyncio.run(run_tests())
