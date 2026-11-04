"""Live smoke test against the real StokerCloud API.

    STOKERCLOUD_USER=... STOKERCLOUD_PASSWORD=... python scripts/live_test.py [--write]

Without ``--write`` it only reads. With ``--write`` it re-writes the *current*
boiler and DHW setpoints (a no-op on the boiler) to prove the write path works.
"""
import asyncio
import os
import sys

import aiohttp

from stokercloud import Client


async def main(write: bool) -> None:
    user = os.environ["STOKERCLOUD_USER"]
    password = os.environ["STOKERCLOUD_PASSWORD"]
    async with aiohttp.ClientSession() as session:
        client = Client(user, session, password=password)
        await client.authenticate()
        print(f"login ok, can_write={client.can_write}")

        cd = await client.async_get_controller_data()
        print(cd)
        for attr in (
            "boilertemp", "wantedboilertemp", "dhw", "dhwwanted", "smoketemp", "oxygen",
            "boiler_kwh", "boiler_power_pct", "consumption_day", "consumption_total",
            "outdoor_temperature", "hopper_level", "state", "state_label", "running",
            "alarm", "output_pump",
        ):
            print(f"  {attr:22} {getattr(cd, attr)!r}")

        boiler = await client.async_get_menu("boiler")
        dhw = await client.async_get_menu("hot_water")
        print("boiler.temp", boiler.get("boiler.temp"))
        print("hot_water.temp", dhw.get("hot_water.temp"))

        if write:
            cur_boiler = float(boiler["boiler.temp"]["val"])
            cur_dhw = float(dhw["hot_water.temp"]["val"])
            print("write boiler.temp ->", await client.async_set_boiler_temp(cur_boiler))
            print("write hot_water.temp ->", await client.async_set_dhw_temp(cur_dhw))

            # Simulate an expired token: the client must log in again and still write.
            client._token = "0" * 32
            print("write after bad token ->", await client.async_set_boiler_temp(cur_boiler))
            client._token = "0" * 32
            cd = await client.async_get_controller_data()
            print("read after bad token ->", cd)


if __name__ == "__main__":
    asyncio.run(main("--write" in sys.argv))
