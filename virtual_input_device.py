#!/usr/bin/env python3
"""
Virtual Input Device - Terminal Version
Creates a virtual serial port and accepts commands from terminal input
No GUI dependencies, pure terminal interaction
"""

import sys
import os
import threading
import time
import pty
import select
import signal

class VirtualInputDevice:
    def __init__(self, device_name="input-virtual"):
        self.device_name = device_name
        self.master_fd = None
        self.slave_name = None
        self.symlink_path = None
        self.running = False
        
        # Setup signal handlers for clean shutdown
        signal.signal(signal.SIGINT, self.shutdown)
        signal.signal(signal.SIGTERM, self.shutdown)
        
    def create_virtual_device(self):
        """Create the virtual serial port and symlink"""
        try:
            # Create pseudo-terminal pair
            self.master_fd, slave_fd = pty.openpty()
            self.slave_name = os.ttyname(slave_fd)
            
            # Create symlink
            self.symlink_path = f"/tmp/{self.device_name}"
            
            # Remove existing symlink if it exists
            if os.path.exists(self.symlink_path) or os.path.islink(self.symlink_path):
                os.unlink(self.symlink_path)
            
            # Create the symbolic link
            os.symlink(self.slave_name, self.symlink_path)
            
            print(f"✓ Virtual device created: {self.symlink_path}")
            print(f"✓ Actual device: {self.slave_name}")
            print(f"✓ Ready for host controller connection")
            
            return True
            
        except Exception as e:
            print(f"✗ Error creating virtual device: {e}")
            return False
    
    def start_monitoring_thread(self):
        """Start thread to monitor incoming data from host controller"""
        monitor_thread = threading.Thread(target=self.monitor_incoming_data, daemon=True)
        monitor_thread.start()
    
    def monitor_incoming_data(self):
        """Monitor data received from host controller"""
        while self.running:
            try:
                # Check for incoming data without blocking
                ready, _, _ = select.select([self.master_fd], [], [], 0.1)
                
                if ready:
                    try:
                        data = os.read(self.master_fd, 1024)
                        if data:
                            decoded_data = data.decode('utf-8', errors='ignore').strip()
                            if decoded_data:
                                timestamp = time.strftime("%H:%M:%S")
                                print(f"[{timestamp}] RECEIVED FROM HOST: {decoded_data}")
                    except OSError:
                        # Port might be closed
                        break
                        
            except Exception as e:
                print(f"Error monitoring incoming data: {e}")
                break
    
    def send_command(self, command):
        """Send a command to the host controller"""
        if self.master_fd and self.running:
            try:
                # Add newline if not present
                if not command.endswith('\n'):
                    command += '\n'
                
                os.write(self.master_fd, command.encode('utf-8'))
                timestamp = time.strftime("%H:%M:%S")
                print(f"[{timestamp}] SENT TO HOST: {command.strip()}")
                return True
                
            except Exception as e:
                print(f"Error sending command: {e}")
                return False
        return False
    
    def run_interactive_loop(self):
        """Run the interactive command loop"""
        print("\n" + "="*60)
        print("VIRTUAL INPUT DEVICE - INTERACTIVE MODE")
        print("="*60)
        print("Commands:")
        print("  start    - Start camera capture")
        print("  stop     - Stop camera capture") 
        print("  quit/q   - Exit program")
        print("  help/h   - Show this help")
        print("  Or type any custom command")
        print("="*60)
        
        try:
            while self.running:
                try:
                    # Get user input
                    command = input("\nCommand> ").strip().lower()
                    
                    if not command:
                        continue
                        
                    # Handle special commands
                    if command in ['quit', 'q', 'exit']:
                        print("Shutting down...")
                        break
                    elif command in ['help', 'h']:
                        print("\nAvailable commands:")
                        print("  start, stop, func1, func2, up, down, left, right")
                        print("  Or any custom command")
                        continue
                    
                    # Send command to host controller
                    if not self.send_command(command):
                        print("Failed to send command (is host controller connected?)")
                        
                except EOFError:
                    # Ctrl+D pressed
                    print("\nEOF received, shutting down...")
                    break
                except KeyboardInterrupt:
                    # Ctrl+C pressed (handled by signal handler)
                    break
                    
        except Exception as e:
            print(f"Error in interactive loop: {e}")
    
    def cleanup(self):
        """Clean up resources"""
        self.running = False
        
        # Remove symlink
        if self.symlink_path and (os.path.exists(self.symlink_path) or os.path.islink(self.symlink_path)):
            try:
                os.unlink(self.symlink_path)
                print(f"✓ Removed symlink: {self.symlink_path}")
            except Exception as e:
                print(f"Error removing symlink: {e}")
        
        # Close master file descriptor
        if self.master_fd:
            try:
                os.close(self.master_fd)
                print(f"✓ Closed virtual device")
            except Exception as e:
                print(f"Error closing device: {e}")
            self.master_fd = None
    
    def shutdown(self, signum=None, frame=None):
        """Handle shutdown signal"""
        print(f"\n✓ Shutdown signal received")
        self.cleanup()
        sys.exit(0)
    
    def run(self):
        """Main run method"""
        print("Virtual Input Device Starting...")
        
        # Check platform
        if os.name != 'posix':
            print("✗ This device requires a POSIX system (Linux/macOS/WSL)")
            sys.exit(1)
        
        # Create virtual device
        if not self.create_virtual_device():
            sys.exit(1)
        
        self.running = True
        
        # Start monitoring thread
        self.start_monitoring_thread()
        
        # Run interactive loop
        try:
            self.run_interactive_loop()
        finally:
            self.cleanup()

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Virtual Input Device - Terminal Version')
    parser.add_argument('--name', '-n', 
                       default='input-virtual',
                       help='Device name (creates /tmp/NAME)')
    
    args = parser.parse_args()
    
    # Create and run device
    device = VirtualInputDevice(args.name)
    device.run()

if __name__ == "__main__":
    main()