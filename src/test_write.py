"""Test write operations with password authentication."""
import asyncio
import aiohttp
import sys
import getpass

sys.path.insert(0, 'src')

from stokercloud.client import Client


async def test_write_with_password(username: str, password: str):
    """Test writing values with password authentication."""
    
    async with aiohttp.ClientSession() as session:
        # Create client WITH password
        client = Client(username, session, password=password)
        
        print("=" * 60)
        print("Stokercloud Write Operations Test (WITH PASSWORD)")
        print("=" * 60)
        
        # Authenticate with password
        print("\n🔐 Authenticating with password...")
        await client.authenticate()
        print(f"✅ Authenticated! Token: {client._token[:20]}...")
        print(f"✅ API Base: {client._api_base}")
        
        # Get current values
        print("\n📡 Getting current values...")
        await client.async_get_data()
        controller = client.controller_data()
        
        current_boiler = float(controller.wantedboilertemp.value) if controller.wantedboilertemp else 60
        current_dhw = float(controller.dhwwanted.value) if controller.dhwwanted else 60
        
        print(f"✅ Current Boiler Target: {current_boiler}°C")
        print(f"✅ Current DHW Target: {current_dhw}°C")
        
        # Test write
        test_temp = current_boiler + 1
        print(f"\n🔧 Testing: Setting boiler temp to {test_temp}°C...")
        
        try:
            success = await client.async_set_boiler_temp(test_temp)
            if success:
                print("✅ Write command sent successfully!")
                
                # Wait and verify
                print("\n⏳ Waiting 5 seconds for change to propagate...")
                await asyncio.sleep(5)
                
                print("📡 Reading back to verify...")
                await client.async_get_data()
                controller = client.controller_data()
                new_value = float(controller.wantedboilertemp.value) if controller.wantedboilertemp else 60
                
                print(f"✅ New value: {new_value}°C")
                
                if new_value == test_temp:
                    print(f"\n🎉 SUCCESS! Temperature changed from {current_boiler}°C to {new_value}°C")
                    
                    # Change it back
                    print(f"\n🔧 Changing back to original {current_boiler}°C...")
                    await client.async_set_boiler_temp(current_boiler)
                    await asyncio.sleep(2)
                    await client.async_get_data()
                    controller = client.controller_data()
                    final_value = float(controller.wantedboilertemp.value) if controller.wantedboilertemp else 60
                    print(f"✅ Restored to: {final_value}°C")
                else:
                    print(f"\n⚠️ Value didn't change. Still {new_value}°C")
                    print("Response might need different parameters or there's a delay")
            else:
                print("❌ Write command failed")
                
        except Exception as e:
            print(f"❌ Error: {e}")
            import traceback
            traceback.print_exc()
        
        # Interactive mode
        print("\n" + "=" * 60)
        print("Interactive Mode")
        print("=" * 60)
        
        response = input("\nDo you want to try changing temperatures manually? (yes/no): ")
        
        if response.lower() == 'yes':
            while True:
                print("\nOptions:")
                print("1. Change boiler temperature")
                print("2. Change DHW temperature")
                print("3. Exit")
                
                choice = input("\nChoice: ")
                
                if choice == '1':
                    try:
                        new_temp = float(input(f"Enter new boiler temperature (current: {current_boiler}°C): "))
                        print(f"🔧 Setting boiler temp to {new_temp}°C...")
                        await client.async_set_boiler_temp(new_temp)
                        await asyncio.sleep(2)
                        await client.async_get_data()
                        controller = client.controller_data()
                        actual = float(controller.wantedboilertemp.value) if controller.wantedboilertemp else 60
                        print(f"✅ Current value: {actual}°C")
                    except Exception as e:
                        print(f"❌ Error: {e}")
                
                elif choice == '2':
                    try:
                        new_temp = float(input(f"Enter new DHW temperature (current: {current_dhw}°C): "))
                        print(f"🔧 Setting DHW temp to {new_temp}°C...")
                        await client.async_set_dhw_temp(new_temp)
                        await asyncio.sleep(2)
                        await client.async_get_data()
                        controller = client.controller_data()
                        actual = float(controller.dhwwanted.value) if controller.dhwwanted else 60
                        print(f"✅ Current value: {actual}°C")
                    except Exception as e:
                        print(f"❌ Error: {e}")
                
                elif choice == '3':
                    break


if __name__ == "__main__":
    print("Stokercloud Write Test with Password Authentication")
    print("=" * 60)
    
    username = input("Username: ") or "icalvo"
    password = getpass.getpass("Password: ")
    
    if not password:
        print("❌ Password is required for write operations!")
        sys.exit(1)
    
    asyncio.run(test_write_with_password(username, password))