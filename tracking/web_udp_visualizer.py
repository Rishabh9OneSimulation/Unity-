import http.server
import socketserver
import socket
import threading
import json
import time

PORT = 8000
UDP_PORT = 5005
latest_packet = {
    "leftHand": {"tracked": False, "confidence": 0.0, "position": [0,0,0], "rotation": [0,0,0,1], "gesture": "none", "ownsProbe": False},
    "rightHand": {"tracked": False, "confidence": 0.0, "position": [0,0,0], "rotation": [0,0,0,1], "gesture": "none", "ownsNeedle": False}
}
lock = threading.Lock()

def udp_listener():
    global latest_packet
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", UDP_PORT))
    print(f"[UDP Listener] Bound to 127.0.0.1:{UDP_PORT}")
    while True:
        try:
            data, _ = sock.recvfrom(65535)
            payload = json.loads(data.decode("utf-8"))
            with lock:
                latest_packet = payload
        except Exception:
            pass

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ONE Simulation - 3D Probe & Needle Web Visualizer</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
    <style>
        :root {
            --bg-color: #0b0f19;
            --card-bg: rgba(23, 32, 54, 0.75);
            --accent-blue: #00d2ff;
            --accent-green: #00ff88;
            --accent-orange: #ff9900;
            --text-color: #e0e6ed;
        }
        body {
            margin: 0;
            padding: 15px;
            background: var(--bg-color);
            color: var(--text-color);
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            display: flex;
            flex-direction: column;
            align-items: center;
            min-height: 100vh;
            overflow-x: hidden;
        }
        h1 {
            margin: 0 0 5px 0;
            font-size: 22px;
            letter-spacing: 1px;
            background: linear-gradient(90deg, #00d2ff, #00ff88);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .subtitle {
            color: #88a0c0;
            font-size: 13px;
            margin-bottom: 15px;
        }
        #webgl-viewport {
            width: 100%;
            max-width: 1100px;
            height: 380px;
            background: radial-gradient(circle at center, #111a2e 0%, #060911 100%);
            border-radius: 12px;
            border: 1px solid rgba(0, 210, 255, 0.3);
            box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.5);
            margin-bottom: 20px;
            position: relative;
        }
        .viewport-overlay {
            position: absolute;
            top: 15px;
            left: 15px;
            font-size: 12px;
            font-family: monospace;
            background: rgba(0, 0, 0, 0.6);
            padding: 8px 12px;
            border-radius: 6px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            pointer-events: none;
        }
        .container {
            display: flex;
            gap: 20px;
            width: 100%;
            max-width: 1100px;
        }
        .card {
            flex: 1;
            background: var(--card-bg);
            border: 1px solid rgba(0, 210, 255, 0.2);
            border-radius: 12px;
            padding: 15px;
            backdrop-filter: blur(10px);
        }
        .card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid rgba(255,255,255,0.1);
            padding-bottom: 8px;
            margin-bottom: 12px;
        }
        .hand-title {
            font-size: 16px;
            font-weight: bold;
        }
        .status-badge {
            padding: 4px 10px;
            border-radius: 20px;
            font-size: 11px;
            font-weight: bold;
        }
        .status-tracked { background: rgba(0, 255, 136, 0.2); color: var(--accent-green); border: 1px solid var(--accent-green); }
        .status-off { background: rgba(255, 50, 50, 0.2); color: #ff5555; border: 1px solid #ff5555; }
        .metric-group {
            margin-bottom: 10px;
        }
        .metric-label {
            font-size: 11px;
            color: #88a0c0;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 3px;
        }
        .metric-value {
            font-family: monospace;
            font-size: 13px;
            background: rgba(0,0,0,0.3);
            padding: 6px 10px;
            border-radius: 6px;
            border: 1px solid rgba(255,255,255,0.05);
        }
    </style>
</head>
<body>
    <h1>ONE SIMULATION — 3D PROBE & NEEDLE WEB VISUALIZER</h1>
    <div class="subtitle">Live 6DoF WebGL Preview (Ultrasound Probe = Left Hand | Biopsy Needle = Right Hand)</div>

    <!-- 3D WEBGL VIEWPORT -->
    <div id="webgl-viewport">
        <div class="viewport-overlay">
            <div><span style="color:#ff9900;">■</span> Probe (Left): <span id="vp-probe">NOT DETECTED</span></div>
            <div><span style="color:#00ff88;">■</span> Needle (Right): <span id="vp-needle">NOT DETECTED</span></div>
        </div>
    </div>

    <!-- METRICS CARDS -->
    <div class="container">
        <!-- LEFT HAND CARD -->
        <div class="card">
            <div class="card-header">
                <span class="hand-title" style="color: var(--accent-orange);">📡 Probe (Left Hand)</span>
                <span id="left-status" class="status-badge status-off">OFFLINE</span>
            </div>
            <div class="metric-group">
                <div class="metric-label">3D Position [X, Y, Z]</div>
                <div id="left-pos" class="metric-value">[ 0.00, 0.00, 0.00 ]</div>
            </div>
            <div class="metric-group">
                <div class="metric-label">6DoF Quaternion [X, Y, Z, W]</div>
                <div id="left-rot" class="metric-value">[ 0.00, 0.00, 0.00, 1.00 ]</div>
            </div>
            <div class="metric-group">
                <div class="metric-label">Gesture & Tool Ownership</div>
                <div id="left-extra" class="metric-value">Gesture: NONE | ownsProbe: false</div>
            </div>
        </div>

        <!-- RIGHT HAND CARD -->
        <div class="card">
            <div class="card-header">
                <span class="hand-title" style="color: var(--accent-green);">💉 Needle (Right Hand)</span>
                <span id="right-status" class="status-badge status-off">OFFLINE</span>
            </div>
            <div class="metric-group">
                <div class="metric-label">3D Position [X, Y, Z]</div>
                <div id="right-pos" class="metric-value">[ 0.00, 0.00, 0.00 ]</div>
            </div>
            <div class="metric-group">
                <div class="metric-label">6DoF Quaternion [X, Y, Z, W]</div>
                <div id="right-rot" class="metric-value">[ 0.00, 0.00, 0.00, 1.00 ]</div>
            </div>
            <div class="metric-group">
                <div class="metric-label">Gesture & Tool Ownership</div>
                <div id="right-extra" class="metric-value">Gesture: NONE | ownsNeedle: false</div>
            </div>
        </div>
    </div>

    <script>
        // THREE.JS 3D SCENE INITIALIZATION
        const viewport = document.getElementById('webgl-viewport');
        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(45, viewport.clientWidth / viewport.clientHeight, 0.1, 100);
        camera.position.set(0, 0, 3.5);

        const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        renderer.setSize(viewport.clientWidth, viewport.clientHeight);
        renderer.setPixelRatio(window.devicePixelRatio);
        viewport.appendChild(renderer.domElement);

        // LIGHTING
        const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
        scene.add(ambientLight);

        const dirLight1 = new THREE.DirectionalLight(0x00d2ff, 0.8);
        dirLight1.position.set(5, 5, 5);
        scene.add(dirLight1);

        const dirLight2 = new THREE.DirectionalLight(0xff9900, 0.6);
        dirLight2.position.set(-5, -5, 5);
        scene.add(dirLight2);

        // GRID & PHANTOM REFERENCE WORKSPACE
        const grid = new THREE.GridHelper(4, 20, 0x00d2ff, 0x172036);
        grid.rotation.x = Math.PI / 2;
        grid.position.z = -0.5;
        scene.add(grid);

        // 1. CREATE ULTRASOUND PROBE 3D MODEL (LEFT HAND - INVERTED TOP/BOTTOM)
        const probeGroup = new THREE.Group();
        // Handle Body
        const handleGeo = new THREE.CylinderGeometry(0.06, 0.08, 0.45, 16);
        const handleMat = new THREE.MeshPhongMaterial({ color: 0xff9900, shininess: 80 });
        const handleMesh = new THREE.Mesh(handleGeo, handleMat);
        probeGroup.add(handleMesh);
        // Transducer Scanning Head (Now at TOP: y = +0.25)
        const headGeo = new THREE.BoxGeometry(0.18, 0.08, 0.12);
        const headMat = new THREE.MeshPhongMaterial({ color: 0x333333, shininess: 100 });
        const headMesh = new THREE.Mesh(headGeo, headMat);
        headMesh.position.y = 0.25;
        probeGroup.add(headMesh);
        // Cable Tail (Now at BOTTOM: y = -0.3)
        const tailGeo = new THREE.CylinderGeometry(0.02, 0.02, 0.2, 8);
        const tailMat = new THREE.MeshBasicMaterial({ color: 0x111111 });
        const tailMesh = new THREE.Mesh(tailGeo, tailMat);
        tailMesh.position.y = -0.3;
        probeGroup.add(tailMesh);
        
        probeGroup.visible = false;
        scene.add(probeGroup);

        // 2. CREATE BIOPSY NEEDLE 3D MODEL (RIGHT HAND - INVERTED TOP/BOTTOM)
        const needleGroup = new THREE.Group();
        // Needle Hub Handle (Now at BOTTOM: y = -0.1)
        const hubGeo = new THREE.CylinderGeometry(0.05, 0.05, 0.18, 12);
        const hubMat = new THREE.MeshPhongMaterial({ color: 0x00ff88, shininess: 90 });
        const hubMesh = new THREE.Mesh(hubGeo, hubMat);
        hubMesh.position.y = -0.1;
        needleGroup.add(hubMesh);
        // Metallic Needle Shaft (Pointing UP: y = +0.35)
        const shaftGeo = new THREE.CylinderGeometry(0.008, 0.008, 0.6, 12);
        const shaftMat = new THREE.MeshPhongMaterial({ color: 0xe0e0e0, shininess: 150 });
        const shaftMesh = new THREE.Mesh(shaftGeo, shaftMat);
        shaftMesh.position.y = 0.35;
        needleGroup.add(shaftMesh);
        // Bevel Tip Cone (At TOP pointing UP: y = +0.67)
        const tipGeo = new THREE.ConeGeometry(0.008, 0.05, 12);
        const tipMesh = new THREE.Mesh(tipGeo, shaftMat);
        tipMesh.position.y = 0.67;
        tipMesh.rotation.x = 0; // Pointing UP
        needleGroup.add(tipMesh);

        needleGroup.visible = false;
        scene.add(needleGroup);

        // ANIMATION LOOP
        function animate() {
            requestAnimationFrame(animate);
            renderer.render(scene, camera);
        }
        animate();

        // RESIZE HANDLER
        window.addEventListener('resize', () => {
            camera.aspect = viewport.clientWidth / viewport.clientHeight;
            camera.updateProjectionMatrix();
            renderer.setSize(viewport.clientWidth, viewport.clientHeight);
        });

        // FETCH UDP DATA & UPDATE 3D SCENE
        async function fetchUDP() {
            try {
                const res = await fetch('/api/data');
                const data = await res.json();
                updateScene(data);
            } catch(e) {}
            setTimeout(fetchUDP, 30);
        }

        function updateScene(data) {
            // Update Probe (Left Hand)
            const left = data.leftHand;
            const leftStatus = document.getElementById('left-status');
            const vpProbe = document.getElementById('vp-probe');

            if (left && left.tracked) {
                leftStatus.innerText = 'TRACKED';
                leftStatus.className = 'status-badge status-tracked';
                vpProbe.innerText = 'ACTIVE (6DoF LOCKED)';
                vpProbe.style.color = '#00ff88';

                document.getElementById('left-pos').innerText = JSON.stringify(left.position);
                document.getElementById('left-rot').innerText = JSON.stringify(left.rotation);
                document.getElementById('left-extra').innerText = `Gesture: ${left.gesture.toUpperCase()} | ownsProbe: ${left.ownsProbe}`;

                // Update 3D Probe Position & Quaternion Rotation
                probeGroup.visible = true;
                probeGroup.position.set(left.position[0], left.position[1], left.position[2]);
                probeGroup.quaternion.set(left.rotation[0], left.rotation[1], left.rotation[2], left.rotation[3]);
            } else {
                leftStatus.innerText = 'NOT DETECTED';
                leftStatus.className = 'status-badge status-off';
                vpProbe.innerText = 'NOT DETECTED';
                vpProbe.style.color = '#ff5555';
                probeGroup.visible = false;
            }

            // Update Needle (Right Hand)
            const right = data.rightHand;
            const rightStatus = document.getElementById('right-status');
            const vpNeedle = document.getElementById('vp-needle');

            if (right && right.tracked) {
                rightStatus.innerText = 'TRACKED';
                rightStatus.className = 'status-badge status-tracked';
                vpNeedle.innerText = 'ACTIVE (6DoF LOCKED)';
                vpNeedle.style.color = '#00ff88';

                document.getElementById('right-pos').innerText = JSON.stringify(right.position);
                document.getElementById('right-rot').innerText = JSON.stringify(right.rotation);
                document.getElementById('right-extra').innerText = `Gesture: ${right.gesture.toUpperCase()} | ownsNeedle: ${right.ownsNeedle}`;

                // Update 3D Needle Position & Quaternion Rotation
                needleGroup.visible = true;
                needleGroup.position.set(right.position[0], right.position[1], right.position[2]);
                needleGroup.quaternion.set(right.rotation[0], right.rotation[1], right.rotation[2], right.rotation[3]);
            } else {
                rightStatus.innerText = 'NOT DETECTED';
                rightStatus.className = 'status-badge status-off';
                vpNeedle.innerText = 'NOT DETECTED';
                vpNeedle.style.color = '#ff5555';
                needleGroup.visible = false;
            }
        }

        fetchUDP();
    </script>
</body>
</html>
"""

class CustomHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/api/data':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            with lock:
                data_str = json.dumps(latest_packet)
            self.wfile.write(data_str.encode('utf-8'))
        else:
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode('utf-8'))

    def log_message(self, format, *args):
        pass

def run_server():
    t = threading.Thread(target=udp_listener, daemon=True)
    t.start()

    with socketserver.TCPServer(("", PORT), CustomHandler) as httpd:
        print(f"==================================================")
        print(f" Web 3D Probe & Needle Visualizer at: http://localhost:{PORT}")
        print(f" Receiving live UDP stream on 127.0.0.1:{UDP_PORT}")
        print(f"==================================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down web visualizer...")

if __name__ == "__main__":
    run_server()
