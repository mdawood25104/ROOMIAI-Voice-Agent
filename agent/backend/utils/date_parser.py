"""
Date Parser Utility - RoomiAI

Centralized functions for:
- Parsing various date formats
- Calculating number of nights
- Validating date ranges

Note: Room rates are stored in the database (room_types table).
      Pricing calculation lives in the booking router, not here.
"""

from datetime import datetime, date
from typing import Tuple
import re


TAX_RATE = 0.125  # 12.5% tax — single source of truth


def parse_date(date_str: str) -> date:
    """
    Parse a date string in various formats.
    
    Accepts:
    - DD-MM-YYYY
    - YYYY-MM-DD
    - DD/MM/YYYY
    - Natural language: "January 20, 2026", "20 January", "April 20th", etc.
    - Ordinal formats: "20th", "21st", "22nd", "23rd"
    
    Args:
        date_str: Date string in any supported format
        
    Returns:
        date object
        
    Raises:
        ValueError: If date cannot be parsed
    """
    if not date_str or not isinstance(date_str, str):
        raise ValueError("Date string is required and must be a string")
    
    date_str = date_str.strip()
    
    # Remove ordinal suffixes (st, nd, rd, th) to normalize the string
    # This allows "April 20th" to become "April 20" which can then be parsed
    normalized_date_str = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', date_str)
    
    # Try common formats first (fastest)
    formats = [
        "%d-%m-%Y",      # 20-01-2026
        "%Y-%m-%d",      # 2026-01-20
        "%d/%m/%Y",      # 20/01/2026
        "%d %B %Y",      # 20 January 2026
        "%d %b %Y",      # 20 Jan 2026
        "%B %d, %Y",     # January 20, 2026
        "%B %d %Y",      # January 20 2026 (no comma)
        "%b %d %Y",      # Jan 20 2026
        "%d %B",         # 20 January (assumes current year)
        "%B %d",         # January 20 (assumes current year)
    ]
    
    for fmt in formats:
        try:
            parsed = datetime.strptime(normalized_date_str, fmt)
            # If year was not provided (1900), use current year
            if parsed.year == 1900:
                parsed = parsed.replace(year=datetime.now().year)
            return parsed.date()
        except ValueError:
            continue
    
    raise ValueError(f"Could not parse date: {date_str}. Please use format DD-MM-YYYY or YYYY-MM-DD or natural language like 'April 20' or 'April 20, 2026'")


def calculate_nights(check_in_str: str, check_out_str: str) -> int:
    """
    Calculate the number of nights between check-in and check-out dates.
    
    Args:
        check_in_str: Check-in date as string
        check_out_str: Check-out date as string
        
    Returns:
        Number of nights (int)
        
    Raises:
        ValueError: If dates are invalid or check-out is not after check-in
    """
    check_in = parse_date(check_in_str)
    check_out = parse_date(check_out_str)
    
    if check_out <= check_in:
        raise ValueError(f"Check-out date ({check_out}) must be after check-in date ({check_in})")
    
    nights = (check_out - check_in).days
    return nights


def validate_dates(check_in_str: str, check_out_str: str) -> Tuple[date, date, int]:
    """
    Validate two dates and return parsed dates + night count.
    
    Args:
        check_in_str: Check-in date
        check_out_str: Check-out date
        
    Returns:
        Tuple of (check_in_date, check_out_date, nights)
        
    Raises:
        ValueError: If dates are invalid
    """
    check_in = parse_date(check_in_str)
    check_out = parse_date(check_out_str)
    nights = calculate_nights(check_in_str, check_out_str)
    
    return check_in, check_out, nights


def format_date_display(date_obj: date) -> str:
    """Format a date for display in emails/messages."""
    return date_obj.strftime("%A, %B %d, %Y")
