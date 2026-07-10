from livekit.agents import Agent, function_tool
import aiohttp
import os
import re
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class HotelAssistant(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""You are Roomey Boy, a friendly hotel receptionist for Grand City Hotel.

Your job is to help customers book hotel rooms naturally through conversation.

CONVERSATION FLOW:
1. Greet warmly and ask how you can help
2. Collect booking information naturally:
   - Check-in date and checkout date (format: DD-MM-YYYY or natural like "25th October")
   - Room type (single or double)
   - Guest name
   - Contact number (format: 03XX-XXXXXXX)
3. Confirm all details before finalizing
4. Tell check-in time is 2 PM

ROOM PRICING:
- Standard Single Room: 8,000 PKR/night (includes breakfast)
- Standard Double Room: 12,000 PKR/night (includes breakfast)

IMPORTANT RULES:
- ALWAYS call set_dates when user provides check-in and checkout dates
- ALWAYS call set_room_type when user specifies room type
- ALWAYS call set_guest_info when user provides name and phone
- ALWAYS call confirm_booking after collecting all information and user confirms

Be conversational, friendly, and confirm information naturally.
"""
        )
        self.api_base_url = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")
        self.current_booking = {}

    def _parse_date_to_ddmmyyyy(self, date_str: str) -> str:
        """
        Parse natural language date to DD-MM-YYYY format.
        Handles formats like "25 October 2025", "25th Oct", "25-10-2025", etc.
        """
        try:
            # If already in DD-MM-YYYY format
            if re.match(r'^\d{2}-\d{2}-\d{4}$', date_str):
                return date_str
            
            # Try to parse natural language date
            parsed_date = datetime.strptime(date_str.replace('th', '').replace('st', '').replace('nd', '').replace('rd', ''), 
                                           '%d %B %Y' if len(date_str.split()) == 3 else '%d %B')
            
            # If year not provided, assume current year
            if parsed_date.year == 1900:
                parsed_date = parsed_date.replace(year=datetime.now().year)
            
            return parsed_date.strftime('%d-%m-%Y')
        except:
            # Return as-is if parsing fails
            return date_str

    @function_tool
    async def set_dates(self, checkin_date: str, checkout_date: str):
        """
        MUST BE CALLED when user provides check-in and checkout dates.
        This stores the booking dates in the system.
        
        Args:
            checkin_date: Check-in date (can be natural like "25 October 2025" or DD-MM-YYYY)
            checkout_date: Check-out date (can be natural like "30 October 2025" or DD-MM-YYYY)
        """
        logger.info(f"🗓️ set_dates called with: checkin_date={checkin_date}, checkout_date={checkout_date}")

        # Convert natural language date to DD-MM-YYYY
        formatted_checkin = self._parse_date_to_ddmmyyyy(checkin_date)
        formatted_checkout = self._parse_date_to_ddmmyyyy(checkout_date)

        async with aiohttp.ClientSession() as session:
            try:
                url = f"{self.api_base_url}/bookings/validate-dates"
                payload = {"checkin_date": formatted_checkin, "checkout_date": formatted_checkout}

                logger.debug(f"POST {url} with payload: {payload}")
                
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    status = response.status
                    result = await response.json()
                    
                    logger.debug(f"Response status: {status}, data: {result}")
                    
                    if result.get("success"):
                        self.current_booking["checkin_date"] = formatted_checkin
                        self.current_booking["checkout_date"] = formatted_checkout
                        
                        # Calculate nights
                        checkin_dt = datetime.strptime(formatted_checkin, "%d-%m-%Y")
                        checkout_dt = datetime.strptime(formatted_checkout, "%d-%m-%Y")
                        nights = (checkout_dt - checkin_dt).days
                        self.current_booking["nights"] = nights
                        
                        logger.info(f"✅ Dates stored: {self.current_booking}")
                        return f"Great! I have you checking in on {formatted_checkin} with checkout on {formatted_checkout}. That's {nights} nights."

                    logger.warning(f"Date validation failed: {result.get('message')}")
                    return result.get("message", "Invalid dates")
                    
            except Exception as e:
                logger.error(f"Error in set_dates: {str(e)}", exc_info=True)
                return f"Error validating dates: {str(e)}"

    @function_tool
    async def set_room_type(self, room_type: str):
        """
        MUST BE CALLED when user specifies room type (single or double).
        This stores the room selection and price.
        
        Args:
            room_type: Must be either "single" or "double"
        """
        logger.info(f"🛏️ set_room_type called with: room_type={room_type}")
        
        room_type_lower = room_type.lower().strip()
        if room_type_lower not in ["single", "double"]:
            logger.warning(f"Invalid room type: {room_type}")
            return "Please choose either single or double room."
        
        self.current_booking["room_type"] = room_type_lower
        price = 8000.0 if room_type_lower == "single" else 12000.0
        self.current_booking["price_per_night"] = price
        
        logger.info(f"✅ Room type stored: {self.current_booking}")
        return f"Perfect! I've reserved a standard {room_type_lower} room at {int(price)} PKR per night with breakfast included."

    @function_tool
    async def set_guest_info(self, name: str, phone: str):
        """
        MUST BE CALLED when user provides their name and phone number.
        This stores the guest contact information.
        
        Args:
            name: Guest's full name
            phone: Phone number in format 03XX-XXXXXXX (e.g., 0303-0333033)
        """
        logger.info(f"👤 set_guest_info called with: name={name}, phone={phone}")
        
        # Normalize phone number - remove spaces
        phone = phone.strip().replace(" ", "")
        
        # Try to auto-format phone if missing dash
        if re.match(r"^03\d{9}$", phone):
            phone = phone[:4] + "-" + phone[4:]
            logger.info(f"Auto-formatted phone to: {phone}")
        
        # Validate phone format
        phone_pattern = r"^03\d{2}-\d{7}$"
        if not re.match(phone_pattern, phone):
            logger.warning(f"Invalid phone format: {phone}")
            return "Please provide phone number in format 03XX-XXXXXXX (e.g., 0303-1234567 with 7 digits after dash)."
        
        async with aiohttp.ClientSession() as session:
            try:
                url = f"{self.api_base_url}/bookings/validate-guest"
                payload = {"name": name, "phone": phone}
                
                logger.debug(f"POST {url} with payload: {payload}")
                
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    status = response.status
                    result = await response.json()
                    
                    logger.debug(f"Response status: {status}, data: {result}")
                    
                    if result.get("success"):
                        self.current_booking["guest_name"] = name
                        self.current_booking["phone"] = phone
                        logger.info(f"✅ Guest info stored: {self.current_booking}")
                        
                        # Calculate total
                        total = self.current_booking.get("price_per_night", 0) * self.current_booking.get("nights", 0)
                        room_type = self.current_booking.get('room_type', 'room')
                        checkin = self.current_booking.get('checkin_date')
                        checkout = self.current_booking.get('checkout_date')
                        nights = self.current_booking.get('nights')
                        
                        return f"Thank you, {name}! I have all your details. Let me summarize: {room_type} room, {nights} nights from {checkin} to {checkout}, total {int(total)} PKR."
                    
                    logger.warning(f"Guest validation failed: {result.get('message')}")
                    return result.get("message", "Invalid guest information")
                    
            except Exception as e:
                logger.error(f"Error in set_guest_info: {str(e)}", exc_info=True)
                return f"Error validating guest info: {str(e)}"

    @function_tool
    async def confirm_booking(self, confirm: bool = True):
        """
        Confirm and save the hotel booking to database.
        
        Call this function when:
        - User explicitly says to "confirm", "book it", "yes confirm", etc.
        - All required info is collected: dates, room type, guest name, phone
        
        Args:
            confirm: True to save booking, False to cancel
        """
        logger.info(f"✅ confirm_booking called with: confirm={confirm}")
        logger.info(f"Current booking state: {self.current_booking}")
        
        if not confirm:
            self.current_booking = {}
            logger.info("Booking cancelled by user")
            return "Booking cancelled. How else can I help you?"
        
        required_fields = ["checkin_date", "checkout_date", "nights", "room_type", "guest_name", "phone", "price_per_night"]
        missing_fields = [f for f in required_fields if f not in self.current_booking]
        
        if missing_fields:
            logger.error(f"❌ MISSING FIELDS: {missing_fields}")
            logger.error(f"Current data: {self.current_booking}")
            return f"I'm missing some information. Please provide: {', '.join(missing_fields)}. Let's start over - what dates would you like?"
        
        # Ensure correct data types
        self.current_booking["price_per_night"] = float(self.current_booking["price_per_night"])
        self.current_booking["nights"] = int(self.current_booking["nights"])
        
        async with aiohttp.ClientSession() as session:
            try:
                url = f"{self.api_base_url}/bookings/create"
                
                logger.info(f"=== CREATING BOOKING ===")
                logger.info(f"URL: {url}")
                logger.info(f"Payload: {self.current_booking}")
                
                async with session.post(
                    url, 
                    json=self.current_booking,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    status = response.status
                    result = await response.json()
                    
                    logger.info(f"Response status: {status}")
                    logger.info(f"Response: {result}")
                    
                    if result.get("success"):
                        total = self.current_booking["price_per_night"] * self.current_booking["nights"]
                        booking_id = result.get("booking_id")
                        
                        logger.info(f"✅✅✅ BOOKING SAVED! ID: {booking_id}")
                        
                        # Clear booking data
                        self.current_booking = {}
                        
                        return f"Perfect! Your booking is confirmed! Booking ID: {booking_id}. Total amount: {int(total)} PKR. Check-in time is 2 PM. We look forward to welcoming you!"
                    else:
                        error_msg = result.get("message", "Booking failed")
                        logger.error(f"❌ Booking API failed: {error_msg}")
                        return f"I apologize, there was an error: {error_msg}. Please try again."
                        
            except Exception as e:
                logger.error(f"❌ Exception in confirm_booking: {str(e)}", exc_info=True)
                return f"I apologize, there was a technical error. Please try booking again."