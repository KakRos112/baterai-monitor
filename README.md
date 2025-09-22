# 🔋 Battery Monitor IoT System

Sistem pemantauan baterai IoT menggunakan ESP32 dengan sensor PZEM-017 dan dashboard web Flask dengan Tailwind CSS.

## 📋 Arsitektur Sistem

```
ESP32 + PZEM-017  ──HTTP POST──>  Custom Docker Network  ──>  Flask Server
     (WiFi Client)                  (20.20.200.3:5000)      (SQLite + Web UI)
```

### Komponen:
- **ESP32**: Membaca data dari PZEM-017 via RS485/Modbus
- **Custom Docker Network**: Container dengan IP tetap `20.20.200.3`
- **Flask Container**: API backend untuk menerima dan menyimpan data
- **SQLite Database**: Penyimpanan data historis
- **Web Dashboard**: Interface monitoring dengan charts (Tailwind CSS + Chart.js)

### Konfigurasi Jaringan:
- PC Anda menggunakan koneksi LAN dengan IP yang sama: `20.20.200.3`
- Docker menggunakan custom network dengan subnet `20.20.200.0/24`
- ESP32 dapat mengakses container langsung via IP `20.20.200.3:5000`

## 🚀 Quick Start

### 1. Jalankan Server Docker

```bash
# Windows PowerShell
.\Start-BatteryMonitor.ps1

# Linux/Mac
docker-compose up -d --build
```

### 2. Konfigurasi ESP32

1. Upload kode `esp32/ESP32_Battery_Monitor.ino` ke ESP32
2. Pastikan WiFi credentials sudah benar:
   ```cpp
   const char* ssid = "Yes";           
   const char* password = "sukoharjo"; 
   ```
3. Server endpoint otomatis: `http://192.168.1.21:5000/data`

### 3. Akses Dashboard

- **Web Dashboard**: http://localhost:5000
- **API Health**: http://localhost:5000/health

## 🔧 Hardware Setup

### Koneksi ESP32 ↔ PZEM-017:
```
PZEM-017 A    →  ESP32 GPIO 16 (RX2)
PZEM-017 B    →  ESP32 GPIO 17 (TX2)  
DE/RE Pin     →  ESP32 GPIO 4
PZEM VCC      →  ESP32 3.3V
PZEM GND      →  ESP32 GND
```

### Spesifikasi:
- **Protocol**: Modbus RTU via RS485
- **Baud Rate**: 9600 (8N2)
- **Update Rate**: 2 detik (sensor), 30 detik (kirim data)

## 📊 Dashboard Features

### Real-time Metrics:
- ⚡ **Voltage** (Volts)
- 🔌 **Current** (Amperes)  
- 🔥 **Power** (Watts)
- 📈 **Daily Energy** (kWh, reset 06:00)

### Charts:
- Voltage & Current timeline
- Power consumption graph
- Energy consumption history

### Time Filters:
- 24 Hours
- 7 Days  
- 30 Days

## 🌐 API Endpoints

### Receive Data (ESP32 → Server)
```http
POST /data
Content-Type: application/json

{
  "voltage": 12.45,
  "current": 2.34,
  "power": 29.12,
  "energy_kwh": 0.145,
  "timestamp": "2025-09-14 10:30:00"
}
```

### Get Historical Data
```http
GET /api/data?timeframe=day
GET /api/data?timeframe=week  
GET /api/data?timeframe=month
```

### Get Current Stats
```http
GET /api/stats
```

### Daily Energy (06:00 Reset)
```http
GET /api/daily-energy
```

## 📁 Struktur Project

```
baterai-monitor/
├── docker-compose.yml          # Docker configuration
├── Start-BatteryMonitor.ps1    # Windows startup script
├── Stop-BatteryMonitor.ps1     # Windows stop script
├── README.md                   # Documentation
├── app/                        # Flask application
│   ├── app.py                  # Main Flask app
│   ├── Dockerfile              # Docker image config
│   ├── requirements.txt        # Python dependencies
│   ├── templates/
│   │   └── dashboard.html      # Web dashboard (Tailwind CSS)
│   └── static/
│       └── js/
│           └── dashboard.js    # Dashboard JavaScript
└── esp32/
    └── ESP32_Battery_Monitor.ino # Arduino code
```

## 🔨 Commands

### Docker Management:
```bash
# Start system
docker-compose up -d --build

# Check status  
docker-compose ps

# View logs
docker-compose logs -f

# Stop system
docker-compose down

# Remove with data
docker-compose down -v
```

### Development:
```bash
# Rebuild app only
docker-compose up -d --build baterai-monitor

# Access container shell
docker-compose exec baterai-monitor /bin/bash

# View database
docker-compose exec baterai-monitor sqlite3 /app/data/battery_monitor.db
```

## 🌍 Network Configuration

- **Docker Network**: `20.20.200.0/24`
- **Server IP**: `20.20.200.3:5000`  
- **Gateway**: `20.20.200.1`

ESP32 otomatis mengirim data ke IP statis Docker container.

## 🔍 Troubleshooting

### ESP32 Issues:
```cpp
// Check serial monitor untuk:
- WiFi connection status
- PZEM reading errors
- HTTP response codes
```

### Server Issues:
```bash
# Check container logs
docker-compose logs baterai-monitor

# Check database
docker-compose exec baterai-monitor ls -la /app/data/

# Test API manually
curl -X POST http://localhost:5000/data \
  -H "Content-Type: application/json" \
  -d '{"voltage":12.5,"current":1.2,"power":15,"energy_kwh":0.1,"timestamp":"2025-09-14 10:30:00"}'
```

### Dashboard Issues:
- Clear browser cache
- Check network connectivity
- Verify container is running: `docker-compose ps`

## 📈 Data Storage

- **Database**: SQLite (`/app/data/battery_monitor.db`)
- **Persistence**: Docker volume `battery_data`
- **Backup**: Data survives container restarts

### Daily Energy Logic:
- Reset setiap hari jam 06:00 pagi
- Calculated: `latest_energy - first_energy_since_06:00`
- Timezone: GMT+7 (Indonesia)

## 🔐 Security Notes

- Sistem untuk penggunaan lokal/development
- Untuk production: tambahkan authentication
- Database credentials default (ganti untuk production)

## 📱 Mobile Responsive

Dashboard fully responsive dengan Tailwind CSS:
- Mobile-first design
- Touch-friendly interface  
- Optimized charts untuk semua screen sizes

---

**Version**: 1.0  
**Author**: Battery Monitor System  
**License**: MIT