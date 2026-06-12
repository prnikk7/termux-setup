#!/usr/bin/env python3
"""
Verus Farm Controller - Termux Auto Registration Script
Automatically detects server IP and registers the device
"""
import subprocess
import json
import urllib.request
import os
import sys
import socket
import time

print("""
╔══════════════════════════════════════════╗
║   Verus Farm Controller - Device Setup   ║
╚══════════════════════════════════════════╝
""")

def run(cmd, check=True, silent=False):
    """Run shell command"""
    if not silent:
        print(f"\n>>> {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.stdout and not silent:
        print(result.stdout.strip())
    if result.stderr and not silent:
        print(result.stderr.strip())
    if check and result.returncode != 0:
        print(f"⚠️  Warning: Command may have failed: {cmd}")
    return result

def get_device_ip():
    """Get device IP address"""
    # Try multiple methods
    methods = [
        "ip -4 addr show wlan0 | grep -oP '(?<=inet\\s)\\d+(\\.\\d+){3}'",
        "ifconfig wlan0 | grep 'inet ' | awk '{print $2}'",
        "hostname -I | awk '{print $1}'",
        "ip route get 1 | awk '{print $NF;exit}'"
    ]
    
    for method in methods:
        try:
            result = subprocess.check_output(method, shell=True, text=True).strip()
            if result and result != '127.0.0.1':
                return result
        except:
            continue
    
    # Fallback: get all IPs and pick first non-localhost
    try:
        result = subprocess.check_output("hostname -I", shell=True, text=True).strip()
        ips = result.split()
        for ip in ips:
            if ip != '127.0.0.1':
                return ip
    except:
        pass
    
    return None

def auto_detect_server():
    """Auto-detect server IP on the network"""
    print("\n🔍 Auto-detecting Verus Farm Controller server...")
    
    device_ip = get_device_ip()
    if not device_ip:
        print("❌ Could not detect device IP")
        return None
    
    print(f"📱 Device IP: {device_ip}")
    parts = device_ip.split('.')
    base = f"{parts[0]}.{parts[1]}.{parts[2]}"
    
    # Try common gateway IPs first (usually .1 or .254)
    common_hosts = [1, 254, 2, 100, 50]
    
    # Try gateway first (most likely the server or router)
    for last in common_hosts:
        ip = f"{base}.{last}"
        if ip == device_ip:
            continue
        
        try:
            url = f"http://{ip}:3000/register"
            req = urllib.request.Request(url, method='GET')
            with urllib.request.urlopen(req, timeout=2) as resp:
                if resp.status == 400 or resp.status == 200:  # Server exists
                    print(f"✅ Found server at: {ip}")
                    return ip
        except urllib.error.HTTPError as e:
            # 400 means server exists but needs data
            if e.code == 400:
                print(f"✅ Found server at: {ip}")
                return ip
        except:
            continue
    
    # Scan network for server
    print("🔍 Scanning network for server...")
    for i in range(1, 255):
        ip = f"{base}.{i}"
        if ip == device_ip:
            continue
        
        try:
            url = f"http://{ip}:3000/register"
            req = urllib.request.Request(url, method='GET')
            with urllib.request.urlopen(req, timeout=1) as resp:
                print(f"✅ Found server at: {ip}")
                return ip
        except urllib.error.HTTPError as e:
            if e.code == 400:
                print(f"✅ Found server at: {ip}")
                return ip
        except:
            pass
    
    return None

def register_with_server(server_ip):
    """Register device with the server"""
    device_ip = get_device_ip()
    if not device_ip:
        print("❌ Could not determine device IP")
        return False
    
    user = os.environ.get("USER") or subprocess.check_output("whoami", shell=True, text=True).strip()
    model = subprocess.check_output("getprop ro.product.model", shell=True, text=True).strip()
    android = subprocess.check_output("getprop ro.build.version.release", shell=True, text=True).strip()
    cores = subprocess.check_output("nproc", shell=True, text=True).strip()
    
    # Check if mining
    try:
        subprocess.check_call("pgrep -f ccminer", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        mining = "RUNNING"
    except:
        mining = "STOPPED"
    
    # Check if ccminer installed
    if os.path.exists(os.path.expanduser("~/ccminer/ccminer")):
        ccminer_status = "INSTALLED"
    else:
        ccminer_status = "NOT_INSTALLED"
    
    data = {
        "ip": device_ip,
        "port": 8022,
        "user": user,
        "model": model,
        "android": android,
        "cores": cores,
        "mining": mining,
        "ccminer": ccminer_status,
        "hostname": socket.gethostname()
    }
    
    print(f"\n📋 Device Info:")
    print(f"   IP: {device_ip}")
    print(f"   Model: {model}")
    print(f"   Android: {android}")
    print(f"   Cores: {cores}")
    print(f"   Mining: {mining}")
    
    url = f"http://{server_ip}:3000/register"
    print(f"\n📤 Registering with {url}...")
    
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            response = resp.read().decode()
            print(f"✅ Server response: {response}")
            return True
    except Exception as e:
        print(f"❌ Registration failed: {e}")
        return False

def setup_sshd():
    """Setup SSH server"""
    print("\n🔧 Setting up SSH server...")
    
    # Install openssh if not present
    run("pkg install openssh -y", check=False)
    
    # Start sshd if not running
    try:
        subprocess.check_call("pgrep sshd", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("✅ SSH server already running")
    except:
        run("sshd")
        print("✅ SSH server started")
    
    # Add to bashrc for auto-start
    bashrc = os.path.expanduser("~/.bashrc")
    if os.path.exists(bashrc):
        with open(bashrc, 'r') as f:
            content = f.read()
    else:
        content = ""
    
    if "sshd" not in content:
        with open(bashrc, 'a') as f:
            f.write("\n# Auto-start SSH server\nsshd\n")
        print("✅ Added sshd to ~/.bashrc for auto-start")

def main():
    # Step 1: Update system
    print("\n📦 Step 1/4: Updating packages...")
    run("pkg update -y && pkg upgrade -y", check=False)
    
    # Step 2: Setup SSH
    print("\n📡 Step 2/4: Setting up SSH...")
    setup_sshd()
    
    # Step 3: Install Python dependencies (if needed)
    print("\n🐍 Step 3/4: Checking Python...")
    run("pkg install python -y", check=False, silent=True)
    
    # Step 4: Auto-detect server and register
    print("\n🔗 Step 4/4: Connecting to server...")
    
    server_ip = auto_detect_server()
    
    if not server_ip:
        print("\n❌ Could not auto-detect server")
        print("\n📝 Please enter server IP manually:")
        server_ip = input("Server IP: ").strip()
        if not server_ip:
            print("❌ No server IP provided. Exiting.")
            sys.exit(1)
    
    if register_with_server(server_ip):
        print("\n" + "="*50)
        print("✅ Setup complete! Device registered successfully!")
        print("="*50)
        print(f"\n📱 Your device is now visible on the controller:")
        print(f"   http://{server_ip}:3000")
        print("\n💡 Tip: Run this script again anytime to re-register")
    else:
        print("\n❌ Registration failed. Please check:")
        print("   1. Server is running on the controller PC")
        print("   2. Both devices are on the same network")
        print("   3. Firewall is not blocking port 3000")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Setup cancelled by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)
