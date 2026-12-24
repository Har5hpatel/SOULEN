use serde::{Deserialize, Serialize};
use uuid::Uuid;
use chrono::{DateTime, Utc};

/// A single message in a conversation.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConversationMessage {
    pub id: Option<i64>,
    pub session_id: String,
    pub role: String,        // "user" or "assistant"
    pub content: String,
    pub timestamp: DateTime<Utc>,
}

/// A user preference (key-value store).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Preference {
    pub key: String,
    pub value: String,
    pub updated_at: DateTime<Utc>,
}

/// A document that has been indexed for retrieval.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Document {
    pub id: Option<i64>,
    pub filename: String,
    pub path: String,
    pub content: String,
    pub indexed_at: DateTime<Utc>,
}

/// A search result from document retrieval.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DocumentSearchResult {
    pub document_id: i64,
    pub filename: String,
    pub path: String,
    pub snippet: String,
}

/// Response envelope for CLI communication.
#[derive(Debug, Serialize, Deserialize)]
#[serde(tag = "status", content = "data")]
pub enum MemoryResponse {
    #[serde(rename = "ok")]
    Ok(serde_json::Value),
    #[serde(rename = "error")]
    Error(String),
}

impl MemoryResponse {
    pub fn ok(data: impl Serialize) -> Self {
        MemoryResponse::Ok(serde_json::to_value(data).unwrap_or(serde_json::Value::Null))
    }

    pub fn error(msg: impl Into<String>) -> Self {
        MemoryResponse::Error(msg.into())
    }
}

/// Generate a new session ID.
pub fn new_session_id() -> String {
    Uuid::new_v4().to_string()
}
