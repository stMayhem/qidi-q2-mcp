# QIDI Q2 MCP

**English** · [Русский](README.ru.md)

Check print progress, temperatures, and QIDI Box filament slots from an MCP client.
This read-only [Model Context Protocol](https://modelcontextprotocol.io/) server
runs locally and queries your QIDI Q2 through Moonraker. It cannot start a print,
turn on a heater, or change printer settings.

Requires Python 3.9 or later and an MCP client that supports stdio. The server
uses only the Python standard library.

## Quick start

1. Copy [config.example.json](config.example.json) to `config.local.json` next to `server.py`.
2. Set `QIDI_HOST` in the copy to your printer's private IPv4 address. Leave out the protocol and port.
3. Configure your MCP client to run `python3` with two arguments, `-I` and the absolute path to `server.py`.
4. Restart the MCP server and call `printer_status` to check the connection.

For Codex, replace the example path below with the path to your copy of the script.

```toml
[mcp_servers.qidi_q2]
command = "python3"
args = ["-I", "/path/to/qidi-q2-mcp/server.py"]
```

## Tools

All tools take zero arguments.

| Tool | What you can check |
| --- | --- |
| `printer_status` | Job state, file name, progress, layer counts, and temperatures reported by the printer |
| `box_status` | Filament in slots 1–4 of each box, the loaded slot, humidity, temperature, and drying status when available |
| `camera_snapshot` | A single image from `/webcam/?action=snapshot`. Disabled by default |

Box data varies by firmware. The server supports `box_extras`, `multi_color_controller`,
and firmware that uses `box_drying_state` with `save_variables`. A slot with
`inserted: null` has an unknown state. Saved values can be stale. Before printing,
match the physical spools to the current slots in QIDI Studio.

## Configuration

You can skip the JSON file and set `QIDI_HOST` in the MCP client's environment.
Environment variables override individual JSON settings. To use a different file,
set the `QIDI_CONFIG` environment variable to its path. The file must exist.
JSON values must be strings. The server rejects unknown keys.

| Setting | Purpose | Default |
| --- | --- | --- |
| `QIDI_HOST` | Printer's private IPv4 address | Required |
| `QIDI_PORT` | HTTP port. Allowed values are `80`, `7125`, and `10088` | `80` |
| `QIDI_CAMERA` | Set to `1` to enable snapshots or `0` to disable them | `0` |
| `QIDI_CATALOG` | Path to QIDI Studio's `officiall_filas_list.cfg` to look up material names, vendors, and colors | Empty. Firmware codes remain available |
| `QIDI_AUDIT` | Tool call log | `~/.qidi-q2-audit.jsonl` |
| `QIDI_SCHEMA` | Report written by `diagnose.py` | `q2-schema.json` |

Relative paths in JSON start in the directory containing the configuration file.
Paths from the environment and the default report path start in the working directory.
You can use `~` for your home directory. Parent directories must exist, and tool
calls require write access to the log.

## Privacy and network access

Use a trusted local network. The server uses HTTP without TLS or authentication.
It does not verify the printer's identity or follow redirects. Your client may
send responses, including file names and snapshots, to a model. If you enable
the camera, configure the client to ask for approval before each snapshot.

The log records the time, tool name, and outcome of each call. It omits response
contents. Keep local settings, logs, and diagnostic reports out of Git.

## Tests and diagnostics

Run `python3 -m unittest -v` from the repository root. Tests use temporary settings
and simulated responses, so you can run them without a printer.

Run `python3 diagnose.py` to query a real printer and save field names, types,
and counts to the report. Add `--show-values` to display Box readings in the
terminal. Diagnostic messages and some server errors are in Russian.
