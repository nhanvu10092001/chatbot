from dotenv import load_dotenv
load_dotenv()

import os
import requests
from typing import Annotated
from mcp.server.fastmcp import FastMCP
from datetime import datetime, timedelta

mcp = FastMCP("Microsoft Teams Calendar Tools", version="0.1.0", host="0.0.0.0", port=11103)

# Microsoft Graph API details
TENANT_ID = os.getenv('TEAMS_TENANT_ID')
CLIENT_ID = os.getenv('TEAMS_CLIENT_ID')
CLIENT_SECRET = os.getenv('TEAMS_CLIENT_SECRET')
SCOPES = ["https://graph.microsoft.com/.default", "Calendars.ReadWrite"] # Added Calendars.ReadWrite scope

TOKEN_URL = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
GRAPH_API_BASE_URL = "https://graph.microsoft.com/v1.0"

def get_access_token():
    """
    Obtains an access token for Microsoft Graph API using client credentials flow.
    """
    if not TENANT_ID or not CLIENT_ID or not CLIENT_SECRET:
        raise ValueError("TEAMS_TENANT_ID, TEAMS_CLIENT_ID, and TEAMS_CLIENT_SECRET must be set in the .env file.")

    headers = {
        'Content-Type': 'application/x-www-form-urlencoded'
    }
    data = {
        'client_id': CLIENT_ID,
        'scope': ' '.join(SCOPES),
        'client_secret': CLIENT_SECRET,
        'grant_type': 'client_credentials'
    }
    try:
        response = requests.post(TOKEN_URL, headers=headers, data=data)
        response.raise_for_status()
        return response.json().get('access_token')
    except requests.exceptions.RequestException as e:
        raise Exception(f"Error obtaining access token: {e}. Response: {response.text if response else 'No response'}")

# Initialize access token globally
try:
    access_token = get_access_token()
except Exception as e:
    access_token = None
    print(f"Failed to initialize Microsoft Teams Calendar service globally: {e}")

@mcp.tool()
def get_teams_calendar_events(user_id: Annotated[str, "The user ID or UPN (User Principal Name) of the user whose calendar events to retrieve."]) -> str:
    """
    Retrieves calendar events for a specific user from Microsoft Teams (via Microsoft Graph API).
    Requires TEAMS_TENANT_ID, TEAMS_CLIENT_ID, and TEAMS_CLIENT_SECRET to be set in .env for authentication.
    """
    if access_token is None:
        return "Microsoft Teams Calendar service not initialized. Please check your .env configuration and ensure authentication is set up."

    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }

    # Get events for the next 7 days
    start_datetime = datetime.utcnow().isoformat(timespec='seconds') + 'Z'
    end_datetime = (datetime.utcnow() + timedelta(days=7)).isoformat(timespec='seconds') + 'Z'

    # Construct the URL to get calendar events for a specific user
    # For application permissions, you need to specify the user.
    # Example: /users/{id | userPrincipalName}/calendar/events
    events_url = f"{GRAPH_API_BASE_URL}/users/{user_id}/calendar/events?$select=subject,start,end,location,organizer&$orderby=start/dateTime"
    
    try:
        response = requests.get(events_url, headers=headers, params={
            'startDateTime': start_datetime,
            'endDateTime': end_datetime
        })
        response.raise_for_status()
        events = response.json().get('value', [])

        if not events:
            return f"No calendar events found for user {user_id} in the next 7 days."
        else:
            events_summary = []
            for event in events:
                subject = event.get('subject', 'No Subject')
                start_time = event['start']['dateTime']
                end_time = event['end']['dateTime']
                location = event.get('location', {}).get('displayName', 'No Location')
                organizer = event.get('organizer', {}).get('emailAddress', {}).get('address', 'Unknown Organizer')
                
                events_summary.append(
                    f"Subject: {subject}\n"
                    f"Start: {start_time}\n"
                    f"End: {end_time}\n"
                    f"Location: {location}\n"
                    f"Organizer: {organizer}\n"
                    f"---"
                )
            return "\n\n".join(events_summary)
    except requests.exceptions.RequestException as e:
        return f"Error retrieving calendar events: {e}. Response: {response.text if response else 'No response'}"
    except Exception as e:
        return f"An unexpected error occurred: {e}"

@mcp.tool()
def create_teams_calendar_event(
    user_id: Annotated[str, "The user ID or UPN (User Principal Name) of the user for whom to create the calendar event."],
    subject: Annotated[str, "The subject of the calendar event."],
    start_time: Annotated[str, "The start time of the event in ISO 8601 format (e.g., '2025-07-01T09:00:00')."],
    end_time: Annotated[str, "The end time of the event in ISO 8601 format (e.g., '2025-07-01T10:00:00')."],
    content: Annotated[str, "The body content of the event."],
    location: Annotated[str, "The location of the event (optional)."] = None,
    attendees: Annotated[list[str], "A list of email addresses of attendees (optional)."] = None
) -> str:
    """
    Creates a new calendar event for a specific user in Microsoft Teams (via Microsoft Graph API).
    Requires TEAMS_TENANT_ID, TEAMS_CLIENT_ID, and TEAMS_CLIENT_SECRET to be set in .env for authentication.
    The Azure AD application must have Calendars.ReadWrite permission.
    """
    if access_token is None:
        return "Microsoft Teams Calendar service not initialized. Please check your .env configuration and ensure authentication is set up."

    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }

    event_data = {
        "subject": subject,
        "body": {
            "contentType": "HTML",
            "content": content
        },
        "start": {
            "dateTime": start_time,
            "timeZone": "UTC" # Assuming UTC, adjust as needed
        },
        "end": {
            "dateTime": end_time,
            "timeZone": "UTC" # Assuming UTC, adjust as needed
        },
        "location": {
            "displayName": location if location else "Online Meeting"
        },
        "attendees": []
    }

    if attendees:
        for email in attendees:
            event_data["attendees"].append({
                "emailAddress": {
                    "address": email,
                    "name": email.split('@')[0]
                },
                "type": "required" # Or "optional"
            })

    create_event_url = f"{GRAPH_API_BASE_URL}/users/{user_id}/calendar/events"

    try:
        response = requests.post(create_event_url, headers=headers, json=event_data)
        response.raise_for_status()
        created_event = response.json()
        return f"Calendar event '{created_event.get('subject')}' created successfully with ID: {created_event.get('id')}"
    except requests.exceptions.RequestException as e:
        return f"Error creating calendar event: {e}. Response: {response.text if response else 'No response'}"
    except Exception as e:
        return f"An unexpected error occurred: {e}"

if __name__ == "__main__":
    mcp.run(transport="sse")
