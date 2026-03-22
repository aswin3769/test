# sms_sender.py
import requests


API_KEY = 'f9d04c6c-6ae4-411f-9d5f-0625e70a9fa9'
DEVICE_ID = '699e9a7a824e8709cd78d0fe'


def send_otp_sms(mobile, otp):

    if len(mobile) != 10 or not mobile.isdigit():
        # Number is not valid, do nothing
        print("Invalid mobile number, skipping SMS send.")
        return


    recipient = '+91' + mobile
    message = f"OTP is {otp}"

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