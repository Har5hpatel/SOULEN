use clap::{Parser, Subcommand};
use soulen_memory::db::open_db;
use soulen_memory::models::MemoryResponse;
use std::path::PathBuf;

/// Default database path: next to the executable in a `data/` folder.
fn default_db_path() -> PathBuf {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|p| p.to_path_buf()))
        .unwrap_or_else(|| std::env::current_dir().unwrap_or_default())
        .join("data")
        .join("soulen_memory.db")
}

/// SOULEN Memory CLI — Rust-backed memory layer for SOULEN AI assistant.
///
/// Communicates with Python via stdout JSON. Each command prints exactly one
/// MemoryResponse JSON object to stdout and exits.
#[derive(Parser, Debug)]
#[command(author, version, about = "SOULEN Memory Service (Rust)", long_about = None)]
struct Cli {
    #[arg(short = 'd', long = "db", value_name = "PATH", default_value = "")]
    db_path: String,

    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    /// Save a conversation message
    SaveMessage {
        #[arg(short, long)]
        session: String,
        #[arg(short, long)]
        role: String,
        #[arg(short, long)]
        content: String,
    },

    /// Get recent conversation history for a session
    GetHistory {
        #[arg(short, long)]
        session: String,
        #[arg(short, long, default_value = "20")]
        limit: i64,
    },

    /// List all known session IDs
    ListSessions,

    /// Set a user preference (key-value)
    SetPreference {
        #[arg(short, long)]
        key: String,
        #[arg(short, long)]
        value: String,
    },

    /// Get a user preference by key
    GetPreference {
        #[arg(short, long)]
        key: String,
    },

    /// List all preferences
    ListPreferences,

    /// Add or replace a document in the index
    AddDocument {
        #[arg(short, long)]
        filename: String,
        #[arg(short, long)]
        path: String,
        #[arg(short, long)]
        content: String,
    },

    /// Search documents by text match
    SearchDocuments {
        #[arg(short, long)]
        query: String,
        #[arg(short, long, default_value = "10")]
        limit: i64,
    },

    /// List all indexed documents
    ListDocuments,

    /// Delete a document by path
    DeleteDocument {
        #[arg(short, long)]
        path: String,
    },
}

fn main() {
    let cli = Cli::parse();

    let db_path = if cli.db_path.is_empty() {
        default_db_path()
    } else {
        PathBuf::from(cli.db_path)
    };

    // Ensure parent directory exists
    if let Some(parent) = db_path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }

    let conn = match open_db(&db_path) {
        Ok(c) => c,
        Err(e) => {
            let resp = MemoryResponse::error(format!("cannot open database: {e}"));
            println!("{}", serde_json::to_string(&resp).unwrap());
            std::process::exit(1);
        }
    };

    let response = match cli.command {
        Commands::SaveMessage {
            session,
            role,
            content,
        } => soulen_memory::db::save_message(&conn, &session, &role, &content),

        Commands::GetHistory { session, limit } => {
            soulen_memory::db::get_history(&conn, &session, limit)
        }

        Commands::ListSessions => soulen_memory::db::list_sessions(&conn),

        Commands::SetPreference { key, value } => {
            soulen_memory::db::set_preference(&conn, &key, &value)
        }

        Commands::GetPreference { key } => soulen_memory::db::get_preference(&conn, &key),

        Commands::ListPreferences => soulen_memory::db::list_preferences(&conn),

        Commands::AddDocument {
            filename,
            path,
            content,
        } => soulen_memory::db::add_document(&conn, &filename, &path, &content),

        Commands::SearchDocuments { query, limit } => {
            soulen_memory::db::search_documents(&conn, &query, limit)
        }

        Commands::ListDocuments => soulen_memory::db::list_documents(&conn),

        Commands::DeleteDocument { path } => soulen_memory::db::delete_document(&conn, &path),
    };

    // Print exactly one JSON object to stdout for Python to parse.
    match serde_json::to_string(&response) {
        Ok(json) => println!("{json}"),
        Err(e) => {
            let err = MemoryResponse::error(format!("serialize response: {e}"));
            let _ = println!("{}", serde_json::to_string(&err).unwrap());
        }
    }
}
