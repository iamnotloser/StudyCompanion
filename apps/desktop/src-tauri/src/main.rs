use tauri::Manager;

#[tauri::command]
fn show_companion(app: tauri::AppHandle) -> Result<(), String> {
    let window = app.get_webview_window("floating").ok_or("找不到悬浮窗口")?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())
}

#[tauri::command]
fn drag_companion(window: tauri::WebviewWindow) -> Result<(), String> {
    if window.label() != "floating" { return Err("仅允许拖动宠物窗口".into()); }
    window.start_dragging().map_err(|error| error.to_string())
}

#[tauri::command]
fn hide_companion(window: tauri::WebviewWindow) -> Result<(), String> {
    if window.label() != "floating" { return Err("仅允许隐藏宠物窗口".into()); }
    window.hide().map_err(|error| error.to_string())
}

#[tauri::command]
fn resize_companion(window: tauri::WebviewWindow, expanded: bool) -> Result<(), String> {
    if window.label() != "floating" { return Err("仅允许调整宠物窗口".into()); }
    let (width, height) = if expanded { (290.0, 330.0) } else { (130.0, 204.0) };
    window.set_size(tauri::LogicalSize::new(width, height)).map_err(|error| error.to_string())
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![show_companion, drag_companion, hide_companion, resize_companion])
        .on_window_event(|window, event| {
            if window.label() == "floating" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("failed to run application");
}
