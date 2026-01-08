# sms_sender.py
import requests

# Replace with your actual API key and device ID from TextBee
API_KEY = '6ebda39f-1dc4-4343-8ce3-1fd58564eb35'
DEVICE_ID = '694a62d1eaf21e40b5e0a4bd'


def send_otp_sms(mobile, otp):

    if len(mobile) != 10 or not mobile.isdigit():
        # Number is not valid, do nothing
        print("Invalid mobile number, skipping SMS send.")
        return

    # Format the recipient with country code (assuming +91 for India; adjust if needed)
    recipient = '+91' + mobile
    message = f"Your OTP is {otp}"

    url = f"https://api.textbee.dev/api/v1/gateway/devices/{DEVICE_ID}/send-sms"
    headers = {
        'x-api-key': API_KEY,
        'Content-Type': 'application/json'
    }
    data = {
        'recipients': [recipient],
        'message': message
    }

    try:
        response = requests.post(url, json=data, headers=headers)
        if response.status_code == 200:
            print("OTP SMS sent successfully.")
        else:
            print(f"Failed to send OTP SMS: {response.status_code} - {response.text}")
    except requests.RequestException as e:
        print(f"Error sending OTP SMS: {e}")