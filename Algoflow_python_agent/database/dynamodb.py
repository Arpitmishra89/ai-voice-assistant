import os
import boto3
from dotenv import load_dotenv

# Ensure .env is loaded regardless of import order
load_dotenv()

aws_region = os.getenv("AWS_REGION", "ap-southeast-1")
aws_access_key = os.getenv("AWS_ACCESS_KEY_ID")
aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
aws_session_token = os.getenv("AWS_SESSION_TOKEN")

boto_kwargs = {"region_name": aws_region}
if aws_access_key and aws_secret_key:
    boto_kwargs["aws_access_key_id"] = aws_access_key
    boto_kwargs["aws_secret_access_key"] = aws_secret_key
    if aws_session_token:
        boto_kwargs["aws_session_token"] = aws_session_token

dynamodb = boto3.resource("dynamodb", **boto_kwargs)

doctor_table = dynamodb.Table(os.getenv("DYNAMODB_DOCTORS_TABLE", "Doctors"))
appointment_table = dynamodb.Table(os.getenv("DYNAMODB_APPOINTMENTS_TABLE", "sahaiAppointments"))

