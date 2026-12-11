"""Update triggerLogin in tunnel-mcp-manager.js to support browser (no-code) and device-code modes."""

from __future__ import annotations

from pathlib import Path

JS = Path(__file__).resolve().parents[2] / "desktop" / "frontend" / "tunnel-mcp-manager.js"
txt = JS.read_text(encoding="utf-8")

txt = txt.replace(
    'async function triggerLogin(provider) {',
    'async function triggerLogin(provider, mode = "browser") {',
)
txt = txt.replace(
    'body: JSON.stringify({ provider }),',
    'body: JSON.stringify({ provider, mode }),',
)
txt = txt.replace(
    '获取权限代码并打开 Microsoft 授权网址',
    '一键浏览器授权（免输代码）',
)
txt = txt.replace(
    'triggerLogin("microsoft");',
    'triggerLogin("microsoft", "browser");',
)
txt = txt.replace(
    '重新获取 Microsoft 代码',
    '设备码授权（获取权限代码）',
)
# Make step 2 button explicitly use device code mode
txt = txt.replace(
    'document.getElementById("tm-login-ms-btn").addEventListener("click", () => {\n      triggerLogin("microsoft", "browser");',
    'document.getElementById("tm-login-ms-btn").addEventListener("click", () => {\n      triggerLogin("microsoft", "device");',
)

JS.write_text(txt, encoding="utf-8")
print("Updated tunnel-mcp-manager.js")
