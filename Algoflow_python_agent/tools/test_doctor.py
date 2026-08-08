import sys
import os
# Add the parent directory of 'tools' (i.e. 'Algoflow_python_agent') to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.doctor_tools import find_available_doctor

doctor = find_available_doctor("Orthopedics")

print(doctor)