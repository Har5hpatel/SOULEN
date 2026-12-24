//! SOULEN Memory Library
//!
//! Provides a Rust-backed memory layer for SOULEN: conversation history,
//! user preferences, and document retrieval using SQLite.
//!
//! This library can be used directly (via PyO3 in the future) or through
//! the CLI binary defined in src/main.rs.

pub mod db;
pub mod models;

use crate::db::{
    add_document, delete_document, get_history, get_preference, list_documents,
    list_preferences, list_sessions, open_db, save_message, search_documents, set_preference,
};
use crate::models::MemoryResponse;
use std::path::PathBuf;

/// Open the database at the given path. Creates it if missing.
pub fn open_memory_db(path: PathBuf) -> rusqlite::Result<Connection> {
    crate::db::open_db(&path)
}

pub use rusqlite::Connection;
pub use models::{ConversationMessage, Document, DocumentSearchResult, Preference};

// Re-export commonly used functions as a simple API.
pub fn memory_save_message(
    conn: &Connection,
    session_id: &str,
    role: &str,
    content: &str,
) -> MemoryResponse {
    save_message(conn, session_id, role, content)
}

pub fn memory_get_history(conn: &Connection, session_id: &str, limit: i64) -> MemoryResponse {
    get_history(conn, session_id, limit)
}

pub fn memory_list_sessions(conn: &Connection) -> MemoryResponse {
    list_sessions(conn)
}

pub fn memory_set_preference(conn: &Connection, key: &str, value: &str) -> MemoryResponse {
    set_preference(conn, key, value)
}

pub fn memory_get_preference(conn: &Connection, key: &str) -> MemoryResponse {
    get_preference(conn, key)
}

pub fn memory_list_preferences(conn: &Connection) -> MemoryResponse {
    list_preferences(conn)
}

pub fn memory_add_document(
    conn: &Connection,
    filename: &str,
    path: &str,
    content: &str,
) -> MemoryResponse {
    add_document(conn, filename, path, content)
}

pub fn memory_search_documents(conn: &Connection, query: &str, limit: i64) -> MemoryResponse {
    search_documents(conn, query, limit)
}

pub fn memory_list_documents(conn: &Connection) -> MemoryResponse {
    list_documents(conn)
}

pub fn memory_delete_document(conn: &Connection, path: &str) -> MemoryResponse {
    delete_document(conn, path)
}
