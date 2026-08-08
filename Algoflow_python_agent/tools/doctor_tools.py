import asyncio
from database.dynamodb import doctor_table


async def find_available_doctor(specialization: str):
    doctors = []
    response = await asyncio.to_thread(doctor_table.scan)
    doctors.extend(response.get("Items", []))
    while 'LastEvaluatedKey' in response:
        response = await asyncio.to_thread(doctor_table.scan, ExclusiveStartKey=response['LastEvaluatedKey'])
        doctors.extend(response.get("Items", []))

    matching_doctors = [
        doctor for doctor in doctors
        if doctor.get("specialization", "").lower() == specialization.lower()
        and doctor.get("is_available", False)
        and len(doctor.get("available_slots", [])) > 0
    ]

    if not matching_doctors:
        return None

    doctor = matching_doctors[0]

    return {
        "doctor_id": doctor["doctor_id"],
        "doctor_name": doctor["doctor_name"],
        "specialization": doctor["specialization"],
        "available_slots": doctor["available_slots"],  # <-- Return all available slots
        "fee": doctor.get("consultation_fee", "N/A")    # <-- Graceful fallback if fee is missing
    }
