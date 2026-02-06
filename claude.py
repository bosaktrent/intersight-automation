import os
import threading
import itertools
import time
import sys
import logging
from typing import List, Optional

from intersight import authentication as client
from intersight.api import fabric_api
from intersight.exceptions import ApiException
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class IntersightVLANManager:
    def __init__(self):
        """Initialize the VLAN manager with API client."""
        self.api_client = None
        self.api_instance = None
        self._setup_api_client()

    def _setup_api_client(self):
        """Setup API client with proper error handling."""
        try:
            load_dotenv()
            
            api_key = os.getenv("API_KEY_ID")
            api_key_file = "./Trent-SecretKey.txt"
            
            if not api_key:
                raise ValueError("API_KEY_ID not found in environment variables")
            
            if not os.path.exists(api_key_file):
                raise FileNotFoundError(f"API key file not found: {api_key_file}")
            
            self.api_client = client.get_api_client(api_key, api_key_file)
            self.api_instance = fabric_api.FabricApi(self.api_client)
            logger.info("API client initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize API client: {e}")
            raise

    def validate_vlan_policy_name(self, vlan_policy_name: str) -> str:
        """Validate and sanitize VLAN policy name input."""
        if not vlan_policy_name:
            raise ValueError("VLAN policy name cannot be empty")
        
        # Remove leading/trailing whitespace
        vlan_policy_name = vlan_policy_name.strip()
        
        if len(vlan_policy_name) < 1:
            raise ValueError("VLAN policy name must be at least 1 character long")
        
        if len(vlan_policy_name) > 100:  # Assuming reasonable max length
            raise ValueError("VLAN policy name too long (max 100 characters)")
        
        return vlan_policy_name

    def get_vlans(self, vlan_policy_name: str) -> List:
        """Retrieve VLANs for a given policy name with error handling."""
        try:
            vlan_policy_name = self.validate_vlan_policy_name(vlan_policy_name)
            logger.info(f"Fetching VLANs for policy: {vlan_policy_name}")
            
            api_response = self.api_instance.get_fabric_vlan_list(top=1000)
            
            if not api_response or not hasattr(api_response, 'results'):
                logger.warning("No VLAN data received from API")
                return []
            
            fabric_vlan_list = []
            network_policy_moid = ""
            
            for vlan in api_response.results:
                try:
                    if hasattr(vlan, 'eth_network_policy') and vlan.eth_network_policy:
                        policy = self.api_instance.get_fabric_eth_network_policy_by_moid(
                            vlan.eth_network_policy.moid
                        )
                        
                        if policy.name == vlan_policy_name:
                            network_policy_moid = vlan.eth_network_policy.moid
                            break
                            
                except ApiException as e:
                    logger.warning(f"Error fetching policy for VLAN {vlan.vlan_id}: {e}")
                    continue
            
            if not network_policy_moid:
                logger.warning(f"No network policy found with name: {vlan_policy_name}")
                return []
            
            # Filter VLANs
            for vlan in api_response.results:
                if (hasattr(vlan, 'vlan_id') and vlan.vlan_id != 1 and 
                    hasattr(vlan, 'eth_network_policy') and 
                    vlan.eth_network_policy and 
                    vlan.eth_network_policy.moid == network_policy_moid):
                    fabric_vlan_list.append(vlan)
            
            logger.info(f"Found {len(fabric_vlan_list)} VLANs for policy: {vlan_policy_name}")
            return fabric_vlan_list
            
        except ApiException as e:
            logger.error(f"API error while fetching VLANs: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error while fetching VLANs: {e}")
            raise

    def update_fabric_vlans(self, fabric_vlan_list: List, vlan_policy_name: str) -> bool:
        """Update fabric VLANs with error handling and progress tracking."""
        if not fabric_vlan_list:
            logger.warning("No VLANs to update")
            return False
        
        successful_updates = 0
        failed_updates = 0
        
        logger.info(f"Starting update of {len(fabric_vlan_list)} VLANs")
        
        for i, vlan in enumerate(fabric_vlan_list, 1):
            try:
                original_state = vlan.auto_allow_on_uplinks
                vlan.auto_allow_on_uplinks = False
                
                self.api_instance.update_fabric_vlan(moid=vlan.moid, fabric_vlan=vlan)
                
                print(f"[{i}/{len(fabric_vlan_list)}] Policy: {vlan_policy_name}, "
                      f"VLAN ID: {vlan.vlan_id}, Auto Allow On Uplinks: "
                      f"{original_state} -> {vlan.auto_allow_on_uplinks}")
                
                successful_updates += 1
                
            except ApiException as e:
                logger.error(f"API error updating VLAN {vlan.vlan_id}: {e}")
                failed_updates += 1
            except Exception as e:
                logger.error(f"Unexpected error updating VLAN {vlan.vlan_id}: {e}")
                failed_updates += 1
        
        logger.info(f"Update complete. Success: {successful_updates}, Failed: {failed_updates}")
        return failed_updates == 0

    def print_fabric_vlan_list(self, fabric_vlan_list: List):
        """Display VLANs in a formatted table."""
        if not fabric_vlan_list:
            print("No VLANs found for the specified policy.")
            return
        
        print(f"\nFound {len(fabric_vlan_list)} VLANs:")
        print("-" * 60)
        
        for i in range(0, len(fabric_vlan_list), 5):
            row_vlans = fabric_vlan_list[i:i+5]
            formatted_vlans = []
            
            for vlan in row_vlans:
                vlan_id = getattr(vlan, 'vlan_id', 'N/A')
                vlan_name = getattr(vlan, 'name', 'N/A')
                formatted_vlans.append(f"{vlan_id} – {vlan_name}")
            
            print(" | ".join(formatted_vlans))

    def get_user_confirmation(self) -> bool:
        """Get user confirmation with proper validation."""
        max_attempts = 3
        
        for attempt in range(max_attempts):
            try:
                choice = input("\nWould you like to proceed with the update to "
                             "'Auto Allow On Uplinks' to disabled? (y/n): ").strip().lower()
                
                if choice in ['y', 'yes']:
                    return True
                elif choice in ['n', 'no']:
                    return False
                else:
                    print("Please enter 'y' (yes) or 'n' (no).")
                    
            except (EOFError, KeyboardInterrupt):
                print("\nOperation cancelled by user.")
                return False
        
        print(f"Too many invalid attempts ({max_attempts}). Exiting.")
        return False

    def spinner(self, stop_event: threading.Event, message: str = "Processing"):
        """Display a spinner while waiting."""
        try:
            for c in itertools.cycle("|/-\\"):
                if stop_event.is_set():
                    break
                print(f"\r{message}... {c}", end="", flush=True)
                time.sleep(0.1)
        except Exception:
            pass  # Ignore spinner errors
        finally:
            print("\r" + " " * (len(message) + 10) + "\r", end="", flush=True)

    def get_vlan_policy_name(self) -> Optional[str]:
        """Get VLAN policy name from user with validation."""
        max_attempts = 3
        
        for attempt in range(max_attempts):
            try:
                vlan_policy_name = input("Please enter the VLAN policy name: ").strip()
                
                if not vlan_policy_name:
                    print("VLAN policy name cannot be empty. Please try again.")
                    continue
                
                return self.validate_vlan_policy_name(vlan_policy_name)
                
            except ValueError as e:
                print(f"Invalid input: {e}")
            except (EOFError, KeyboardInterrupt):
                print("\nOperation cancelled by user.")
                return None
        
        print(f"Too many invalid attempts ({max_attempts}). Exiting.")
        return None

    def run(self):
        """Main execution method."""
        try:
            print("=== Intersight VLAN Manager ===")
            
            # Get VLAN policy name
            vlan_policy_name = self.get_vlan_policy_name()
            if not vlan_policy_name:
                return
            
            # Fetch VLANs with spinner
            stop_event = threading.Event()
            spinner_thread = threading.Thread(
                target=self.spinner, 
                args=(stop_event, "Fetching VLANs")
            )
            spinner_thread.start()
            
            try:
                fabric_vlan_list = self.get_vlans(vlan_policy_name)
            finally:
                stop_event.set()
                spinner_thread.join()
            
            if not fabric_vlan_list:
                print(f"No VLANs found for policy '{vlan_policy_name}'. "
                      "Please check the policy name and try again.")
                return
            
            # Display VLANs
            print(f"\nVLANs from policy '{vlan_policy_name}':")
            self.print_fabric_vlan_list(fabric_vlan_list)
            
            # Get user confirmation and update if approved
            if self.get_user_confirmation():
                print("\nUpdating VLANs...")
                success = self.update_fabric_vlans(fabric_vlan_list, vlan_policy_name)
                
                if success:
                    print("\n✅ All VLANs updated successfully!")
                else:
                    print("\n⚠️ Some VLANs failed to update. Check logs for details.")
            else:
                print("Update cancelled by user.")
                
        except KeyboardInterrupt:
            print("\n\nOperation interrupted by user.")
        except Exception as e:
            logger.error(f"Unexpected error in main execution: {e}")
            print(f"An error occurred: {e}")
            sys.exit(1)

def main():
    """Entry point of the application."""
    try:
        manager = IntersightVLANManager()
        manager.run()
    except Exception as e:
        logger.error(f"Failed to initialize VLAN manager: {e}")
        print(f"Failed to start application: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()