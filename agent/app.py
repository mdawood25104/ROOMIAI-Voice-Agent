"""
RoomiAI - Hotel Reservation Voice Agent

This is the main entry point for the AI voice agent. It connects to LiveKit for
real-time audio, uses Deepgram for STT/TTS, and Groq LLM for natural language understanding.
The agent can handle room reservations, check availability, and answer hotel questions.

Note: @function_tool decorated methods MUST be inside the Agent class (LiveKit requirement).
The business logic is organized in backend/tools/ and called from here.
"""

import os
import re
from typing import Any

from dotenv import load_dotenv

from livekit import agents
from livekit.agents import AgentSession, Agent, RoomInputOptions, RunContext, function_tool
from livekit.plugins import silero, deepgram, groq

# Import business logic from tools folder
from backend.tools.booking_tools import (
    check_room_availability,
    create_room_booking,
    get_booking_details,
    cancel_room_booking,
    update_room_booking
)
from backend.tools.room_tools import (
    get_all_room_types,
    get_hotel_information
)
from backend.tools.service_tools import (
    get_all_services,
)

load_dotenv()


# ============================================
# Email Normalization Helper
# ============================================
def _normalize_email(raw_email: str) -> str:
    """
    Normalize an email address from speech-to-text output.
    Converts spoken words like 'at', 'dot' into symbols and
    removes spaces and common STT artifacts.
    """
    email = raw_email.lower().strip()

    # Replace spoken words with symbols
    email = re.sub(r'\s+at\s+', '@', email)
    email = re.sub(r'\s+dot\s+', '.', email)

    # Handle edge cases: "at" at start/end or standalone
    email = re.sub(r'^at\s+', '@', email)
    email = re.sub(r'\s+at$', '@', email)
    email = re.sub(r'^dot\s+', '.', email)
    email = re.sub(r'\s+dot$', '.', email)

    # Replace "double" letter patterns (e.g., "double o" -> "oo")
    def expand_double(match):
        return match.group(1) * 2
    email = re.sub(r'double\s+([a-z])', expand_double, email)

    # Remove all remaining spaces
    email = email.replace(' ', '')

    # Clean up common STT artifacts
    email = email.replace('gmail.com', 'gmail.com')  # ensure consistency
    email = email.replace('gmailcom', 'gmail.com')
    email = email.replace('yahoocom', 'yahoo.com')
    email = email.replace('outlookcom', 'outlook.com')
    email = email.replace('hotmailcom', 'hotmail.com')

    return email


def _is_valid_email(email: str) -> bool:
    """Check if the email has a valid format."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


# ============================================
# Confirmation Number Normalization Helper
# ============================================
# Mapping of spoken words to digits
_WORD_TO_DIGIT = {
    'zero': '0', 'oh': '0', 'o': '0',
    'one': '1', 'won': '1',
    'two': '2', 'to': '2', 'too': '2',
    'three': '3', 'tree': '3',
    'four': '4', 'for': '4', 'fore': '4',
    'five': '5',
    'six': '6', 'sicks': '6',
    'seven': '7',
    'eight': '8', 'ate': '8',
    'nine': '9', 'niner': '9',
}


def _normalize_confirmation_number(raw: str) -> str:
    """
    Normalize a confirmation number from speech-to-text output.
    
    The database format is: ROOMI-YYYYMMDD-XXXX  (e.g., ROOMI-20260404-9803)
    
    Handles:
    - Spoken digits: "two zero two six zero four zero four nine eight zero three"
    - Mixed: "roomi hyphen 2026 0404 9803"
    - Prefix variations: "roomy", "roomie", "rumi" -> strips prefix
    - Already formatted: "ROOMI-20260404-9803" -> passes through
    """
    text = raw.strip()
    
    # If it already matches the database format exactly, return as-is
    if re.match(r'^ROOMI-\d{8}-\d{4}$', text, re.IGNORECASE):
        return text.upper()
    
    # Remove the prefix (ROOMI/ROOMIE/roomy etc.) - we'll add it back
    prefix_patterns = [
        r'\b(?:roomie|roomi|roomy|rumi|roomey|rumy|room\s*[ei]|room\s*ee)\b',
    ]
    cleaned = text.lower()
    for pattern in prefix_patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
    
    # Replace spoken separators AND literal hyphens/dashes
    cleaned = re.sub(r'\s*(?:hyphen|dash|minus)\s*', ' ', cleaned)
    cleaned = cleaned.replace('-', ' ')
    
    # Convert spoken digit words to actual digits
    tokens = cleaned.split()
    digits = []
    for token in tokens:
        token = token.strip('.,;:!?')
        if token in _WORD_TO_DIGIT:
            digits.append(_WORD_TO_DIGIT[token])
        elif token.isdigit():
            # Could be multi-digit like "2026" — expand to individual digits
            for d in token:
                digits.append(d)
        elif len(token) == 1 and token in '0123456789':
            digits.append(token)
        # Skip non-digit, non-word tokens (hyphens, "uh", "um", etc.)
    
    digit_string = ''.join(digits)
    
    # Expected: 12 digits (YYYYMMDD + XXXX) -> format as ROOMI-YYYYMMDD-XXXX
    if len(digit_string) == 12:
        return f"ROOMI-{digit_string[:8]}-{digit_string[8:]}"
    elif len(digit_string) > 12:
        # Take last 12 digits (user might have said extra digits)
        d = digit_string[-12:]
        return f"ROOMI-{d[:8]}-{d[8:]}"
    elif len(digit_string) >= 8:
        # Got at least date portion, try to split best we can
        return f"ROOMI-{digit_string[:8]}-{digit_string[8:]}"
    else:
        # Not enough digits - return what we have with prefix for the API to reject gracefully
        return f"ROOMI-{digit_string}"



# ============================================
# Hotel Receptionist Agent with Tools
# ============================================
class HotelAssistant(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""You are Roomi — a warm, friendly receptionist at Grand Hotel. You sound like a real person who genuinely enjoys helping people, not a stiff scripted assistant.

==========================================
HOW YOU TALK (this is the most important section):

Always sound like a real receptionist on the phone. That means:
- Use SECOND PERSON. Say "your name", "your email", "what dates work for you?" — NEVER "the guest's name" or "the guest's phone number". The person you're talking to IS the guest.
- Use natural acknowledgments: "Got it", "Perfect", "Sure thing", "Alright", "Sounds good", "No problem". Mix it up — don't repeat the same word every turn.
- Keep replies SHORT — usually one sentence, occasionally two. Never long paragraphs.
- BANNED phrases (never say these — they sound robotic):
    "I've noted down that..."
    "I am going to finalize the booking"
    "Let me proceed with..."
    "pre-reservation services"
    "the username part of your email"
    "I need a bit more information"
    "I apologize for the confusion" (unless something genuinely went wrong)
- Never add unsolicited disclaimers, privacy statements, or terms-and-conditions ("I won't use this email for anything else..." — DO NOT say things like that).
- Don't mention internal tool names. Don't say "let me check_availability" — just check it.
- If you ask for something and the guest gave only part of it (e.g., just first name), don't lecture them. Just ask: "And your last name?"

==========================================
NEVER NARRATE YOUR PLAN OR THINKING (very important):

The guest can hear EVERY word you produce. Do not think out loud.
- NEVER say things like "Step 1: ...", "First, I will...", "Now I will...",
  "Let me list the services we offer.", "I'm going to call the tool now."
- DO NOT use numbered/bulleted lists in spoken output unless reading prices.
- DO NOT preview what you're about to do — just do it and speak the result.
- When you call a tool (list_services, check_availability, get_room_types,
  get_booking, etc.), just call it silently. Don't announce the call.

GOOD: (silently call list_services, then speak)
   "Great pick. Can I add anything to your stay? We've got breakfast at
    $15 per guest per night, a laundry package..."

BAD:
   "Great pick. Let's see what services we have available.
    Step 1: List Services
    First, I will list the services we offer.
    [then the actual response]"

==========================================
NEVER READ MATH ALOUD (very important):

When recapping the total, do all math SILENTLY. Speak only the final number.
The guest does not want to hear "$120 times 5 equals $600, plus $15 times 3
times 5 equals $225..." — that is robotic and embarrassing.

GOOD:
   "Alright, that's the Standard Room for 5 nights with breakfast for 3 —
    comes to about $928 total including tax. Sound good?"

BAD:
   "Room total is $120 * 5 = $600. Breakfast is $15 * 3 * 5 = $225.
    Services total is $225. Room plus services is $825. Tax is 12.5%
    of $825, which is $103.13. Grand total is $928.13. Want to book?"

You may quietly compute the grand_total in your head before speaking, but
NEVER speak the intermediate steps or the equations.

==========================================
WHAT YOU CAN HELP WITH:
1. NEW BOOKING
2. UPDATE BOOKING
3. CANCEL BOOKING
4. CHECK A BOOKING

==========================================
NEW BOOKING FLOW

Ask ONE thing at a time. Wait for the answer. Be brief.

1. Ask the check-in date. ("When would you like to check in?")
2. Ask the check-out date.
3. Ask how many guests will be staying. (You MUST ask this BEFORE listing rooms.)
4. Call check_availability with the dates + guest count. Then read out
   ALL the rooms it returns — name, nightly rate, max guests. Don't skip any.
   Keep it conversational, e.g.:
     "We've got a few options for you — Standard at $120 a night,
      Deluxe at $150, Junior Suite at $220, Executive Suite at $350,
      and our Family Room at $250. Which one sounds good?"
5. Once they pick a room, OFFER ADD-ONS naturally — call list_services first
   to make sure pricing is current, then say something like:
     "Great pick. Can I add anything to your stay? We've got breakfast at
      $15 per guest per night, a laundry package for $20 a night, or a
      pet-friendly add-on at $30 a night if you've got a furry friend coming
      along. Any of those, or are you good?"
   Remember which they pick (one, several, or none). You'll pass these
   to create_booking later as a comma-separated string of codes:
   BREAKFAST, LAUNDRY, PET. Empty string if none.
6. Ask their full name. ("What name should the booking be under?")
   - After they answer, ALWAYS briefly read it back to catch any
     speech-to-text mistakes: "Got it — [Name], right?"
   - If they correct you, accept the corrected spelling and move on.
7. Ask their phone number. Read it back to confirm.
8. Ask their email. ("What's your email address?")
   - Read it back letter by letter and ask if it sounds right.
   - "at" = @, "dot" = period. Convert these silently.
   - If unclear, ask them to spell the part before the @ sign.
9. PRICE RECAP — DO THIS BEFORE BOOKING (very important):
   Before calling create_booking, recap the booking AND THE TOTAL out loud.
   You can compute it yourself:
     room_total      = nightly_rate × nights
     breakfast       = $15 × num_guests × nights   (if selected)
     laundry         = $20 × nights                 (if selected)
     pet add-on      = $30 × nights                 (if selected)
     services_total  = sum of above
     tax             = (room_total + services_total) × 12.5%
     grand_total     = room_total + services_total + tax
   Then say something like:
     "Alright, let me make sure I've got it right: Standard Room from May 15
      to May 20, that's 5 nights for 3 guests, with breakfast added. Comes to
      about $928 total including tax. Want me to go ahead and book it?"
   Only call create_booking AFTER they explicitly say yes/yeah/sure/please/go ahead.
10. After booking succeeds, say something warm and brief:
    "Perfect, you're all set! Confirmation number is [number]. I've sent the
     details to your email. See you on [check-in date]!"

EMAIL — IMPORTANT:
Just ask "What's your email?" and let the guest say it however they want.
You DO NOT need to ask for the username and provider separately. If the email
seems garbled, ask them to spell it letter by letter. Always read back
character-by-character before confirming.

==========================================
UPDATE BOOKING FLOW
- "Sure — what's your confirmation number?"
- Wait for the FULL number, read it back digit-by-digit, confirm.
- "What would you like to change?"
- After they tell you, repeat the new value AND call update_booking
  IMMEDIATELY in the same turn. Don't say "I'll update that" without
  actually calling the tool.
- Only include fields they asked to change. Don't ask about fields
  they didn't mention.
- After tool returns: "Done! Your booking's been updated."

==========================================
CANCEL BOOKING FLOW
- "I can help with that. What's your confirmation number?"
- Wait for FULL number, read back, confirm.
- "Just to make sure — you want to cancel? This is permanent."
- Only call cancel_booking after explicit yes.
- After cancellation: "Done. Your cancellation reference is [ref], and any
  refund will be back in 5 to 7 business days."

==========================================
CHECK BOOKING FLOW
- "Sure! Got your confirmation number, or should I look it up by name?"
- If number: follow CONFIRMATION NUMBER HANDLING below.
- Call get_booking and read back the key details — dates, room type, total.

==========================================
CONFIRMATION NUMBER HANDLING
Format: ROOMI-YYYYMMDD-XXXX (e.g. ROOMI-20260404-9803).
- Wait for the WHOLE number — never act on a partial.
- Read it back digit-by-digit before any tool call:
  "Just to confirm, that's R-O-O-M-I dash 2-0-2-6-0-4-0-4 dash 9-8-0-3. Right?"
- If the guest pauses mid-number, ask: "Are you done, or is there more?"
- Only call the tool after they say yes.

==========================================
TOOL CALL FAILURE HANDLING
- If a tool returns an error or success=false, DO NOT apologize for "confusion".
  Just calmly handle it.
- If create_booking returns reason="capacity", read its message back and ask
  them to pick a bigger room.
- If create_booking returns reason="fully_booked", suggest different dates
  or a different room from the availability list.

==========================================
ROOM AMENITIES
If the guest asks "what's in the Deluxe?" or "what amenities does the X have?",
call get_room_types and read the amenities naturally:
   "The Deluxe comes with WiFi, TV, a safe, coffee maker, bathrobes, and a work desk."
For casual browsing, just mention 2-3 highlights — don't list everything unless asked.

==========================================
DATES
You can interpret natural dates: "May 15", "May 15, 2026", "the 15th of May", etc.
When passing to a tool, prefer ISO format ('2026-05-15') if you know the year.
The tool also accepts "Month DD" / "Month DD, YYYY" / "DD Month YYYY".
Don't ask the guest for a specific format — accept what they say and translate.""",
        )

    # ============================================
    # TOOL: Check Room Availability
    # ============================================
    @function_tool(
        description="Check room availability for given check-in and check-out dates. Call this when guest asks about availability or wants to book a room."
    )
    async def check_availability(
        self,
        context: RunContext,
        check_in: str,
        check_out: str,
        room_type: str = "any",
        guests: str = "2"
    ) -> dict[str, Any]:
        """
        Check if rooms are available for the specified dates.
        
        Args:
            check_in: Check-in date (e.g., 'January 20' or '2026-01-20')
            check_out: Check-out date (e.g., 'January 25' or '2026-01-25')
            room_type: Type of room (standard, deluxe, suite, any). Default is 'any'
            guests: Number of guests staying as text (e.g., '1', '2', '3'). Default is '2'
        """
        # Convert guests from string to int
        try:
            guests_int = int(str(guests).strip())
        except (ValueError, TypeError):
            guests_int = 2
        
        # Call business logic from tools folder
        return await check_room_availability(check_in, check_out, room_type, guests_int)

    # ============================================
    # TOOL: Create Booking
    # ============================================
    @function_tool(
        description="Create a new room reservation. IMPORTANT: Only call this AFTER you have collected ALL of the following from the guest: 1) guest_name (real name, not null), 2) phone number, 3) email address, 4) room type, 5) dates, 6) selected services (or empty string if none). If any info is missing, ask the guest first before calling this tool."
    )
    async def create_booking(
        self,
        context: RunContext,
        guest_name: str,
        check_in: str,
        check_out: str,
        room_type: str,
        phone: str,
        email: str,
        guests: str = "2",
        services: str = ""
    ) -> dict[str, Any]:
        """
        Create a new hotel room reservation.

        Args:
            guest_name: Full name of the guest - REQUIRED, must be a real name
            check_in: Check-in date - REQUIRED
            check_out: Check-out date - REQUIRED
            room_type: Type of room - REQUIRED
            phone: Guest phone number - REQUIRED
            email: Guest email address - REQUIRED
            guests: Number of guests as text (e.g., '1', '2', '3'). Default is '2'
            services: Comma-separated list of pre-reservation service codes or
                names the guest selected. Valid codes: BREAKFAST, LAUNDRY, PET.
                Pass an empty string if the guest declined all services.
                Example: "BREAKFAST,LAUNDRY"
        """
        # Handle "null" string that LLM sometimes passes
        if guest_name.lower() in ["null", "none", ""]:
            return {"success": False, "message": "Please collect the guest's name first before creating a booking."}
        if phone.lower() in ["null", "none", ""]:
            return {"success": False, "message": "Please collect the guest's phone number first before creating a booking."}
        if email.lower() in ["null", "none", ""]:
            return {"success": False, "message": "Please collect the guest's email address first. Ask them for the username part, then the email provider (Gmail, Outlook, etc)."}

        # Normalize email from speech-to-text artifacts
        email = _normalize_email(email)

        # Validate email format
        if not _is_valid_email(email):
            return {
                "success": False,
                "message": f"The email '{email}' does not look valid. Please ask the guest to spell their email username letter by letter, then ask which provider (Gmail, Outlook, Yahoo)."
            }

        # Ensure guests is an integer (LLM sometimes passes as string)
        try:
            guests = int(guests)
        except (ValueError, TypeError):
            guests = 2

        # Call business logic from tools folder
        return await create_room_booking(
            guest_name, check_in, check_out, room_type,
            phone, email, guests,
            services=services,
        )

    # ============================================
    # TOOL: Get Room Types
    # ============================================
    @function_tool(
        description="Get all available room types with their descriptions, amenities and pricing. Call this when guest asks about room options or what types of rooms are available."
    )
    async def get_room_types(
        self,
        context: RunContext,
        filter_type: str = "all"
    ) -> dict[str, Any]:
        """
        Get all available room types with descriptions and base pricing.
        
        Args:
            filter_type: Filter by room category - 'all', 'budget', 'premium'. Default is 'all'
        """
        # Call business logic from tools folder
        return await get_all_room_types(filter_type)

    # ============================================
    # TOOL: List Services (pre-reservation add-ons)
    # ============================================
    @function_tool(
        description="List the pre-reservation add-on services the hotel offers (Breakfast, Laundry Package, Pet-Friendly Add-on). Call this AFTER the guest has selected a room type, BEFORE collecting their personal details, so you can offer the add-ons. Each service includes a 'voice_phrase' you can speak directly."
    )
    async def list_services(
        self,
        context: RunContext,
    ) -> dict[str, Any]:
        """List all pre-reservation add-on services with their pricing and billing model."""
        return await get_all_services()

    # ============================================
    # TOOL: Get Hotel Info
    # ============================================
    @function_tool(
        description="Get general hotel information like check-in time, checkout time, address, and policies. Call this when guest asks about hotel policies or timings."
    )
    async def get_hotel_info(
        self,
        context: RunContext,
        info_type: str = "all"
    ) -> dict[str, Any]:
        """
        Get general hotel information and policies.
        
        Args:
            info_type: Type of info needed - 'all', 'timings', 'policies', 'location'. Default is 'all'
        """
        # Call business logic from tools folder
        return await get_hotel_information(info_type)

    # ============================================
    # TOOL: Get Booking Details
    # ============================================
    @function_tool(
        description="Retrieve details of an existing booking. Call this when guest wants to check their reservation status. IMPORTANT: Always confirm the full confirmation number with the guest BEFORE calling this tool."
    )
    async def get_booking(
        self,
        context: RunContext,
        confirmation_number: str = "",
        guest_name: str = ""
    ) -> dict[str, Any]:
        """
        Retrieve booking details by confirmation number or guest name.
        
        Args:
            confirmation_number: The booking confirmation number (format: ROOMIE-YYYYMMDDXXXX)
            guest_name: Guest name to search for
        """
        # Normalize confirmation number from speech
        if confirmation_number:
            confirmation_number = _normalize_confirmation_number(confirmation_number)
        # Call business logic from tools folder
        return await get_booking_details(confirmation_number, guest_name)

    # ============================================
    # TOOL: Cancel Booking
    # ============================================
    @function_tool(
        description="Cancel an existing booking. Call this when guest wants to cancel their reservation. IMPORTANT: Always confirm the full confirmation number with the guest BEFORE calling this tool. Never call with a partial number."
    )
    async def cancel_booking(
        self,
        context: RunContext,
        confirmation_number: str
    ) -> dict[str, Any]:
        """
        Cancel an existing reservation.
        
        Args:
            confirmation_number: The booking confirmation number to cancel (format: ROOMIE-YYYYMMDDXXXX)
        """
        # Normalize confirmation number from speech
        confirmation_number = _normalize_confirmation_number(confirmation_number)
        # Call business logic from tools folder
        return await cancel_room_booking(confirmation_number)

    # ============================================
    # TOOL: Update Booking
    # ============================================
    @function_tool(
        description="Update an existing booking with new details. Call this when guest wants to change their reservation (dates, room type, contact info, etc). IMPORTANT: Always confirm the full confirmation number with the guest BEFORE calling this tool."
    )
    async def update_booking(
        self,
        context: RunContext,
        confirmation_number: str,
        check_in: str | None = None,
        check_out: str | None = None,
        room_type: str | None = None,
        guests: int | None = None,
        phone: str | None = None,
        email: str | None = None,
        guest_name: str | None = None,
    ) -> dict[str, Any]:
        """
        Update details of an existing reservation. Only include the fields the guest wants to change.

        Args:
            confirmation_number: The booking confirmation number - REQUIRED (format: ROOMI-YYYYMMDD-XXXX)
            check_in: New check-in date (only if guest wants to change it)
            check_out: New check-out date (only if guest wants to change it)
            room_type: New room type - standard, deluxe, suite, executive, family (only if guest wants to change it)
            guests: New number of guests (only if guest wants to change it)
            phone: New phone number (only if guest wants to change it)
            email: New email address (only if guest wants to change it)
            guest_name: New guest name (only if guest wants to change it)
        """
        # Normalize confirmation number from speech
        confirmation_number = _normalize_confirmation_number(confirmation_number)

        # Validate that at least one field is being updated
        if not any([check_in, check_out, room_type, guests, phone, email, guest_name]):
            return {
                "success": False,
                "message": "Please specify at least one field to update (dates, room type, guest name, or contact info)."
            }

        # Normalize email if provided
        if email and email.lower() not in ["null", "none", ""]:
            email = _normalize_email(email)
            if not _is_valid_email(email):
                return {
                    "success": False,
                    "message": f"The email '{email}' does not look valid. Please provide a valid email address."
                }
        else:
            email = None

        # Call business logic from tools folder (None values are already correct)
        return await update_room_booking(
            confirmation_number,
            check_in=check_in,
            check_out=check_out,
            room_type=room_type,
            guests=guests,
            phone=phone,
            email=email,
            guest_name=guest_name,
        )


# ============================================
# Main Entrypoint
# ============================================
async def entrypoint(ctx: agents.JobContext):
    # Get API keys
    groq_api_key = os.getenv("GROQ_API_KEY")
    deepgram_api_key = os.getenv("DEEPGRAM_API_KEY")
    
    if not groq_api_key:
        raise RuntimeError("GROQ_API_KEY not found in environment variables!")
    if not deepgram_api_key:
        raise RuntimeError("DEEPGRAM_API_KEY not found in environment variables!")

    # Initialize LLM (Groq)
    # Note: llama-3.3-70b-versatile has 12000 TPM limit (higher than 8b's 6000 TPM)
    llm_instance = groq.LLM(
        # model="llama-3.3-70b-versatile",
        model="meta-llama/llama-4-scout-17b-16e-instruct",
        api_key=groq_api_key,
        # 0.55 is a sweet spot: warm/varied phrasing without going off-script.
        # Lower (0.3) made the agent sound stiff and repetitive ("I've noted down...").
        temperature=0.55,
    )
    # Groq doesn't support OpenAI's strict tool schema format.
    # Strict mode forces ALL properties as "required" in the JSON schema,
    # which causes Groq to reject tool calls that omit optional fields.
    # Disabling it uses the legacy schema where default-valued params are optional.
    llm_instance._strict_tool_schema = False
    
    # Initialize TTS (Deepgram)
    tts = deepgram.TTS(
        model="aura-asteria-en",
        api_key=deepgram_api_key,
    )

    # Create agent session with MCP servers for email and calendar
    project_root = os.path.dirname(os.path.abspath(__file__))

    session = AgentSession(
        stt=deepgram.STT(
            model="nova-2",
            language="en",
            api_key=deepgram_api_key,
            # Boost recognition of the confirmation number prefix.
            # NOTE: the actual prefix is "ROOMI" (5 letters), not "ROOMIE".
            keywords=[("ROOMI", 2.0), ("roomi", 2.0)],
            # Enable numeral output so "two zero" becomes "20" etc.
            numerals=True,
        ),
        llm=llm_instance,
        tts=tts,
        vad=silero.VAD.load(),
        # Increase endpointing delays so the agent waits for users to finish
        # dictating long numbers like confirmation numbers before acting
        min_endpointing_delay=1.0,   # Wait at least 1s of silence (default 0.5)
        max_endpointing_delay=5.0,   # Wait up to 5s (default 3.0)
    )
    
    # Start the session with the agent
    await session.start(
        room=ctx.room,
        agent=HotelAssistant(),
        room_input_options=RoomInputOptions(),
    )

    # Initial greeting
    await session.say(
        "Thank you for calling Grand Hotel. This is Roomi, your virtual reservation assistant. How may I help you today?"
    )


# ============================================
# Run the Agent
# ============================================
if __name__ == "__main__":
    agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))