import asyncio
import aiohttp
from stokercloud.client import Client

async def test():
    async with aiohttp.ClientSession() as session:
        client = Client("icalvo", session)
        print("Authenticating...")
        await client.authenticate()
        print("Getting data...")
        data = await client.async_get_data()
        controller = client.controller_data()
        
        print(f"\n✅ Success!")
        print(f"Boiler Temp: {controller.boilertemp}")
        print(f"DHW: {controller.dhw}")
        print(f"Pump: {controller.output_pump}")
        print(f"Running: {controller.running}")
        print(f"Alarm: {controller.alarm}")

asyncio.run(test())