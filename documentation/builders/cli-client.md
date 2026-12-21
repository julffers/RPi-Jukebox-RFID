# CLI Client

The CLI (command line interface) client can be used to send [RPC commands](./rpc-commands.md) from command line to Phoniebox.
It sends them to the HTTP RPC endpoint of the Jukebox (`POST /api/v1/rpc`), the same interface the Web App uses.

## Installation

* Install prerequisites: `sudo apt-get install gcc`
* Change to directory: `cd ~/RPi-Jukebox-RFID/src/cli_client`
* Compile CLI client: `gcc pbc.c -o pbc -Wall`

## Usage

* Get help info: `./pbc -h`
* Example shutdown: `./pbc -p host -o shutdown`
* Example with a keyword argument: `./pbc -p volume -o ctrl -m set_volume volume:20`

By default the client connects to `http://localhost:5556/api/v1/rpc` on the Phoniebox itself.
From another computer in the network, use the Web App address: `./pbc -a http://<phoniebox>/api/v1/rpc -p host -o shutdown`.

Without the CLI client, any HTTP client sends the same request:

```bash
curl -H 'Content-Type: application/json' \
  -d '{"package": "host", "plugin": "shutdown", "id": 1}' \
  http://localhost:5556/api/v1/rpc
```

See also [RPC Commands](./rpc-commands.md) reference.

## With a password for the Web App

When a [password](webapp-settings.md) is set, the CLI client and the Python tools on the
Phoniebox keep working without it. They read an access token from
`shared/settings/api_token`, which only the user running the Jukebox can read.

`pbc` finds the file relative to its own location, so leave it in `src/cli_client`.
Use `curl` with the header `Authorization: Bearer <token>`.

From another computer, run the client through SSH:
`ssh USER@PHONIEBOX_HOST RPi-Jukebox-RFID/src/cli_client/pbc -p host -o shutdown`.

## Reference

* <https://www.jsonrpc.org/specification>
