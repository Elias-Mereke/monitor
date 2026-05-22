from flask import Flask, render_template, request, jsonify, redirect, url_for
import subprocess
import json
import os
import uuid
import socket
import re
import psutil  # New hardware utilization tracking dependency

app = Flask(__name__)

DATA_FILE = 'commands.json'

def load_commands():
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_commands(commands):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(commands, f, indent=4, ensure_ascii=False)

@app.route('/')
def index():
    commands = load_commands()
    return render_template('index.html', commands=commands)

# --- NEW ROUTE: FETCH LIVE SYSTEM STATISTICS ---
@app.route('/stats')
def get_system_stats():
    try:
        # Get CPU usage over a tiny 0.1s sample window
        cpu = psutil.cpu_percent(interval=0.1)
        # Get RAM usage breakdown statistics
        ram = psutil.virtual_memory().percent
        return jsonify({'status': 'success', 'cpu': cpu, 'ram': ram})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/run/<command_id>', methods=['POST'])
def run_command(command_id):
    commands = load_commands()
    target = next((c for c in commands if c['id'] == command_id), None)
    
    if not target:
        return jsonify({'status': 'error', 'output': 'Command shortcut not found.'}), 404
    
    try:
        result = subprocess.run(
            target['command'], 
            shell=True, 
            text=True, 
            capture_output=True, 
            timeout=15
        )
        output = result.stdout if result.stdout else "Command completed with no visual output."
        return jsonify({'status': 'success', 'output': output})
    except subprocess.TimeoutExpired:
        return jsonify({'status': 'error', 'output': '❌ Error: Command execution timed out.'})
    except Exception as e:
        return jsonify({'status': 'error', 'output': f'❌ System Error: {str(e)}'})

@app.route('/add', methods=['POST'])
def add_command():
    name = request.form.get('name')
    category = request.form.get('category')
    command_text = request.form.get('command')
    description = request.form.get('description')

    if name and command_text:
        commands = load_commands()
        new_item = {
            "id": str(uuid.uuid4())[:8],
            "name": name,
            "category": category if category else "General",
            "command": command_text,
            "description": description if description else ""
        }
        commands.append(new_item)
        save_commands(commands)
    return redirect(url_for('index'))

@app.route('/delete/<command_id>', methods=['POST'])
def delete_command(command_id):
    commands = load_commands()
    updated_commands = [c for c in commands if c['id'] != command_id]
    if len(commands) == len(updated_commands):
        return jsonify({'status': 'error', 'message': 'Macro card not found.'}), 404
    save_commands(updated_commands)
    return jsonify({'status': 'success', 'message': 'Macro card removed successfully.'})

# --- NEW ROUTE: PURGE ALL MACRO SHORCUT CARDS ---
@app.route('/delete-all', methods=['POST'])
def delete_all_commands():
    try:
        # Saves an empty array directly to the JSON file to clear everything out
        save_commands([])
        return jsonify({'status': 'success', 'message': 'All macro card tracking records purged.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/diagnose', methods=['POST'])
def diagnose_network():
    target_ip = request.json.get('target', '').strip()
    if not target_ip:
        return jsonify({'status': 'error', 'output': 'Please enter a valid IP address or Domain.'})
    clean_target = "".join(c for c in target_ip if c.isalnum() or c in '.-_')
    
    try:
        result = subprocess.run(f"ping {clean_target} -n 4", shell=True, text=True, capture_output=True, timeout=15)
        return jsonify({'status': 'success', 'output': result.stdout})
    except Exception as e:
        return jsonify({'status': 'error', 'output': f'Failed: {str(e)}'})

@app.route('/remote/get-mac', methods=['POST'])
def get_mac_from_ip():
    ip_address = request.json.get('ip', '').strip()
    if not ip_address:
        return jsonify({'status': 'error', 'output': 'Invalid IP address.'})
    clean_ip = "".join(c for c in ip_address if c.isdigit() or c == '.')

    try:
        subprocess.run(f"ping {clean_ip} -n 1", shell=True, text=True, capture_output=True, timeout=2)
        arp_result = subprocess.run("arp -a", shell=True, text=True, capture_output=True)
        mac_pattern = r"({0})\s+([0-9a-fA-F]{{2}}[-:][0-9a-fA-F]{{2}}[-:][0-9a-fA-F]{{2}}[-:][0-9a-fA-F]{{2}}[-:][0-9a-fA-F]{{2}}[-:][0-9a-fA-F]{{2}})".format(clean_ip.replace('.', r'\.'))
        match = re.search(mac_pattern, arp_result.stdout)
        
        if match:
            mac_found = match.group(2).upper()
            return jsonify({'status': 'success', 'mac': mac_found, 'output': f"✅ Success!\nIP Host: {clean_ip}\nPhysical MAC Hardware Address: {mac_found}"})
        else:
            return jsonify({'status': 'error', 'output': f"❌ Host address {clean_ip} found, but it did not return a valid local physical hardware MAC resolution."})
    except Exception as e:
        return jsonify({'status': 'error', 'output': f'ARP Table lookup exception failure: {str(e)}'})

@app.route('/remote/wake', methods=['POST'])
def wake_on_lan():
    mac_address = request.json.get('mac', '').strip()
    if not mac_address:
        return jsonify({'status': 'error', 'output': 'Invalid MAC address.'})
    
    try:
        cleaned_mac = mac_address.replace(':', '').replace('-', '')
        if len(cleaned_mac) != 12:
            return jsonify({'status': 'error', 'output': 'MAC address must be 12 characters.'})
        
        data = bytes.fromhex('FFFFFF' * 6 + cleaned_mac * 16)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(data, ('255.255.255.255', 9))
        sock.close()
        
        return jsonify({'status': 'success', 'output': f'✨ Wake-on-LAN Magic Packet successfully broadcasted to MAC: {mac_address} over UDP Port 9!'})
    except Exception as e:
        return jsonify({'status': 'error', 'output': f'Failed to broadcast WOL packet: {str(e)}'})

if __name__ == '__main__':
    app.run(debug=True, port=5000)