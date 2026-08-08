import sys
import os
import uuid

# Add the parent directory of 'database' to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.dynamodb import doctor_table

doctors_data = [
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Ramesh Kumar",
        "specialization": "Cardiology",
        "is_available": True,
        "available_slots": ["2026-07-02T10:00", "2026-07-02T11:00", "2026-07-02T14:00"],
        "consultation_fee": "600"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Priya Sharma",
        "specialization": "Dermatology",
        "is_available": True,
        "available_slots": ["2026-07-02T09:30", "2026-07-02T10:30", "2026-07-02T15:00"],
        "consultation_fee": "500"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Tushar Mehta",
        "specialization": "Orthopedics",
        "is_available": True,
        "available_slots": ["2026-07-02T11:00", "2026-07-02T12:00", "2026-07-02T16:00"],
        "consultation_fee": "700"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Vivek Anand",
        "specialization": "Neurology",
        "is_available": True,
        "available_slots": ["2026-07-03T10:00", "2026-07-03T11:00", "2026-07-03T14:00"],
        "consultation_fee": "800"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Neha Goel",
        "specialization": "Ophthalmology",
        "is_available": True,
        "available_slots": ["2026-07-02T09:00", "2026-07-02T11:30"],
        "consultation_fee": "450"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Vikram Malhotra",
        "specialization": "ENT",
        "is_available": True,
        "available_slots": ["2026-07-02T10:00", "2026-07-02T13:00", "2026-07-02T15:00"],
        "consultation_fee": "500"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Shalini Sen",
        "specialization": "Gynecology",
        "is_available": True,
        "available_slots": ["2026-07-02T11:00", "2026-07-02T12:00", "2026-07-02T16:30"],
        "consultation_fee": "600"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Amit Verma",
        "specialization": "Psychiatry",
        "is_available": True,
        "available_slots": ["2026-07-03T09:00", "2026-07-03T11:00", "2026-07-03T15:00"],
        "consultation_fee": "750"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Rohan Joshi",
        "specialization": "Pediatrics",
        "is_available": True,
        "available_slots": ["2026-07-02T10:00", "2026-07-02T12:30", "2026-07-02T14:00"],
        "consultation_fee": "500"
    },
    {
        "doctor_id": f"doctorId_{uuid.uuid4().hex[:12]}",
        "doctor_name": "Dr. Sumit Singh",
        "specialization": "General Medicine",
        "is_available": True,
        "available_slots": ["2026-07-02T09:00", "2026-07-02T10:00", "2026-07-02T11:00", "2026-07-02T12:00"],
        "consultation_fee": "400"
    }
]

def seed_database():
    print(f"Starting seed process for 'Doctors' table...")
    with doctor_table.batch_writer() as batch:
        for doc in doctors_data:
            print(f"Adding doctor: {doc['doctor_name']} ({doc['specialization']})")
            batch.put_item(Item=doc)
    print("Database seeding completed successfully!")

if __name__ == "__main__":
    seed_database()
