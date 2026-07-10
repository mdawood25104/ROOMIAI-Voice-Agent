# import os
# from dotenv import load_dotenv

# import aiohttp
# from livekit import agents
# from livekit.agents import AgentSession, Agent, RoomInputOptions, function_tool, RunContext
# from livekit.plugins import (
#     groq,
#     deepgram,
#     silero,
# )

# load_dotenv()


# class Assistant(Agent):
#     def __init__(self) -> None:
#         super().__init__(
#             instructions="""You are Roomey Boy, a helpful hotel assistant.
# You collect information about the room type and floor number for the booking.

# PROMPT FLOW:
# - Ask the user for the room class first: normal, standard, or elite
# - Then ask for the floor number (1 to 5)
# - Confirm the selection to the user
# - Store the information in self.room_info"""
#         )
#         self.room_info = {}

#     @function_tool
#     async def set_room_class(self, room_class: str = None):
#         """
#         Set the class/type of the room.
#         Args:
#             room_class: "normal", "standard", or "elite"
#         """
#         valid_classes = ["normal", "standard", "elite"]
#         if room_class is None or room_class.lower() not in valid_classes:
#             return f"Please provide a valid room class: {', '.join(valid_classes)}"
        
#         self.room_info["class"] = room_class.lower()
#         return f"Room class set to {room_class}. Now ask the user for the floor number (1-5)."

#     @function_tool
#     async def set_floor(self, floor: int = None):
#         """
#         Set the floor number for the room.
#         Args:
#             floor: integer from 1 to 5
#         """
#         if floor is None or floor not in range(1, 6):
#             return "Please provide a valid floor number between 1 and 5."
        
#         self.room_info["floor"] = floor
#         room_class = self.room_info.get("class", "N/A")
#         return f"Room selection complete: {room_class} class on floor {floor}."


# async def entrypoint(ctx: agents.JobContext):
    
#     groq_api_key = os.getenv("GROQ_API_KEY")
#     deepgram_api_key = os.getenv("DEEPGRAM_API_KEY")
    
#     if not groq_api_key:
#         raise RuntimeError("GROQ_API_KEY not loaded from environment!")
#     if not deepgram_api_key:
#         raise RuntimeError("DEEPGRAM_API_KEY not loaded from environment!")

#     # Initialize LLM
#     llm = groq.LLM(
#         model="llama-3.1-8b-instant",
#         api_key=groq_api_key
#     )
    
#     # Initialize TTS with connection pooling
#     tts = deepgram.TTS(
#         model="aura-2-andromeda-en",
#         api_key=deepgram_api_key,
#     )
    
#     # Set up connection pooling
#     tts._pool = agents.utils.ConnectionPool[aiohttp.ClientWebSocketResponse](
#         connect_cb=tts._connect_ws,
#         close_cb=tts._close_ws,
#         max_session_duration=3600,
#         mark_refreshed_on_get=False,
#     )
    
#     # Prewarm TTS connections
#     tts.prewarm()

#     # Create agent session
#     session = AgentSession(
#         stt=deepgram.STT(
#             model="nova-3",
#             language="multi",
#             api_key=deepgram_api_key
#         ),
#         llm=llm,
#         tts=tts,
#         vad=silero.VAD.load(),
#     )
    
#     # Start the session
#     await session.start(
#         room=ctx.room,
#         agent=Assistant(),
#         room_input_options=RoomInputOptions(),
#     )

#     # Initial greeting
#     await session.say(
#         "Thank you for calling Roomix. My name is Roomey Boy. How can I help you today?"
#     )


# if __name__ == "__main__":
#     agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))









# import os
# from dotenv import load_dotenv
# import aiohttp
# from livekit import agents
# from livekit.agents import AgentSession, RoomInputOptions
# from livekit.plugins import groq, deepgram, silero
# from agent.assistant import HotelAssistant

# load_dotenv()


# async def entrypoint(ctx: agents.JobContext):
#     groq_api_key = os.getenv("GROQ_API_KEY")
#     deepgram_api_key = os.getenv("DEEPGRAM_API_KEY")
    
#     if not groq_api_key:
#         raise RuntimeError("GROQ_API_KEY not found!")
#     if not deepgram_api_key:
#         raise RuntimeError("DEEPGRAM_API_KEY not found!")

#     # Initialize LLM
#     llm = groq.LLM(
#         model="llama-3.1-8b-instant",
#         api_key=groq_api_key
#     )
    
#     # Initialize TTS
#     tts = deepgram.TTS(
#         model="aura-2-andromeda-en",
#         api_key=deepgram_api_key,
#     )
    
#     # Set up connection pooling
#     tts._pool = agents.utils.ConnectionPool[aiohttp.ClientWebSocketResponse](
#         connect_cb=tts._connect_ws,
#         close_cb=tts._close_ws,
#         max_session_duration=3600,
#         mark_refreshed_on_get=False,
#     )
    
#     tts.prewarm()

#     # Create agent session
#     session = AgentSession(
#         stt=deepgram.STT(
#             model="nova-3",
#             language="multi",
#             api_key=deepgram_api_key
#         ),
#         llm=llm,
#         tts=tts,
#         vad=silero.VAD.load(),
#     )
    
#     # Start session
#     await session.start(
#         room=ctx.room,
#         agent=HotelAssistant(),
#         room_input_options=RoomInputOptions(),
#     )

#     # Initial greeting
#     await session.say(
#         "Hello, Grand City Hotel. My name is Roomey Boy. How can I help you today?"
#     )


# if __name__ == "__main__":
#     agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))





import os
from dotenv import load_dotenv
import aiohttp
from livekit import agents
from livekit.agents import AgentSession, RoomInputOptions
from livekit.plugins import groq, deepgram, silero
from agent.assistant import HotelAssistant

load_dotenv()


async def entrypoint(ctx: agents.JobContext):
    groq_api_key = os.getenv("GROQ_API_KEY")
    deepgram_api_key = os.getenv("DEEPGRAM_API_KEY")
    
    if not groq_api_key:
        raise RuntimeError("GROQ_API_KEY not found!")
    if not deepgram_api_key:
        raise RuntimeError("DEEPGRAM_API_KEY not found!")

    # Initialize LLM with optimized settings for function calling
    llm = groq.LLM(
        model="llama-3.3-70b-versatile",
        api_key=groq_api_key,
        temperature=0.2,  # Lower temperature for more consistent behavior
    )
    
    # Initialize TTS
    tts = deepgram.TTS(
        model="aura-2-andromeda-en",
        api_key=deepgram_api_key,
    )
    
    # Set up connection pooling
    tts._pool = agents.utils.ConnectionPool[aiohttp.ClientWebSocketResponse](
        connect_cb=tts._connect_ws,
        close_cb=tts._close_ws,
        max_session_duration=3600,
        mark_refreshed_on_get=False,
    )
    
    tts.prewarm()

    # Create agent session
    session = AgentSession(
        stt=deepgram.STT(
            model="nova-3",
            language="multi",
            api_key=deepgram_api_key
        ),
        llm=llm,
        tts=tts,
        vad=silero.VAD.load(),
    )
    
    # Start session
    await session.start(
        room=ctx.room,
        agent=HotelAssistant(),
        room_input_options=RoomInputOptions(),
    )

    # Initial greeting
    await session.say(
        "Hello! Welcome to Grand City Hotel. My name is Roomey Boy. How can I help you today?"
    )


if __name__ == "__main__":
    agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))