"""
Database Connection Manager - RoomiAI PostgreSQL/Supabase Setup

This file establishes and manages the PostgreSQL connection using SQLAlchemy and asyncpg.
Lazy-loads the engine to avoid import-time failures when DATABASE_URL is not available.

Supabase-specific handling:
- SSL is required for Supabase connections
- Direct connections use IPv6 (works in cloud containers, not always locally)
- Handles the `@` character in passwords via URL encoding (%40)
"""

import os
import ssl as ssl_module
import traceback
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base
from dotenv import load_dotenv

load_dotenv()

# PostgreSQL connection string
# URL format: postgresql+asyncpg://user:password@host:port/dbname
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# If DATABASE_URL is empty, use local fallback (for development only)
if not DATABASE_URL:
    print("[WARNING] DATABASE_URL environment variable is empty or not set!")
    print("[WARNING] Using local PostgreSQL fallback (will only work on localhost)")
    DATABASE_URL = "postgresql+asyncpg://postgres:admin@localhost:5432/postgres"

# Validate URL format has asyncpg
if not DATABASE_URL.startswith("postgresql"):
    print(f"[ERROR] Invalid DATABASE_URL format. Must start with 'postgresql://' or 'postgresql+asyncpg://'")
    DATABASE_URL = "postgresql+asyncpg://postgres:admin@localhost:5432/postgres"

# Auto-add asyncpg if missing
if "postgresql://" in DATABASE_URL and "postgresql+asyncpg://" not in DATABASE_URL:
    print("[INFO] Adding asyncpg driver to DATABASE_URL")
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")

# Detect if connecting to Supabase
_is_supabase = "supabase.co" in DATABASE_URL

# Log the host (mask credentials)
if '@' in DATABASE_URL:
    host_part = DATABASE_URL.split('@')[1]
    print(f"[INFO] Database host: {host_part}")
    print(f"[INFO] Supabase detected: {_is_supabase}")
else:
    print("[INFO] Database URL: not available")

Base = declarative_base()

# Lazy initialization - engine created on first use, not at import time
_engine = None
_async_session_factory = None
_tables_created = False


def _build_connect_args():
    """
    Build connection arguments for asyncpg.
    
    For Supabase:
    - SSL is REQUIRED (connections without SSL are rejected)
    - We create an SSL context that doesn't verify certificates
      (Supabase uses self-signed certs on direct connections)
    """
    connect_args = {}
    
    if _is_supabase:
        # Create SSL context for Supabase
        ssl_ctx = ssl_module.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl_module.CERT_NONE
        connect_args["ssl"] = ssl_ctx
        print("[INFO] SSL enabled for Supabase connection")
    
    return connect_args


def _ensure_engine_created():
    """Create the engine if it hasn't been created yet."""
    global _engine
    if _engine is None:
        connect_args = _build_connect_args()
        _engine = create_async_engine(
            DATABASE_URL,
            echo=False,
            pool_pre_ping=True,   # Verify connections before using them
            pool_size=5,          # Reasonable pool for a voice agent
            max_overflow=2,       # Allow 2 extra connections under load
            pool_timeout=30,      # Wait up to 30s for a connection
            pool_recycle=1800,    # Recycle connections every 30 minutes
            connect_args=connect_args,
        )
        print("[INFO] SQLAlchemy async engine created successfully")
    return _engine


def _ensure_session_factory_created():
    """Create the session factory if it hasn't been created yet."""
    global _async_session_factory
    if _async_session_factory is None:
        engine = _ensure_engine_created()
        _async_session_factory = async_sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )
    return _async_session_factory


class AsyncSessionContextManager:
    """Wrapper that creates session on first use."""
    def __call__(self):
        """Return async session context manager."""
        factory = _ensure_session_factory_created()
        return factory()

async_session = AsyncSessionContextManager()


# Direct accessors for code that needs them
def get_engine():
    """Get the engine, creating it if needed."""
    return _ensure_engine_created()


def get_session_factory():
    """Get the session factory, creating it if needed."""
    return _ensure_session_factory_created()


async def ensure_tables_created():
    """
    Create all tables if they don't exist.
    
    This is critical for Supabase deployments where the FastAPI server
    (which normally creates tables) is NOT running. The voice agent calls
    this before its first database operation.
    """
    global _tables_created
    if _tables_created:
        return
    
    try:
        # Import schemas to register all models with Base.metadata
        from backend.database import schemas  # noqa: F401
        
        engine = _ensure_engine_created()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        _tables_created = True
        print("[INFO] Database tables created/verified successfully")
    except Exception as e:
        print(f"[ERROR] Failed to create tables: {e}")
        traceback.print_exc()
        raise


async def connect_to_postgres():
    """Verify connection and create tables if they don't exist."""
    print("Connecting to PostgreSQL...")
    try:
        engine = _ensure_engine_created()
        async with engine.begin() as conn:
            await conn.run_sync(lambda x: None)
        print("[OK] Connected to PostgreSQL database")
    except Exception as e:
        print(f"[ERROR] Failed to connect to PostgreSQL: {e}")
        traceback.print_exc()
        raise e


async def close_postgres_connection():
    """Dispose the database engine on application shutdown."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        print("PostgreSQL engine disposed.")


async def get_db_session():
    """Dependency for providing a database session."""
    factory = _ensure_session_factory_created()
    async with factory() as session:
        yield session
