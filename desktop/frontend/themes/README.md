# Pluggable Themes Directory (`desktop/themes/`)

Every visual theme in **Gemini Desktop DevKit** lives in its own isolated folder here so contributors and users can customize or add new skins without modifying any application code.

## Folder Structure

```text
desktop/themes/
├── registry.json             # Built-in theme index
├── celestia-daylight/        # 白昼 · 云海 (Default)
│   ├── theme.json            # Theme metadata & swatches
│   └── tokens.css            # CSS custom properties
├── celestia-dawn/            # 晨曦 · 破晓
│   ├── theme.json
│   └── tokens.css
└── celestia-starlight/       # 星穹 · 天空蓝
    ├── theme.json
    └── tokens.css
```

## Creating Your Own Theme (1 Minute)

1. Copy any existing theme folder (e.g., `celestia-daylight/`) to `desktop/themes/my-theme/`.
2. Edit `theme.json` (`id`, `name`, `desc`, `swatches`) and `tokens.css` (CSS variables).
3. Add `"my-theme"` to `desktop/themes/registry.json` (or drop it into `%APPDATA%\gemini-desktop-devkit\themes\` in the packaged desktop build).
4. Restart or click **皮肤工坊** to switch immediately.
