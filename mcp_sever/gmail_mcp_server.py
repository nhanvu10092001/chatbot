from dotenv import load_dotenv
load_dotenv()

import os
import base64
from typing import Annotated
from mcp.server.fastmcp import FastMCP
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from email.mime.text import MIMEText

mcp = FastMCP("Gmail Tools", version="0.1.0", host="0.0.0.0", port=11102)

# If modifying these scopes, delete the file token.json.
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly', 'https://www.googleapis.com/auth/gmail.send']

def get_gmail_service():
    """Shows basic usage of the Gmail API.
    Lists the user's Gmail labels.
    """
    creds = None
    # The file token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first
    # time.
    TOKEN_PATH = os.getenv('GMAIL_TOKEN_PATH', 'token.json')
    CREDENTIALS_PATH = os.getenv('GMAIL_CREDENTIALS_PATH', 'credentials.json')

    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            CLIENT_ID = os.getenv('GMAIL_CLIENT_ID')
            CLIENT_SECRET = os.getenv('GMAIL_CLIENT_SECRET')
            if not CLIENT_ID or not CLIENT_SECRET:
                raise ValueError("GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET must be set in the .env file.")
            
            client_config = {
                "web": {
                    "client_id": CLIENT_ID,
                    "client_secret": CLIENT_SECRET,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
                    "redirect_uris": ["http://localhost"] # Or other redirect URIs configured in Google Cloud Console
                }
            }
            flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            creds = flow.run_local_server(port=0)
        # Save the credentials for the next run
        with open(TOKEN_PATH, 'w') as token:
            token.write(creds.to_json())

    service = build('gmail', 'v1', credentials=creds)
    return service

# Initialize the Gmail service globally
try:
    gmail_service = get_gmail_service()
except Exception as e:
    gmail_service = None
    print(f"Failed to initialize Gmail service globally: {e}")

@mcp.tool()
def read_newest_mail() -> str:
    """
    Reads the newest email from the inbox using Gmail API.
    Requires GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and GMAIL_TOKEN_PATH to be set in .env for authentication.
    """
    if gmail_service is None:
        return "Gmail service not initialized. Please check your .env configuration and ensure authentication is set up."
    try:
        results = gmail_service.users().messages().list(userId='me', maxResults=1).execute()
        messages = results.get('messages', [])

        if not messages:
            return "No new messages found."
        else:
            msg = gmail_service.users().messages().get(userId='me', id=messages[0]['id'], format='full').execute()
            headers = msg['payload']['headers']
            subject = next(header['value'] for header in headers if header['name'] == 'Subject')
            sender = next(header['value'] for header in headers if header['name'] == 'From')
            
            # Decode message body
            parts = msg['payload'].get('parts', [])
            body_data = ""
            for part in parts:
                if part['mimeType'] == 'text/plain':
                    body_data = part['body']['data']
                    break
            if not body_data and 'data' in msg['payload']['body']:
                body_data = msg['payload']['body']['data']

            if body_data:
                decoded_body = base64.urlsafe_b64decode(body_data).decode('utf-8')
            else:
                decoded_body = "No plain text body found."

            return f"Subject: {subject}\nFrom: {sender}\nBody: {decoded_body}"
    except Exception as e:
        return f"Error reading mail: {e}. Ensure 'credentials.json' and 'token.json' are set up correctly."


@mcp.tool()
def reply_mail(mail_id: Annotated[str, "The ID of the email to reply to."], message: Annotated[str, "The content of the reply."]) -> str:
    """
    Replies to a specific email using Gmail API.
    Args:
        mail_id (str): The ID of the email to reply to.
        message (str): The content of the reply.
    Requires GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and GMAIL_TOKEN_PATH to be set in .env for authentication.
    """
    if gmail_service is None:
        return "Gmail service not initialized. Please check your .env configuration and ensure authentication is set up."
    try:
        original_message = gmail_service.users().messages().get(userId='me', id=mail_id, format='full').execute()
        
        headers = original_message['payload']['headers']
        subject = next(header['value'] for header in headers if header['name'] == 'Subject')
        sender = next(header['value'] for header in headers if header['name'] == 'From')
        
        # Create a reply message
        reply_message = MIMEText(message)
        reply_message['to'] = sender
        reply_message['subject'] = f"Re: {subject}"
        
        # In-reply-to and References headers for proper threading
        message_id = next(header['value'] for header in headers if header['name'] == 'Message-ID')
        reply_message['In-Reply-To'] = message_id
        reply_message['References'] = message_id

        raw_message = base64.urlsafe_b64encode(reply_message.as_bytes()).decode('utf-8')
        
        # Send the reply
        sent_message = gmail_service.users().messages().send(
            userId='me',
            body={'raw': raw_message, 'threadId': original_message['threadId']}
        ).execute()
        
        return f"Reply sent to {sender} (Message ID: {sent_message['id']})"
    except Exception as e:
        return f"Error replying to mail: {e}. Ensure 'credentials.json' and 'token.json' are set up correctly."


@mcp.tool()
def send_mail(recipient: Annotated[str, "The email address of the recipient."], subject: Annotated[str, "The subject of the email."], body: Annotated[str, "The body content of the email."]) -> str:
    """
    Sends an email to a specified recipient using Gmail API.
    Args:
        recipient (str): The email address of the recipient.
        subject (str): The subject of the email.
        body (str): The body content of the email.
    Requires GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and GMAIL_TOKEN_PATH to be set in .env for authentication.
    """
    if gmail_service is None:
        return "Gmail service not initialized. Please check your .env configuration and ensure authentication is set up."
    try:
        message = MIMEText(body)
        message['to'] = recipient
        message['subject'] = subject
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode('utf-8')
        
        sent_message = gmail_service.users().messages().send(
            userId='me',
            body={'raw': raw_message}
        ).execute()
        
        return f"Mail sent to {recipient} (Message ID: {sent_message['id']})"
    except Exception as e:
        return f"Error sending mail: {e}. Ensure 'credentials.json' and 'token.json' are set up correctly."


@mcp.tool()
def read_all_mail_last_day() -> str:
    """
    Reads all emails received within the last 24 hours using Gmail API.
    Requires GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and GMAIL_TOKEN_PATH to be set in .env for authentication.
    """
    if gmail_service is None:
        return "Gmail service not initialized. Please check your .env configuration and ensure authentication is set up."
    try:
        # Calculate time 24 hours ago
        from datetime import datetime, timedelta
        import time
        
        yesterday = datetime.now() - timedelta(days=1)
        query_date = yesterday.strftime('%Y/%m/%d')
        
        # Search for messages received after yesterday
        results = gmail_service.users().messages().list(userId='me', q=f'after:{query_date}').execute()
        messages = results.get('messages', [])

        if not messages:
            return "No messages found from the last 24 hours."
        else:
            all_mails_content = []
            for msg_id in messages:
                msg = gmail_service.users().messages().get(userId='me', id=msg_id['id'], format='full').execute()
                headers = msg['payload']['headers']
                subject = next((header['value'] for header in headers if header['name'] == 'Subject'), 'No Subject')
                sender = next((header['value'] for header in headers if header['name'] == 'From'), 'Unknown Sender')
                
                body_data = ""
                parts = msg['payload'].get('parts', [])
                for part in parts:
                    if part['mimeType'] == 'text/plain':
                        body_data = part['body']['data']
                        break
                if not body_data and 'data' in msg['payload']['body']:
                    body_data = msg['payload']['body']['data']

                if body_data:
                    decoded_body = base64.urlsafe_b64decode(body_data).decode('utf-8')
                else:
                    decoded_body = "No plain text body found."
                
                all_mails_content.append(f"Subject: {subject}\nFrom: {sender}\nBody: {decoded_body}\n---")
            
            return "\n\n".join(all_mails_content)
    except Exception as e:
        return f"Error reading mails from last day: {e}. Ensure 'credentials.json' and 'token.json' are set up correctly."

if __name__ == "__main__":
    mcp.run(transport="sse")
