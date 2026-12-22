# Club Penguin: Game Day! Wii Server

Minimal custom server for Club Penguin Game Day for the Wii, I built it cuz I was bored

## What works
- Account creation
- Cosmetics Saving to each account
- Uploading Coins (though useless without an acutal Club Penguin server/database)
- Saving uploaded coins

## Self hosting

Install the requirements by running

```
pip install -r requirements.txt
```

Then run

```
py main.py
```

HTTPS is not required.

## Patching the game

Two game files need to be patched:

1. `main.dol`
2. `penguin_maker.rso`

### Patching `main.dol`

 The offsets are file offsets in `main.dol`:

| Offset | Change from |  to |
|---|---|---|
| `0x331670` | `https://naswii.test.nintendowifi.net/ac` | `http://{your_domain}/ac` |
| `0x331698` | `https://naswii.nintendowifi.net/ac` | `http://{your_domain}/ac` |
| `0x3316BC` | `https://naswii.dev.nintendowifi.net/ac` | `http://{your_domain}/ac` |
| `0x3316F0` | `https://naswii.test.nintendowifi.net/pr` | `http://{your_domain}/pr` |
| `0x331718` | `https://naswii.nintendowifi.net/pr` | `http://{your_domain}/pr` |
| `0x33173C` | `https://naswii.dev.nintendowifi.net/pr` | `http://{your_domain}/pr` |

{your_domain} ofcourse, being your own domain.

### Patching `penguin_maker.rso`

* Open `files\penguin_maker.rso`
* At offset `0x4C898`, change this line from:

```
https://console.clubpenguin.com/submit.php
```

to:

```
http://{your_domain}/submit.php
```

* Fill everything left over with `00` bytes (the file stays `1114208` bytes).
* Save it and put it back in the game files

(I might do a patcher for this in the future if needed)

## Credits

[Solaryn](https://github.com/l700n): Server

[dwc_network_server_emulator](https://github.com/polaris-/dwc_network_server_emulator): Nintendo Wi-Fi `/ac` and `/pr` logic is based on it

[sticks-stuff](https://github.com/sticks-stuff)'s [club-penguin-game-day-server](https://github.com/sticks-stuff/club-penguin-game-day-server): helped with some of the `submit.php` behaviour

## And

* The `submit.php` handling is literally a working guess. If you find a request ID that isn't handled, check `unknown_requests.log` and open an issue.
