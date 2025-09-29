#!/usr/bin/env python3
"""
Host Controller - Hardware Button to Script Bridge
Industrial-grade headless controller for GPIO button input
No GUI dependencies, pure serial monitoring and script execution
"""

import sys
import os
import glob
import subprocess
import threading
import time
import serial
import json
import logging
import signal
import argparse
from datetime import datetime

class ButtonController:
    def __init__(self, config_file="controller_config.json", start_virtual=True):
        self.devices = self.find_devices()
        self.running_processes = {}
        self.serial_ports = {}
        self.monitoring = False
        self.config_file = config_file
        self.hardware_mode = len(self.devices) > 0
        self.venv_python = self.get_venv_python()
        self.start_virtual = start_virtual
        
        self.setup_logging()
        self.setup_signal_handlers()
        self.load_config()
        
    def find_devices(self):
        """Find all available input devices"""
        device_candidates = [
            '/dev/input-device',      # Hardware device
            '/tmp/input-virtual'      # Mock device for testing
        ]
        
        found_devices = []
        for device_path in device_candidates:
            if os.path.exists(device_path):
                found_devices.append(device_path)
        
        return found_devices
    
    def is_virtual_device_running(self):
        """Check if virtual input device is already running"""
        try:
            # Check if the virtual device file exists
            if os.path.exists('/tmp/input-virtual'):
                # Try to find the process
                result = subprocess.run(
                    ['pgrep', '-f', 'virtual_input_device.py'],
                    capture_output=True,
                    text=True
                )
                return result.returncode == 0 and result.stdout.strip()
            return False
        except Exception as e:
            self.logger.debug(f"Error checking virtual device status: {e}")
            return False
    
    def start_virtual_device(self):
        """Start virtual input device in a new terminal window"""
        if not self.start_virtual:
            self.logger.info("Virtual device startup disabled by --novirtual flag")
            return False
            
        if self.is_virtual_device_running():
            self.logger.info("Virtual input device already running")
            return True
            
        try:
            # Get terminal command
            terminal_cmd = self.get_terminal_command()
            script_command = f"{self.venv_python} virtual_input_device.py"
            
            # Different terminal emulators have different syntax
            if terminal_cmd[0] == 'gnome-terminal':
                full_cmd = terminal_cmd + [f"{script_command}; echo ''; echo 'Virtual device finished. Press Enter to close terminal...'; read"]
            elif terminal_cmd[0] in ['xfce4-terminal', 'mate-terminal', 'lxterminal']:
                full_cmd = terminal_cmd + [f"bash -c '{script_command}; echo; echo \"Virtual device finished. Press Enter to close terminal...\"; read'"]
            else:
                full_cmd = terminal_cmd + ['bash', '-c', f"{script_command}; echo; echo 'Virtual device finished. Press Enter to close terminal...'; read"]
            
            self.logger.info("Starting virtual input device in new terminal...")
            self.logger.debug(f"Command: {' '.join(full_cmd)}")
            
            # Start the terminal with the script
            terminal_process = subprocess.Popen(
                full_cmd,
                cwd=os.getcwd()
            )
            
            # Give it time to start
            time.sleep(2)
            
            # Verify it started
            if self.is_virtual_device_running():
                self.logger.info("✅ Virtual input device started successfully")
                self.running_processes['virtual_device'] = terminal_process
                return True
            else:
                self.logger.warning("⚠️  Virtual device may not have started properly")
                return False
                
        except Exception as e:
            self.logger.error(f"Failed to start virtual input device: {e}")
            return False
    
    def stop_virtual_device(self):
        """Stop virtual input device"""
        try:
            # Kill the virtual device process
            result = subprocess.run(
                ['pkill', '-f', 'virtual_input_device.py'],
                capture_output=True,
                text=True
            )
            
            # Clean up the virtual device file
            if os.path.exists('/tmp/input-virtual'):
                os.remove('/tmp/input-virtual')
                
            # Remove from running processes
            if 'virtual_device' in self.running_processes:
                del self.running_processes['virtual_device']
                
            self.logger.info("Virtual input device stopped")
            
        except Exception as e:
            self.logger.error(f"Error stopping virtual device: {e}")
    
    def get_terminal_command(self):
        """Get the best available terminal emulator command"""
        # List of terminal emulators to try (in order of preference)
        terminals = [
            ('gnome-terminal', ['gnome-terminal', '--', 'bash', '-c']),
            ('xfce4-terminal', ['xfce4-terminal', '--command']),
            ('konsole', ['konsole', '-e']),
            ('xterm', ['xterm', '-e']),
            ('mate-terminal', ['mate-terminal', '--command']),
            ('lxterminal', ['lxterminal', '--command']),
            ('terminator', ['terminator', '-e'])
        ]
        
        for name, cmd in terminals:
            try:
                # Check if terminal is available
                result = subprocess.run(['which', name], capture_output=True, text=True)
                if result.returncode == 0:
                    self.logger.debug(f"Found terminal emulator: {name}")
                    return cmd
            except Exception:
                continue
        
        # Fallback - try to detect desktop environment
        desktop = os.environ.get('XDG_CURRENT_DESKTOP', '').lower()
        if 'gnome' in desktop:
            return ['gnome-terminal', '--', 'bash', '-c']
        elif 'kde' in desktop:
            return ['konsole', '-e']
        elif 'xfce' in desktop:
            return ['xfce4-terminal', '--command']
        
        # Final fallback
        return ['xterm', '-e']
    
    def get_venv_python(self):
        """Get the path to the virtual environment's Python interpreter"""
        # Check for Windows venv structure
        venv_python_win = os.path.join(os.getcwd(), 'venv', 'Scripts', 'python.exe')
        if os.path.exists(venv_python_win):
            return venv_python_win
        
        # Check for Unix/Linux venv structure
        venv_python_unix = os.path.join(os.getcwd(), 'venv', 'bin', 'python')
        if os.path.exists(venv_python_unix):
            return venv_python_unix
        
        # Fallback to system python
        return sys.executable
    
    def setup_logging(self):
        """Configure logging for industrial monitoring"""
        logging.basicConfig(
            level=logging.DEBUG,  # Changed to DEBUG for troubleshooting
            format='%(asctime)s [%(levelname)s] %(message)s',
            handlers=[
                logging.FileHandler('button_controller.log'),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
        self.logger.info("="*50)
        self.logger.info("Button Controller Starting")
        if self.hardware_mode:
            self.logger.info(f"Found {len(self.devices)} device(s): {', '.join(self.devices)}")
        else:
            self.logger.warning("WARNING: No serial device found. Running in software-only mode.")
            self.logger.warning("Connect ESP32/NodeMCU or run setup_hardware.sh for hardware button support.")
        self.logger.info(f"Python interpreter: {self.venv_python}")
        self.logger.info("="*50)
    
    def setup_signal_handlers(self):
        """Handle clean shutdown on SIGINT/SIGTERM"""
        signal.signal(signal.SIGINT, self.shutdown)
        signal.signal(signal.SIGTERM, self.shutdown)
    
    def load_config(self):
        """Load button command mappings from config file"""
        default_config = {
            "devices": self.devices,
            "baudrate": 115200,
            "commands": {
                "start": [self.venv_python, "capture_fhd.py"],
                "stop": ["pkill", "-f", "capture_fhd"],
                "func1": ["./sync_cron.sh"],
                "func2": ["./check_cron_sync.sh"],
                "up": ["brightness", "+10"],
                "down": ["brightness", "-10"],
                "left": ["echo", "LEFT button pressed"],
                "right": ["echo", "RIGHT button pressed"]
            },
            "scripts": {
                "capture": "capture_fhd.py",
                "sync": "./sync_cron.sh"
            }
        }
        
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r') as f:
                    user_config = json.load(f)
                    # Merge with defaults
                    self.config = {**default_config, **user_config}
                    # Ensure commands dict exists
                    if 'commands' not in self.config:
                        self.config['commands'] = default_config['commands']
                    self.logger.info(f"Loaded config from {self.config_file}")
            else:
                self.config = default_config
                # Save default config
                with open(self.config_file, 'w') as f:
                    json.dump(default_config, f, indent=2)
                self.logger.info(f"Created default config: {self.config_file}")
                
        except Exception as e:
            self.logger.error(f"Config error: {e}, using defaults")
            self.config = default_config
    
    def monitor_buttons(self):
        """Main button monitoring loop - handles multiple devices"""
        
        # Start virtual input device if enabled and needed
        if self.start_virtual and not any('/tmp/input-virtual' in device for device in self.devices):
            self.logger.info("Starting virtual input device for testing...")
            if self.start_virtual_device():
                # Re-scan for devices to include the virtual one
                time.sleep(1)
                self.devices = self.find_devices()
                self.logger.info(f"Updated device list: {self.devices}")
        
        if not self.devices:
            self.logger.warning("No input devices found")
            self.logger.info("Software-only mode: Hardware button monitoring disabled")
            self.logger.info("Available commands can be triggered via keyboard input")
            self.software_mode_loop()
            return
        
        if not any('/dev/input-device' in device for device in self.devices):
            self.logger.info("Hardware device not found - using virtual device for testing")
        
        # Set monitoring flag BEFORE starting threads
        self.monitoring = True
        
        # Start monitoring threads for each device
        monitor_threads = []
        for device in self.devices:
            thread = threading.Thread(
                target=self.monitor_single_device,
                args=(device,),
                daemon=True
            )
            thread.start()
            monitor_threads.append(thread)
            self.logger.info(f"Started monitoring thread for {device}")
        
        self.logger.info(f"Serial monitoring started for {len(self.devices)} device(s) - Ready for button input")
        
        try:
            # Keep main thread alive while monitoring
            while self.monitoring:
                time.sleep(1)
        except KeyboardInterrupt:
            self.logger.info("Keyboard interrupt received")
        
        # Wait for all threads to finish
        self.monitoring = False
        for thread in monitor_threads:
            thread.join(timeout=2)
        
        self.logger.info("Serial monitoring stopped")
    
    def monitor_single_device(self, device_path):
        """Monitor a single device in its own thread"""
        retry_count = 0
        max_retries = 5
        
        self.logger.debug(f"Starting monitor thread for {device_path}")
        
        while self.monitoring and retry_count < max_retries:
            try:
                self.logger.info(f"Opening serial connection: {device_path}")
                
                with serial.Serial(
                    port=device_path,
                    baudrate=self.config.get('baudrate', 115200),
                    timeout=1.0,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE
                ) as ser:
                    
                    self.serial_ports[device_path] = ser
                    self.logger.info(f"Connected to {device_path}")
                    
                    # Reset retry counter on successful connection
                    retry_count = 0
                    
                    while self.monitoring:
                        try:
                            if ser.in_waiting > 0:
                                self.logger.debug(f"Data available: {ser.in_waiting} bytes")
                                # Read command from serial
                                raw_data = ser.readline()
                                self.logger.debug(f"Raw data: {raw_data}")
                                command = raw_data.decode('utf-8', errors='ignore').strip().lower()
                                self.logger.debug(f"Decoded command: '{command}'")
                                if command:
                                    self.handle_command(command, device_path)
                            
                            time.sleep(0.1)  # Prevent CPU spinning
                            
                        except serial.SerialException as e:
                            self.logger.error(f"Serial read error on {device_path}: {e}")
                            break
                        except Exception as e:
                            self.logger.error(f"Unexpected error in monitoring loop for {device_path}: {e}")
                            break
                            
            except serial.SerialException as e:
                retry_count += 1
                self.logger.error(f"Failed to open {device_path}: {e}")
                if retry_count < max_retries and self.monitoring:
                    wait_time = retry_count * 2  # Exponential backoff
                    self.logger.info(f"Retrying {device_path} in {wait_time} seconds... ({retry_count}/{max_retries})")
                    time.sleep(wait_time)
                else:
                    if self.monitoring:
                        self.logger.error(f"Max retries reached for {device_path}")
                    break
            except Exception as e:
                self.logger.error(f"Unexpected error on {device_path}: {e}")
                break
            finally:
                # Clean up serial port reference
                if device_path in self.serial_ports:
                    del self.serial_ports[device_path]
        
        self.logger.info(f"Monitoring stopped for {device_path}")
    
    def software_mode_loop(self):
        """Software-only mode - accept keyboard input for testing"""
        self.logger.info("Enter commands manually (or press Ctrl+C to exit):")
        self.logger.info(f"Available commands: {list(self.config['commands'].keys())}")
        
        try:
            while True:
                try:
                    command = input("Command: ").strip().lower()
                    if command:
                        if command in ['quit', 'exit', 'q']:
                            break
                        self.handle_command(command)
                except EOFError:
                    break
        except KeyboardInterrupt:
            self.logger.info("Software mode interrupted by user")
    
    def handle_command(self, command, device_source=None):
        """Handle button commands with process tracking"""
        device_info = f" (from {device_source})" if device_source else ""
        self.logger.info(f"Button pressed: {command.upper()}{device_info}")
        
        # Special handling for start/stop commands with process tracking
        if command == "start":
            self.start_capture()
        elif command == "stop":
            self.stop_capture()
        else:
            # Execute other commands from config
            cmd_list = self.config['commands'].get(command)
            if cmd_list:
                self.execute_command(command, cmd_list)
            else:
                self.logger.warning(f"Unknown command: {command}")
                self.logger.info(f"Available commands: {list(self.config['commands'].keys())}")
    
    def start_capture(self):
        """Start camera capture in a new terminal window"""
        if 'capture' in self.running_processes:
            terminal_proc, script_proc = self.running_processes['capture']
            if terminal_proc.poll() is None:  # Terminal still running
                self.logger.info("Camera capture terminal already open")
                return
            else:
                # Process ended, remove from tracking
                del self.running_processes['capture']
        
        try:
            # Get terminal command
            terminal_cmd = self.get_terminal_command()
            capture_script = self.config['scripts'].get('capture', 'capture_fhd.py')
            
            # Create the command to run in the terminal
            script_command = f"{self.venv_python} {capture_script}"
            
            # Different terminal emulators have different syntax
            if terminal_cmd[0] == 'gnome-terminal':
                # gnome-terminal -- bash -c "command; read -p 'Press Enter to close...'"
                full_cmd = terminal_cmd + [f"{script_command}; echo ''; echo 'Camera capture finished. Press Enter to close terminal...'; read"]
            elif terminal_cmd[0] in ['xfce4-terminal', 'mate-terminal', 'lxterminal']:
                # These use --command
                full_cmd = terminal_cmd + [f"bash -c '{script_command}; echo; echo \"Camera capture finished. Press Enter to close terminal...\"; read'"]
            else:
                # xterm, konsole, terminator use -e
                full_cmd = terminal_cmd + ['bash', '-c', f"{script_command}; echo; echo 'Camera capture finished. Press Enter to close terminal...'; read"]
            
            self.logger.debug(f"Terminal command: {' '.join(full_cmd)}")
            
            # Start the terminal with the script
            terminal_process = subprocess.Popen(
                full_cmd,
                cwd=os.getcwd()
            )
            
            # Give terminal time to start
            time.sleep(1)
            
            # Find the python script process (child of terminal)
            script_process = None
            try:
                # Look for the capture script process
                result = subprocess.run(
                    ['pgrep', '-f', capture_script],
                    capture_output=True,
                    text=True
                )
                if result.returncode == 0 and result.stdout.strip():
                    script_pids = result.stdout.strip().split('\n')
                    # Get the most recent PID
                    script_pid = int(script_pids[-1])
                    # Create a mock process object for tracking
                    script_process = type('MockProcess', (), {
                        'pid': script_pid,
                        'poll': lambda: None if self.is_process_running(script_pid) else 0,
                        'terminate': lambda: os.kill(script_pid, signal.SIGTERM),
                        'kill': lambda: os.kill(script_pid, signal.SIGKILL)
                    })()
            except Exception as e:
                self.logger.debug(f"Could not find script process: {e}")
            
            # Store both processes
            self.running_processes['capture'] = (terminal_process, script_process)
            
            self.logger.info(f"Started camera capture in new terminal (Terminal PID: {terminal_process.pid})")
            if script_process:
                self.logger.info(f"Script process PID: {script_process.pid}")
            
        except Exception as e:
            self.logger.error(f"Failed to start camera capture in terminal: {e}")
    
    def is_process_running(self, pid):
        """Check if a process is still running"""
        try:
            os.kill(pid, 0)  # Send signal 0 (does nothing, just checks if process exists)
            return True
        except OSError:
            return False
    
    def stop_capture(self):
        """Stop camera capture and close terminal window"""
        stopped = False
        
        # First try to stop tracked processes
        if 'capture' in self.running_processes:
            terminal_proc, script_proc = self.running_processes['capture']
            
            # Stop the script process first
            if script_proc:
                try:
                    if script_proc.poll() is None:  # Still running
                        self.logger.info(f"Terminating script process (PID: {script_proc.pid})")
                        script_proc.terminate()
                        time.sleep(2)  # Give it time to terminate gracefully
                        
                        if script_proc.poll() is None:  # Still running, force kill
                            script_proc.kill()
                            self.logger.info("Force killed script process")
                        
                        stopped = True
                except Exception as e:
                    self.logger.error(f"Error stopping script process: {e}")
            
            # Close the terminal window
            try:
                if terminal_proc.poll() is None:  # Terminal still running
                    self.logger.info(f"Closing terminal window (PID: {terminal_proc.pid})")
                    terminal_proc.terminate()
                    time.sleep(1)
                    
                    if terminal_proc.poll() is None:  # Still running, force kill
                        terminal_proc.kill()
                        self.logger.info("Force closed terminal window")
            except Exception as e:
                self.logger.error(f"Error closing terminal: {e}")
            
            # Remove from tracking
            del self.running_processes['capture']
        
        # Fallback: kill any capture_fhd processes system-wide
        if not stopped:
            try:
                result = subprocess.run(
                    ['pkill', '-f', 'capture_fhd'],
                    capture_output=True,
                    text=True
                )
                if result.returncode == 0:
                    self.logger.info("Killed capture_fhd processes via pkill")
                    stopped = True
                else:
                    self.logger.info("No capture_fhd processes found to kill")
            except Exception as e:
                self.logger.error(f"Failed to pkill capture processes: {e}")
        
        if stopped:
            self.logger.info("Camera capture stopped and terminal closed")
        else:
            self.logger.warning("No running capture process found")
    
    def execute_command(self, command_name, cmd_list):
        """Execute a command from config"""
        try:
            # Handle shell scripts vs Python commands
            if cmd_list[0].endswith('.sh'):
                # Make shell script executable
                os.chmod(cmd_list[0], 0o755)
            elif cmd_list[0] in ['python', 'python3'] and len(cmd_list) > 1:
                # Replace python/python3 with venv python for Python scripts
                cmd_list = [self.venv_python] + cmd_list[1:]
            
            process = subprocess.Popen(
                cmd_list,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.getcwd()
            )
            
            self.logger.info(f"Executed {command_name}: {' '.join(cmd_list)} (PID: {process.pid})")
            
            # For non-long-running commands, wait and log result
            if command_name not in ['capture']:
                threading.Thread(
                    target=self.monitor_process_output,
                    args=(process, command_name),
                    daemon=True
                ).start()
            
        except Exception as e:
            self.logger.error(f"Failed to execute {command_name}: {e}")
    
    def monitor_process_output(self, process, command_name):
        """Monitor process output in background"""
        try:
            stdout, stderr = process.communicate(timeout=30)
            
            if stdout:
                self.logger.info(f"{command_name} output: {stdout.decode().strip()}")
            if stderr:
                self.logger.warning(f"{command_name} error: {stderr.decode().strip()}")
            
            if process.returncode == 0:
                self.logger.info(f"{command_name} completed successfully")
            else:
                self.logger.warning(f"{command_name} exited with code {process.returncode}")
                
        except subprocess.TimeoutExpired:
            self.logger.info(f"{command_name} running in background...")
        except Exception as e:
            self.logger.error(f"Error monitoring {command_name}: {e}")
    
    def shutdown(self, signum=None, frame=None):
        """Clean shutdown"""
        self.logger.info("Shutdown signal received")
        self.monitoring = False
        
        # Stop virtual device if running
        self.stop_virtual_device()
        
        # Stop all running processes
        for name, process_info in self.running_processes.items():
            try:
                if isinstance(process_info, tuple):  # Terminal + script process
                    terminal_proc, script_proc = process_info
                    
                    # Stop script first
                    if script_proc and script_proc.poll() is None:
                        self.logger.info(f"Stopping {name} script...")
                        script_proc.terminate()
                        time.sleep(1)
                        if script_proc.poll() is None:
                            script_proc.kill()
                    
                    # Close terminal
                    if terminal_proc.poll() is None:
                        self.logger.info(f"Closing {name} terminal...")
                        terminal_proc.terminate()
                        time.sleep(1)
                        if terminal_proc.poll() is None:
                            terminal_proc.kill()
                
                else:  # Regular process
                    if process_info.poll() is None:  # Still running
                        self.logger.info(f"Stopping {name}...")
                        process_info.terminate()
                        process_info.wait(timeout=5)
                        
            except subprocess.TimeoutExpired:
                if isinstance(process_info, tuple):
                    terminal_proc, script_proc = process_info
                    if terminal_proc.poll() is None:
                        terminal_proc.kill()
                    if script_proc and script_proc.poll() is None:
                        script_proc.kill()
                else:
                    process_info.kill()
                self.logger.info(f"Force killed {name}")
            except Exception as e:
                self.logger.error(f"Error stopping {name}: {e}")
        
        self.logger.info("Button Controller shutdown complete")
        sys.exit(0)

def main():
    """Main function"""
    parser = argparse.ArgumentParser(
        description='Host Controller - Hardware Button to Script Bridge',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python host_controller.py                    # Start with virtual device (default)
  python host_controller.py --novirtual        # Start without virtual device
  
The virtual input device provides a test interface when no hardware is connected.
        """
    )
    
    parser.add_argument(
        '--novirtual',
        action='store_true',
        help='Do not start virtual input device automatically'
    )
    
    parser.add_argument(
        '--config',
        default='controller_config.json',
        help='Configuration file path (default: controller_config.json)'
    )
    
    args = parser.parse_args()
    
    try:
        start_virtual = not args.novirtual
        controller = ButtonController(
            config_file=args.config,
            start_virtual=start_virtual
        )
        
        if start_virtual:
            print("🎮 Host Controller with Virtual Device Support")
        else:
            print("🎮 Host Controller (Hardware Only)")
            
        controller.monitor_buttons()
    except KeyboardInterrupt:
        print("\nShutdown requested by user")
    except Exception as e:
        print(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()