# CLI Client

The CLI (command line interface) client can be used to send [RPC commands](./rpc-commands.md) from command line to Phoniebox.

## Installation

* Install prerequisites: `sudo apt-get install libczmq-dev`
* Change to directory: `cd ~/RPi-Jukebox-RFID/src/cli_client`
* Compile CLI client: `gcc pbc.c -o pbc -lzmq -Wall`

## Usage

* Get help info: `./pbc -h`
* Example shutdown: `./pbc -p host -o shutdown`

See also [RPC Commands](./rpc-commands.md) reference.

## Remote access

The ZeroMQ RPC server (port `5555`) and event publisher (port `5558`) have no
authentication. By default they only accept connections from the Phoniebox itself.
To use the CLI client or other native clients from another computer, set the bind
address in `shared/settings/jukebox.yaml` and restart the Jukebox service:

```yaml
rpc:
  bind_address: 0.0.0.0
publishing:
  bind_address: 0.0.0.0
```

Only do this in a network where you trust every device.

## Reference

* <https://zeromq.org/>
* <https://www.jsonrpc.org/specification>
