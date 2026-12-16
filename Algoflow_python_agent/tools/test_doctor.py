import asyncio
import os
import sys

# Add the parent directory of 'tools' (i.e. 'Algoflow_python_agent') to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.doctor_tools import find_available_doctor


async def main():
    doctor = await find_available_doctor("Orthopedics")
    print(doctor)


if __name__ == "__main__":
    asyncio.run(main())
