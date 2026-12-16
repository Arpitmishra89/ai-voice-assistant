import asyncio
import os
import sys

# Add the parent directory of 'tools' (i.e. 'Algoflow_python_agent') to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.specialization_mapper import map_symptoms_to_specialization
from tools.doctor_tools import find_available_doctor


async def main():
    user_text = "I have chest pain."
    specialization = map_symptoms_to_specialization(user_text)
    doctor = await find_available_doctor(specialization)
    print(doctor)


if __name__ == "__main__":
    asyncio.run(main())
