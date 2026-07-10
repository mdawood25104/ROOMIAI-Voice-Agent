"""
Database Package - RoomiAI PostgreSQL Configuration

This package handles all database-related functionality including PostgreSQL connection
setup, session management, and SQLAlchemy ORM schemas. It uses asyncpg (async PostgreSQL
driver) for non-blocking database operations. The connection is shared across all services
and routers for efficient database access throughout the application.
"""
