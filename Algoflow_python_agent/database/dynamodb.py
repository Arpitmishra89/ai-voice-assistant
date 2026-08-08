import boto3

dynamodb = boto3.resource(
    "dynamodb",
    region_name="ap-southeast-1"
)

doctor_table = dynamodb.Table("Doctors")
appointment_table = dynamodb.Table("sahaiAppointments")
