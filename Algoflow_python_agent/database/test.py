from database.dynamodb import doctor_table

response = doctor_table.scan()

print(response["Items"])