use crate::models::{
    ConversationMessage, Document, DocumentSearchResult, MemoryResponse, Preference,
};
use chrono::Utc;
use rusqlite::{Connection, OpenFlags, params};
use std::path::Path;

/// Open (or create) the SQLite database with WAL mode for better concurrent access.
pub fn open_db(path: &Path) -> rusqlite::Result<Connection> {
    let conn = Connection::open_with_flags(path, OpenFlags::default())?;
    conn.pragma_update(None, "journal_mode", &"WAL")?;
    conn.pragma_update(None, "synchronous", &"NORMAL")?;
    conn.pragma_update(None, "foreign_keys", &"ON")?;
    init_schema(&conn)?;
    Ok(conn)
}

/// Create all tables if they don't exist.
fn init_schema(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch(
        r#"
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_conversations_session ON conversations(session_id);
        CREATE INDEX IF NOT EXISTS idx_conversations_timestamp ON conversations(timestamp);

        CREATE TABLE IF NOT EXISTS preferences (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            path TEXT NOT NULL UNIQUE,
            content TEXT NOT NULL,
            indexed_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_documents_filename ON documents(filename);
        "#,
    )?;
    Ok(())
}

/// --------------------------------------------------------------------------
/// Conversation history
/// --------------------------------------------------------------------------

/// Save a user or assistant message.
pub fn save_message(
    conn: &Connection,
    session_id: &str,
    role: &str,
    content: &str,
) -> MemoryResponse {
    let now = Utc::now().to_rfc3339();
    match conn.execute(
        "INSERT INTO conversations (session_id, role, content, timestamp) VALUES (?1, ?2, ?3, ?4)",
        params![session_id, role, content, now],
    ) {
        Ok(_) => MemoryResponse::ok(serde_json::json!({
            "session_id": session_id,
            "role": role,
            "content": content,
            "timestamp": now
        })),
        Err(e) => MemoryResponse::error(format!("save_message failed: {e}")),
    }
}

/// Get recent conversation history for a session (newest first, limited).
pub fn get_history(
    conn: &Connection,
    session_id: &str,
    limit: i64,
) -> MemoryResponse {
    let mut stmt = match conn.prepare(
        "SELECT id, session_id, role, content, timestamp FROM conversations
         WHERE session_id = ?1 ORDER BY timestamp DESC LIMIT ?2",
    ) {
        Ok(s) => s,
        Err(e) => return MemoryResponse::error(format!("prepare history: {e}")),
    };

    let rows = stmt.query_map(params![session_id, limit], |row| {
        Ok(ConversationMessage {
            id: row.get(0).ok(),
            session_id: row.get(1).ok().unwrap_or_default(),
            role: row.get(2).ok().unwrap_or_default(),
            content: row.get(3).ok().unwrap_or_default(),
            timestamp: row
                .get::<_, String>(4)
                .ok()
                .and_then(|s| chrono::DateTime::parse_from_rfc3339(&s).ok())
                .map(|dt| dt.with_timezone(&Utc))
                .unwrap_or(Utc::now()),
        })
    });

    match rows {
        Ok(iter) => {
            let mut msgs: Vec<ConversationMessage> = Vec::new();
            for r in iter.flatten() {
                msgs.push(r);
            }
            msgs.reverse(); // oldest first
            MemoryResponse::ok(msgs)
        }
        Err(e) => MemoryResponse::error(format!("query history: {e}")),
    }
}

/// Get all session IDs that exist (for listing past conversations).
pub fn list_sessions(conn: &Connection) -> MemoryResponse {
    let mut stmt = match conn.prepare(
        "SELECT DISTINCT session_id FROM conversations ORDER BY MAX(timestamp) DESC",
    ) {
        Ok(s) => s,
        Err(e) => return MemoryResponse::error(format!("prepare sessions: {e}")),
    };

    let rows = stmt.query_map([], |row| row.get::<_, String>(0));
    match rows {
        Ok(iter) => {
            let sessions: Vec<String> = iter.flatten().collect();
            MemoryResponse::ok(sessions)
        }
        Err(e) => MemoryResponse::error(format!("query sessions: {e}")),
    }
}

/// --------------------------------------------------------------------------
/// Preferences (key-value)
/// --------------------------------------------------------------------------

/// Set or update a preference.
pub fn set_preference(conn: &Connection, key: &str, value: &str) -> MemoryResponse {
    let now = Utc::now().to_rfc3339();
    match conn.execute(
        "INSERT INTO preferences (key, value, updated_at) VALUES (?1, ?2, ?3)
         ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        params![key, value, now],
    ) {
        Ok(_) => MemoryResponse::ok(serde_json::json!({"key": key, "value": value})),
        Err(e) => MemoryResponse::error(format!("set_preference failed: {e}")),
    }
}

/// Get a preference by key.
pub fn get_preference(conn: &Connection, key: &str) -> MemoryResponse {
    let mut stmt = match conn.prepare("SELECT value FROM preferences WHERE key = ?1") {
        Ok(s) => s,
        Err(e) => return MemoryResponse::error(format!("prepare pref: {e}")),
    };

    match stmt.query_row(params![key], |row| row.get::<_, String>(0)) {
        Ok(value) => MemoryResponse::ok(serde_json::json!({"key": key, "value": value})),
        Err(rusqlite::Error::QueryReturnedNoRows) => {
            MemoryResponse::error(format!("preference not found: {key}"))
        }
        Err(e) => MemoryResponse::error(format!("query pref: {e}")),
    }
}

/// List all preferences.
pub fn list_preferences(conn: &Connection) -> MemoryResponse {
    let mut stmt = match conn.prepare("SELECT key, value, updated_at FROM preferences ORDER BY key") {
        Ok(s) => s,
        Err(e) => return MemoryResponse::error(format!("prepare prefs: {e}")),
    };

    let rows = stmt.query_map([], |row| {
        Ok(Preference {
            key: row.get(0).unwrap_or_default(),
            value: row.get(1).unwrap_or_default(),
            updated_at: row
                .get::<_, String>(2)
                .ok()
                .and_then(|s| chrono::DateTime::parse_from_rfc3339(&s).ok())
                .map(|dt| dt.with_timezone(&Utc))
                .unwrap_or(Utc::now()),
        })
    });

    match rows {
        Ok(iter) => {
            let prefs: Vec<Preference> = iter.flatten().collect();
            MemoryResponse::ok(prefs)
        }
        Err(e) => MemoryResponse::error(format!("query prefs: {e}")),
    }
}

/// --------------------------------------------------------------------------
/// Documents (indexed content)
/// --------------------------------------------------------------------------

/// Add or replace a document in the index.
pub fn add_document(
    conn: &Connection,
    filename: &str,
    path: &str,
    content: &str,
) -> MemoryResponse {
    let now = Utc::now().to_rfc3339();
    match conn.execute(
        "INSERT INTO documents (filename, path, content, indexed_at) VALUES (?1, ?2, ?3, ?4)
         ON CONFLICT(path) DO UPDATE SET filename = excluded.filename, content = excluded.content, indexed_at = excluded.indexed_at",
        params![filename, path, content, now],
    ) {
        Ok(_) => MemoryResponse::ok(serde_json::json!({
            "filename": filename,
            "path": path,
            "indexed_at": now
        })),
        Err(e) => MemoryResponse::error(format!("add_document failed: {e}")),
    }
}

/// Search documents by simple text match (SQL LIKE). Returns snippets.
pub fn search_documents(conn: &Connection, query: &str, limit: i64) -> MemoryResponse {
    let pattern = format!("%{query}%");
    let mut stmt = match conn.prepare(
        "SELECT id, filename, path, content FROM documents
         WHERE content LIKE ?1 OR filename LIKE ?1
         ORDER BY indexed_at DESC LIMIT ?2",
    ) {
        Ok(s) => s,
        Err(e) => return MemoryResponse::error(format!("prepare search: {e}")),
    };

    let rows = stmt.query_map(params![pattern, limit], |row| {
        let content: String = row.get(3).unwrap_or_default();
        let snippet = if content.len() > 200 {
            format!("{}...", &content[..200])
        } else {
            content
        };
        Ok(DocumentSearchResult {
            document_id: row.get(0).unwrap_or(0),
            filename: row.get(1).unwrap_or_default(),
            path: row.get(2).unwrap_or_default(),
            snippet,
        })
    });

    match rows {
        Ok(iter) => {
            let results: Vec<DocumentSearchResult> = iter.flatten().collect();
            MemoryResponse::ok(results)
        }
        Err(e) => MemoryResponse::error(format!("query search: {e}")),
    }
}

/// List all indexed documents.
pub fn list_documents(conn: &Connection) -> MemoryResponse {
    let mut stmt = match conn.prepare("SELECT id, filename, path, indexed_at FROM documents ORDER BY indexed_at DESC") {
        Ok(s) => s,
        Err(e) => return MemoryResponse::error(format!("prepare docs: {e}")),
    };

    let rows = stmt.query_map([], |row| {
        Ok(Document {
            id: row.get(0).ok(),
            filename: row.get(1).unwrap_or_default(),
            path: row.get(2).unwrap_or_default(),
            content: String::new(), // not returned in list
            indexed_at: row
                .get::<_, String>(3)
                .ok()
                .and_then(|s| chrono::DateTime::parse_from_rfc3339(&s).ok())
                .map(|dt| dt.with_timezone(&Utc))
                .unwrap_or(Utc::now()),
        })
    });

    match rows {
        Ok(iter) => {
            let docs: Vec<Document> = iter.flatten().collect();
            MemoryResponse::ok(docs)
        }
        Err(e) => MemoryResponse::error(format!("query docs: {e}")),
    }
}

/// Delete a document by path.
pub fn delete_document(conn: &Connection, path: &str) -> MemoryResponse {
    match conn.execute("DELETE FROM documents WHERE path = ?1", params![path]) {
        Ok(0) => MemoryResponse::error(format!("document not found: {path}")),
        Ok(_) => MemoryResponse::ok(serde_json::json!({"deleted": path})),
        Err(e) => MemoryResponse::error(format!("delete doc: {e}")),
    }
}
