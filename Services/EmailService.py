import os
import smtplib
from email.mime.text import MIMEText

from dotenv import load_dotenv

load_dotenv("Credentials.env")

def send_email(receiver_email: str,subject:str,body:str):

    sender_email = os.getenv("SENDER_EMAIL") 
    app_password = os.getenv("APP_PASSWORD")


    message = MIMEText(body)
    message["Subject"] = subject
    message["From"] = sender_email
    message["To"] = receiver_email

    with smtplib.SMTP("smtp.gmail.com", 587) as server:

        server.starttls()
        server.login(sender_email, app_password)
        server.send_message(message)


def send_otp_email(receiver_email: str, otp: str):

    
    subject = "Password Reset OTP"

    body = f"""Hello,
    
    Your password reset OTP is: {otp}
    
    This OTP will expire in 5 minutes.
    
    If you did not request a password reset, please ignore this email.
    
    Note : This mail has been sent to you for learning purpose only

    Regards,
    Sherin Saji 
    
    """
    
    send_email(receiver_email,subject,body)

def send_trip_request_email(
    receiver_email: str,
    status: str,
    pickup_location: str,
    destination: str
):

    if status == "APPROVED":
        subject = "Trip Request Approved"

        body = f"""Hello,

        Your request to join the trip has been approved!

        Trip Details:
        Pickup: {pickup_location}
        Destination: {destination}

        You can now access the trip group chat to communicate
        with the other members.

        Regards,
        Sherin Saji
        """

    elif status == "REJECTED":
        subject = "Trip Request Declined"

        body = f"""Hello,

        Unfortunately, your request to join the trip
        has been declined.

        Trip Details:
        Pickup: {pickup_location}
        Destination: {destination}

        You can explore other available trips in the application.

        Regards,
        Sherin Saji
        """

    else:
        return

    send_email(receiver_email, subject, body)