import os
import sqlite3
import json
import logging
from typing import Dict, Any, Optional, List
import aiosqlite
import asyncio
from langchain_core.messages import HumanMessage, AIMessage, BaseMessage

logger = logging.getLogger(__name__)

def serialize_messages(messages: List[BaseMessage]) -> List[Dict[str, Any]]:
    """Convert LangChain messages to JSON-serializable format"""
    serialized = []
    for msg in messages:
        msg_type = "human" if isinstance(msg, HumanMessage) else "ai"
        serialized.append({
            "type": msg_type,
            "content": msg.content,
            "additional_kwargs": msg.additional_kwargs
        })
    return serialized

def deserialize_messages(data: List[Dict[str, Any]]) -> List[BaseMessage]:
    """Convert JSON data back to LangChain messages"""
    messages = []
    for item in data:
        if item["type"] == "human":
            messages.append(HumanMessage(
                content=item["content"],
                additional_kwargs=item.get("additional_kwargs", {})
            ))
        else:  # ai message
            messages.append(AIMessage(
                content=item["content"],
                additional_kwargs=item.get("additional_kwargs", {})
            ))
    return messages

class SQLiteSaver:
    """Simple SQLite saver for LangGraph checkpoint state"""
    
    def __init__(self, db_path: str = "agent_state.db"):
        self.db_path = db_path
        self.loop = asyncio.get_event_loop()
        self._ensure_db_initialized()
    
    def _ensure_db_initialized(self):
        """Initialize database and create tables if they don't exist"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Create table for thread states
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS thread_state (
                    thread_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Create table for thread metadata
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS thread_metadata (
                    thread_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
            conn.close()
            logger.info(f"Database initialized at {self.db_path}")
        except Exception as e:
            logger.error(f"Failed to initialize database: {str(e)}")
            raise
    
    async def aget(self, thread_id: str) -> Optional[Dict[str, Any]]:
        """Get state for a thread asynchronously"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "SELECT state FROM thread_state WHERE thread_id = ?",
                    (thread_id,)
                )
                row = await cursor.fetchone()
                
                if row:
                    state_json = row[0]
                    logger.debug(f"Loaded state for thread {thread_id}")
                    state_data = json.loads(state_json)
                    
                    # Deserialize messages if they exist
                    if "messages" in state_data:
                        state_data["messages"] = deserialize_messages(state_data["messages"])
                    
                    return state_data
                return None
        except Exception as e:
            logger.error(f"Error getting state for thread {thread_id}: {str(e)}")
            return None
    
    async def aset(self, thread_id: str, state: Dict[str, Any]) -> None:
        """Save state for a thread asynchronously"""
        try:
            # Create a copy of state to avoid modifying the original
            state_copy = state.copy()
            
            # Serialize messages if they exist
            if "messages" in state_copy:
                state_copy["messages"] = serialize_messages(state_copy["messages"])
            
            # Convert to JSON
            state_json = json.dumps(state_copy, ensure_ascii=False, indent=2)
            
            async with aiosqlite.connect(self.db_path) as db:
                # Upsert operation
                await db.execute('''
                    INSERT INTO thread_state (thread_id, state)
                    VALUES (?, ?)
                    ON CONFLICT(thread_id) DO UPDATE SET
                    state = excluded.state,
                    updated_at = CURRENT_TIMESTAMP
                ''', (thread_id, state_json))
                
                await db.commit()
                logger.debug(f"Saved state for thread {thread_id}")
                
                # Get user_id from thread_id (assuming format "user_{user_id}_...")
                try:
                    user_id = int(thread_id.split('_')[1])
                except (IndexError, ValueError):
                    user_id = hash(thread_id) % 1000000  # Fallback to hash-based ID
                
                # Update or create thread metadata
                await db.execute('''
                    INSERT INTO thread_metadata (thread_id, user_id)
                    VALUES (?, ?)
                    ON CONFLICT(thread_id) DO UPDATE SET
                    last_updated = CURRENT_TIMESTAMP
                ''', (thread_id, user_id))
                
                await db.commit()
        except Exception as e:
            logger.error(f"Error saving state for thread {thread_id}: {str(e)}")
    
    async def aget_threads_by_user(self, user_id: int) -> list:
        """Get all thread IDs for a user"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "SELECT thread_id FROM thread_metadata WHERE user_id = ?",
                    (user_id,)
                )
                rows = await cursor.fetchall()
                return [row[0] for row in rows]
        except Exception as e:
            logger.error(f"Error getting threads for user {user_id}: {str(e)}")
            return []
    
    async def aclear_thread(self, thread_id: str) -> bool:
        """Clear state for a specific thread"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "DELETE FROM thread_state WHERE thread_id = ?",
                    (thread_id,)
                )
                await db.commit()
                logger.info(f"Cleared state for thread {thread_id}")
                return True
        except Exception as e:
            logger.error(f"Error clearing state for thread {thread_id}: {str(e)}")
            return False
    
    def close(self):
        """Close database connection"""
        logger.info("Database connection closed")