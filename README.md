# stokercloud-client

Async Python client for the StokerCloud **v16** API, the backend of https://v16.stokercloud.dk/.
It is used by the [NBE Stoker Cloud Home Assistant integration](https://github.com/vurrut/homeassistant-stokercloud).

The client needs a **user name and password**. It logs in the same way as the web app and gets
`credentials: "full"`, which allows both reading and writing.

```python
import aiohttp
from stokercloud import Client

async with aiohttp.ClientSession() as session:
    client = Client("myuser", session, password="secret")
    data = await client.async_get_controller_data()
    print(data.boilertemp, data.wantedboilertemp, data.state_label)

    await client.async_set_boiler_temp(72)   # boiler.temp
    await client.async_set_dhw_temp(55)      # hot_water.temp
    await client.async_set_value("boiler.diff_under", 5)  # any setting id
    limits = await client.async_get_menu("boiler")        # {"boiler.temp": {"min":0,"max":85,"val":"70"}, ...}
```

## API notes

Base URL: `https://stokercloud.dk/v16bckbeta/dataout2/`

| Call | Method | Notes |
|---|---|---|
| `login.php?user=&password=` | POST | `{"status":0,"credentials":"full","token":...}` or `{"status":1,"message":"Bad user or bad password"}` |
| `controllerdata2.php?screen=&token=` | GET | live data |
| `getmenudata.php?menu=boiler&token=` | GET | settings, with `min`, `max`, `factor` and `val` |
| `updatevalue.php?menu=<id>&name=<id>&token=&value=` | POST | `{"status":"0","onlineandsaved":1,"secs_to_next_update":N}` |

When a token is expired or invalid, the server **does not** return 401. It returns HTTP 200
with a demo installation's data, and `weatherdata[0].value` is `"tokenexpired"`. The client
detects this, logs in again and retries the call once.

A read-only token (from a login without a password) gets `{"status":"1","message":"Bad user or password"}`
when it tries to write.

## Tests

```bash
pip install -e . pytest
pytest tests
STOKERCLOUD_USER=... STOKERCLOUD_PASSWORD=... python scripts/live_test.py          # live, read only
STOKERCLOUD_USER=... STOKERCLOUD_PASSWORD=... python scripts/live_test.py --write  # re-writes current setpoints (no-op)
```
