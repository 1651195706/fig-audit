# Local Studio MCP / 本地接入

Run with Python 3.9+ on macOS or Linux. No installation or listener is needed. Use a trusted local MCP client. A client can read local files and select writable workspaces with your account's permissions. Export stays under the selected workspace. Legacy audit tools accept their own output paths. MCP does not send files anywhere on its own. Review the host application's data-sharing settings before using sensitive material.

仅使用可信客户端。MCP 走标准输入输出，客户端可指定本机目录。处理未发表数据前，请检查宿主的隐私设置。以下配置是本地示例，未在各客户端实机加载。合并到已有配置，保留其他服务。下方命令可直接从项目根目录生成当前机器的绝对路径配置。

## Generate ready-to-paste entries / 生成可粘贴配置

Run this once from the checkout. It prints a TOML block for Codex followed by a JSON object shared by Claude Desktop, Cursor and Antigravity. It edits no settings.

```sh
python3 - <<'PY'
import json
from pathlib import Path
src = str(Path("src").resolve())
assert (Path(src)/"fig_audit"/"mcp_server.py").is_file()
args = ["-m","fig_audit.mcp_server"]
env = {"PYTHONPATH":src,"PYTHONDONTWRITEBYTECODE":"1"}
print('[mcp_servers.biofig]\ncommand = "python3"\nargs =',json.dumps(args))
print('[mcp_servers.biofig.env]')
for k,v in env.items():
    print(k,'=',json.dumps(v,ensure_ascii=False))
print()
print(json.dumps({"mcpServers":{"biofig":{"command":"python3","args":args,"env":env}}},indent=2,ensure_ascii=False))
PY
```

### Codex

Merge the TOML entry in your Codex MCP configuration (typically `~/.codex/config.toml`). Replace the example absolute source path if using this sample instead of the generator.

```toml
[mcp_servers.biofig]
command = "python3"
args = ["-m", "fig_audit.mcp_server"]
[mcp_servers.biofig.env]
PYTHONPATH = "/path/to/fig-audit/src"
PYTHONDONTWRITEBYTECODE = "1"
```

### Claude Desktop, Cursor and Antigravity

Merge `biofig` under `mcpServers`. Use the generated absolute source path. Client configuration locations vary by version.

| Client | Local configuration |
|---|---|
| Claude Desktop | Developer settings → Edit Config, macOS `claude_desktop_config.json` |
| Cursor | Project `.cursor/mcp.json` or the client's MCP settings |
| Antigravity | MCP server manager → raw MCP configuration, `mcp_config.json` |

```json
{
  "mcpServers": {
    "biofig": {
      "command": "python3",
      "args": ["-m", "fig_audit.mcp_server"],
      "env": {
        "PYTHONPATH": "/path/to/fig-audit/src",
        "PYTHONDONTWRITEBYTECODE": "1"
      }
    }
  }
}
```

## Verify / 核对

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m fig_audit.mcp_server <<'RPC'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"local","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"studio_catalog","arguments":{}}}
RPC
```

Expect three replies. Tool results are JSON strings in `result.content[0].text`. Check `isError` and JSON-RPC errors. The twelve tools are `init_manifest`, `audit_revision`, `preflight_submission`, `studio_catalog`, `studio_create_session`, `studio_edit_scene`, `studio_lint_scene`, `studio_history`, `studio_export_bundle`, `canvas_search_icons`, `canvas_create_project` and `canvas_edit_project`. A module import error usually means `PYTHONPATH` does not point at the folder containing `fig_audit`.

Use [biofig-studio](../skills/biofig-studio/SKILL.md) as a local skill. Mount the entire `skills/biofig-studio` directory in a supported project skills location such as `.agents/skills/biofig-studio` for Codex, `.claude/skills/biofig-studio` for Claude Code or `.agent/skills/biofig-studio` for Antigravity. Where a client only supports MCP, supply the Markdown as instructions separately. Mounting the skill does not configure the server.

将技能目录整体挂载到宿主支持的项目技能目录。若宿主仅支持 MCP，可单独提供 Markdown 工作流。配置服务器与加载技能是两个独立步骤。不要在共享配置中提交私人路径。
