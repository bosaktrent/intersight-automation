import os
import threading
import itertools
import time

from intersight import authentication as client
from intersight.api import fabric_api
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("API_KEY_ID")
api_key_file = "./Trent-SecretKey.txt"

api_client = client.get_api_client(api_key, api_key_file)

def get_vlans(vlan_policy_name):
    api_instance = fabric_api.FabricApi(api_client)
    api_response = api_instance.get_fabric_vlan_list(top=1000)

    print(api_response)

    fabric_vlan_list = []

    for i in api_response.results:
        network_policy_moid = ""
        if (api_instance.get_fabric_eth_network_policy_by_moid(i.eth_network_policy.moid).name) == vlan_policy_name:
            network_policy_moid = i.eth_network_policy.moid
        if i.vlan_id != 1 and (i.eth_network_policy.moid == network_policy_moid):
            fabric_vlan_list.append(i)
    
    return fabric_vlan_list

def update_fabric_vlans(fabric_vlan_list):
    api_instance = fabric_api.FabricApi(api_client)
    for i in fabric_vlan_list:
            i.auto_allow_on_uplinks = False
            api_instance.update_fabric_vlan(moid=i.moid, fabric_vlan=i)
            print(f"Policy Name: {vlan_policy_name}, VLAN ID: {i.vlan_id}, Auto Allow On Uplinks: {not i.auto_allow_on_uplinks} -> {i.auto_allow_on_uplinks}")

def print_fabric_vlan_list(fabric_vlan_list):
     for i in range(0, len(fabric_vlan_list), 5):
          print(" | ".join(f"{v.vlan_id} – {v.name}" for v in fabric_vlan_list[i:i+5]))

def spinner(stop_event, message="Waiting"):
    for c in itertools.cycle("|/-\\"):
        if stop_event.is_set():
            break
        print(f"\r{message}... {c}", end="", flush=True)
        time.sleep(0.1)
    print("\r" + " " * 40 + "\r", end="")  # clear line

if __name__ == "__main__":
    vlan_policy_name = input("Please enter the VLAN policy name: ")
    stop_event = threading.Event()
    t = threading.Thread(target=spinner, args=(stop_event,))
    t.start()
    fabric_vlan_list = get_vlans(vlan_policy_name)
    stop_event.set()
    t.join()
    # update_fabric_vlans(fabric_vlan_list)
    print("\nHere are the VLANs from the provided VLAN policy name:\n")
    print_fabric_vlan_list(fabric_vlan_list)
    while True:
        choice = input("\nWould you like to proceed with the update to 'Auto Allow On Uplinks' to disabled? (y/n) ").strip().lower()
        if choice == "y":
             update_fabric_vlans(fabric_vlan_list)
             break
        elif choice == "n":
             break
        print("Please enter 'y' or 'n'.")
    # print(fabric_vlan_list)