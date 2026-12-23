//! Tauri shell for the Devora AI frontend.
//!
//! The UI talks to the FastAPI backend over HTTP/WebSocket, so the Rust side
//! only exposes shell-level helpers.

#[tauri::command]
fn app_version() -> String {
    env!("CARGO_PKG_VERSION").to_string()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![app_version])
        .run(tauri::generate_context!())
        .expect("error while running the Devora desktop shell");
}
