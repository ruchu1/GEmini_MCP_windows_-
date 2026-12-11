use std::fs::OpenOptions;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Manager, WindowEvent,
};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct BridgeState(Mutex<Option<Child>>);

fn log_launcher(msg: &str) {
    if let Ok(appdata) = std::env::var("APPDATA") {
        let dir = PathBuf::from(appdata).join("gemini-desktop-devkit");
        let _ = std::fs::create_dir_all(&dir);
        if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(dir.join("launcher.log")) {
            let _ = writeln!(f, "{}", msg);
        }
    }
}

fn is_bridge_listening() -> bool {
    let addr: SocketAddr = "127.0.0.1:8765".parse().unwrap();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(300)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(400)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(300)));
    let req = b"GET /_desktop/api/status HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nConnection: close\r\n\r\n";
    if stream.write_all(req).is_err() {
        return false;
    }
    let mut buf = [0u8; 512];
    let Ok(n) = stream.read(&mut buf) else {
        return false;
    };
    let head = String::from_utf8_lossy(&buf[..n]);
    head.starts_with("HTTP/1.1 200") || head.starts_with("HTTP/1.0 200")
}

fn notify_bridge_stop_tunnel() {
    let addr: SocketAddr = "127.0.0.1:8765".parse().unwrap();
    if let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(250)) {
        let _ = stream.set_write_timeout(Some(Duration::from_millis(250)));
        let _ = stream.set_read_timeout(Some(Duration::from_millis(350)));
        let body = r#"{"shutdown_port":true}"#;
        let req = format!(
            "POST /_desktop/api/tunnel/stop HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
            body.len(),
            body
        );
        let _ = stream.write_all(req.as_bytes());
        let mut buf = [0u8; 256];
        let _ = stream.read(&mut buf);
    }
}

#[cfg(target_os = "windows")]
fn force_cleanup_tunnels_and_port(port: u16) {
    let self_pid = std::process::id();
    let script = format!(
        "$port={}; $selfPid={}; \
         foreach ($n in @('devtunnel','cloudflared','devkit-bridge')) {{ \
           Get-Process -Name $n -ErrorAction SilentlyContinue | ForEach-Object {{ \
             if ($_.Id -ne $selfPid) {{ Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }} \
           }} \
         }}; \
         Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object {{ \
           $p=[int]$_.OwningProcess; \
           if ($p -gt 4 -and $p -ne $selfPid) {{ Stop-Process -Id $p -Force -ErrorAction SilentlyContinue }} \
         }}",
        port, self_pid
    );
    let mut cmd = Command::new("powershell");
    cmd.args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", &script])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW);
    let _ = cmd.status();
}

#[cfg(not(target_os = "windows"))]
fn force_cleanup_tunnels_and_port(_port: u16) {}

fn find_bridge_executable() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?;
    let candidates = [
        dir.join("devkit-bridge.exe"),
        dir.join("devkit-bridge-x86_64-pc-windows-msvc.exe"),
        dir.join("binaries").join("devkit-bridge.exe"),
        dir.join("binaries").join("devkit-bridge-x86_64-pc-windows-msvc.exe"),
    ];
    candidates.into_iter().find(|p| p.is_file())
}

fn spawn_bridge_sidecar(app: &tauri::App) {
    if is_bridge_listening() {
        log_launcher("8765 already listening, reusing existing bridge");
        return;
    }
    let Some(bridge_path) = find_bridge_executable() else {
        log_launcher("devkit-bridge.exe not found next to devkit-desktop.exe");
        return;
    };

    let mut cmd = Command::new(&bridge_path);
    cmd.args(["--use-desktop-config", "--host", "127.0.0.1", "--port", "8765"])
        .env("PYTHONUTF8", "1")
        .env("PYTHONIOENCODING", "utf-8:replace")
        .stdin(Stdio::null());
    if let Ok(appdata) = std::env::var("APPDATA") {
        let dir = PathBuf::from(appdata).join("gemini-desktop-devkit");
        let _ = std::fs::create_dir_all(&dir);
        if let Ok(log_out) = OpenOptions::new().create(true).append(true).open(dir.join("bridge.log")) {
            if let Ok(log_err) = log_out.try_clone() {
                cmd.stdout(Stdio::from(log_out)).stderr(Stdio::from(log_err));
            } else {
                cmd.stdout(Stdio::null()).stderr(Stdio::null());
            }
        } else {
            cmd.stdout(Stdio::null()).stderr(Stdio::null());
        }
    } else {
        cmd.stdout(Stdio::null()).stderr(Stdio::null());
    }
    if let Some(parent) = bridge_path.parent() {
        cmd.current_dir(parent);
    }
    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);

    match cmd.spawn() {
        Ok(child) => {
            log_launcher(&format!("spawned {:?} pid={}", bridge_path, child.id()));
            if let Ok(mut guard) = app.state::<BridgeState>().0.lock() {
                *guard = Some(child);
            }
        }
        Err(e) => log_launcher(&format!("failed to spawn {:?}: {}", bridge_path, e)),
    }
}

fn stop_bridge_sidecar(app: &tauri::AppHandle) {
    log_launcher("stopping tunnel, bridge sidecar, and releasing port 8765");
    notify_bridge_stop_tunnel();
    if let Ok(mut guard) = app.state::<BridgeState>().0.lock() {
        if let Some(mut child) = guard.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
    force_cleanup_tunnels_and_port(8765);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(BridgeState(Mutex::new(None)))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            spawn_bridge_sidecar(app);

            let show_item = MenuItem::with_id(app, "show", "打开主窗口", true, None::<&str>)?;
            let quit_item = MenuItem::with_id(app, "quit", "退出并释放 8765 端口", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show_item, &quit_item])?;

            let mut tray_builder = TrayIconBuilder::with_id("devkit-tray")
                .menu(&menu)
                .tooltip("一键版MCP_Gemini")
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.unminimize();
                            let _ = window.set_focus();
                        }
                    }
                    "quit" => {
                        stop_bridge_sidecar(app);
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        let app = tray.app_handle();
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.unminimize();
                            let _ = window.set_focus();
                        }
                    }
                });

            if let Some(icon) = app.default_window_icon() {
                tray_builder = tray_builder.icon(icon.clone());
            }
            tray_builder.build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let app = window.app_handle().clone();
                stop_bridge_sidecar(&app);
                app.exit(0);
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running DevKit Desktop");
}
