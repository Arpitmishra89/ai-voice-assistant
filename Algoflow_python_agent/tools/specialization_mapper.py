def map_symptoms_to_specialization(symptoms: str):
    symptoms = symptoms.lower()

    # Cardiology
    if any(keyword in symptoms for keyword in [
        "chest pain", "heart", "palpitations", "blood pressure", "dizziness",
        "dil", "chhati", "bp", "दिल", "छाती", "धड़कन", "बीपी", "सीने में दर्द"
    ]):
        return "Cardiology"

    # Dermatology
    if any(keyword in symptoms for keyword in [
        "rash", "skin", "itching", "acne", "allergy",
        "twacha", "khujli", "allergy", "त्वचा", "खुजली", "एलर्जी", "दाने"
    ]):
        return "Dermatology"

    # Orthopedics
    if any(keyword in symptoms for keyword in [
        "knee pain", "bone", "fracture", "joint pain", "back pain",
        "haddi", "ghutna", "peeth", "हड्डी", "घुटने का दर्द", "पीठ दर्द", "फ्रैक्चर"
    ]):
        return "Orthopedics"

    # Neurology
    if any(keyword in symptoms for keyword in [
        "migraine", "headache", "seizure", "stroke",
        "sar dard", "सिर दर्द", "दौरा", "लकवा"
    ]):
        return "Neurology"

    # Eye / Ophthalmology
    if any(keyword in symptoms for keyword in [
        "blurred vision", "eye pain", "vision", "redness",
        "aankh", "aankhon", "धुंधला", "आँख का दर्द", "आँखें"
    ]):
        return "Ophthalmology"

    # ENT (Ear, Nose, Throat)
    if any(keyword in symptoms for keyword in [
        "ear", "nose", "throat", "cough", "cold", "hearing",
        "kaan", "naak", "gala", "khansi", "sardi", "कान", "नाक", "गला", "खांसी", "जुकाम"
    ]):
        return "ENT"

    # Gynecology
    if any(keyword in symptoms for keyword in [
        "pregnancy", "period", "menstrual", "female health",
        "mahina", "delivery", "पीरियड्स", "गर्भावस्था", "माहवारी"
    ]):
        return "Gynecology"

    # Psychiatry
    if any(keyword in symptoms for keyword in [
        "depression", "anxiety", "sleep", "stress", "mental",
        "tanaav", "chinta", "neend", "तनाव", "चिंता", "नींद न आना"
    ]):
        return "Psychiatry"

    # Pediatrics
    if any(keyword in symptoms for keyword in [
        "child", "baby", "pediatric",
        "bacha", "bacche", "बच्चा", "बच्चे"
    ]):
        return "Pediatrics"

    # Default
    return "General Medicine"
