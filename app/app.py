from flask import Flask, request, jsonify, render_template, send_from_directory
import sqlite3
import json
from datetime import datetime, timedelta
import pytz
import os
from threading import Lock, Thread
import time
from urllib import request as urlrequest
import ssl

app = Flask(__name__)

# Timezone configuration
JAKARTA_TZ = pytz.timezone('Asia/Jakarta')

# Database configuration
DATABASE = '/app/data/battery_monitor.db'
db_lock = Lock()

# Simple in-memory cache for performance optimization
cache = {}
# Simple in-memory cache for performance optimization
cache = {}
CACHE_TIMEOUT = 30  # seconds

# WhatsApp API configuration (can be overridden by environment variables)
WA_BASE_URL = os.environ.get('WA_BASE_URL', 'https://wa.segogoreng.my.id')
WA_SESSION_ID = os.environ.get('WA_SESSION_ID', 'session-cn9pnb1ceezaklj5')
WA_API_KEY = os.environ.get('WA_API_KEY', 'api123@7586948RtHgg')
WA_TARGET = os.environ.get('WA_TARGET', '120363422174561529@g.us')

def _wa_endpoint():
    base = WA_BASE_URL.rstrip('/')
    return f"{base}/api/external/sessions/{WA_SESSION_ID}/send-message"

def _format_number(val, fraction=2):
    if val is None:
        return '-'
    try:
        return f"{float(val):.{fraction}f}"
    except Exception:
        return str(val)

def _format_whatsapp_message(summary: dict) -> str:
    lines = []
    lines.append("🔋 Ringkasan Konsumsi Energi")
    lines.append(f"Periode: {summary.get('period_start')} → {summary.get('period_end')} (WIB)")
    lines.append("")
    lines.append(f"Total Energy: {_format_number(summary.get('total_energy_kwh'), 3)} kWh")
    try:
        est = int(round(float(summary.get('estimated_revenue_rp', 0))))
    except Exception:
        est = summary.get('estimated_revenue_rp', 0)
    lines.append(f"Estimasi Biaya: Rp{est:,}".replace(',', '.'))
    lines.append("")
    lines.append(
        f"Power (W): Min {_format_number(summary.get('min_power'))} • Avg {_format_number(summary.get('avg_power'))} • Max {_format_number(summary.get('max_power'))}"
    )
    lines.append(
        f"Voltage (V): Min {_format_number(summary.get('min_voltage'), 3)} • Max {_format_number(summary.get('max_voltage'), 3)}"
    )
    lines.append(
        f"Current (A): Min {_format_number(summary.get('min_current'), 3)} • Max {_format_number(summary.get('max_current'), 3)}"
    )
    lines.append("")
    lines.append(f"Records: {summary.get('readings_count')}")
    lines.append(f"Generated at: {summary.get('generated_at')}")
    return "\n".join(lines)

def _summary_file_for_run(run_dt: datetime) -> str:
    # run_dt expected tz-aware Asia/Jakarta
    prev_day = run_dt - timedelta(days=1)
    start_date_for_filename = prev_day.strftime('%Y-%m-%d')
    out_dir = os.path.join(os.path.dirname(DATABASE))
    return os.path.join(out_dir, f'daily-summary-{start_date_for_filename}.json')

def _read_summary_from_file(summary_path: str) -> dict:
    with open(summary_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    # The generator returns a raw summary object; manual endpoint returns {'summary': ...}
    return data.get('summary', data)

def send_whatsapp_message(message: str, target: str = None):
    """Send a WhatsApp message via external API using built-in urllib (no extra deps)."""
    if target is None:
        target = WA_TARGET
    payload = json.dumps({'number': target, 'message': message}).encode('utf-8')
    req = urlrequest.Request(
        _wa_endpoint(),
        data=payload,
        headers={
            'Content-Type': 'application/json',
            'X-API-Key': WA_API_KEY,
        },
        method='POST',
    )
    # Handle common TLS
    ctx = ssl.create_default_context()
    with urlrequest.urlopen(req, context=ctx, timeout=15) as resp:
        body = resp.read().decode('utf-8', errors='ignore')
        if resp.status < 200 or resp.status >= 300:
            raise RuntimeError(f"WA API error {resp.status}: {body}")
        try:
            return json.loads(body)
        except Exception:
            return {'raw': body}

def send_daily_summary_whatsapp(run_dt: datetime):
    """Load the summary JSON for the given run_dt window and send to WhatsApp."""
    try:
        summary_path = _summary_file_for_run(run_dt)
        if not os.path.exists(summary_path):
            return {'status': 'not-found', 'file': summary_path}
        summary = _read_summary_from_file(summary_path)
        message = _format_whatsapp_message(summary)
        resp = send_whatsapp_message(message)
        return {'status': 'sent', 'response': resp}
    except Exception as e:
        return {'status': 'error', 'error': str(e)}

def get_cache_key(timeframe, from_date=None, to_date=None):
    """Generate cache key for requests"""
    return f"{timeframe}_{from_date}_{to_date}"

def is_cache_valid(cache_entry):
    """Check if cache entry is still valid"""
    return time.time() - cache_entry['timestamp'] < CACHE_TIMEOUT

def init_db():
    """Initialize the database and create tables if they don't exist"""
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
    
    with sqlite3.connect(DATABASE) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS battery_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                voltage REAL NOT NULL,
                current REAL NOT NULL,
                power REAL NOT NULL,
                energy_kwh REAL NOT NULL,
                timestamp TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create index for faster queries
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_timestamp 
            ON battery_readings(timestamp)
        ''')
        
        conn.commit()

def ensure_data_dir():
    """Ensure /app/data directory exists"""
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)

def _calc_daily_window_for_run(run_dt):
    """Given a Jakarta timezone datetime (run trigger time),
    return (start_time, end_time) for the window 06:00 of previous day to 05:59:59 of run day."""
    # run_dt is expected in Asia/Jakarta timezone
    prev_day = run_dt - timedelta(days=1)
    start_time = datetime(prev_day.year, prev_day.month, prev_day.day, 6, 0, 0)
    end_time = datetime(run_dt.year, run_dt.month, run_dt.day, 5, 59, 59)
    return start_time, end_time

def generate_daily_summary_json(run_dt=None):
    """Generate and persist a daily summary JSON for the window 06:00-05:59.
    If run_dt is None, use current Jakarta time."""
    ensure_data_dir()
    if run_dt is None:
        run_dt = datetime.now(JAKARTA_TZ)

    # Normalize to Jakarta tz (run_dt may already be tz-aware); use naive local string for queries
    if run_dt.tzinfo is None:
        run_dt = JAKARTA_TZ.localize(run_dt)

    window_start, window_end = _calc_daily_window_for_run(run_dt)
    start_str = window_start.strftime('%Y-%m-%d %H:%M:%S')
    end_str = window_end.strftime('%Y-%m-%d %H:%M:%S')

    # File is named by the start date (the "day" being summarized)
    start_date_for_filename = window_start.strftime('%Y-%m-%d')
    out_dir = os.path.join(os.path.dirname(DATABASE))  # /app/data (host-mapped)
    out_path = os.path.join(out_dir, f'daily-summary-{start_date_for_filename}.json')

    # Avoid duplicate generation
    if os.path.exists(out_path):
        return {
            'status': 'exists',
            'file': out_path,
            'period_start': start_str,
            'period_end': end_str
        }

    summary = {
        'period_start': start_str,
        'period_end': end_str,
        'timezone': 'Asia/Jakarta',
        'rate_per_kwh': 1550,
    }

    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Readings count
        cursor.execute('''
            SELECT COUNT(*) as cnt FROM battery_readings
            WHERE datetime(timestamp) >= datetime(?) AND datetime(timestamp) <= datetime(?)
        ''', (start_str, end_str))
        count = cursor.fetchone()['cnt']

        # Energy min/max for consumption
        cursor.execute('''
            SELECT MIN(energy_kwh) as min_energy, MAX(energy_kwh) as max_energy
            FROM battery_readings
            WHERE datetime(timestamp) >= datetime(?) AND datetime(timestamp) <= datetime(?)
        ''', (start_str, end_str))
        row = cursor.fetchone()
        min_energy = row['min_energy'] if row and row['min_energy'] is not None else 0
        max_energy = row['max_energy'] if row and row['max_energy'] is not None else 0
        total_kwh = max(0, (max_energy - min_energy)) if count > 0 else 0

        # Aggregates for V/I/P
        cursor.execute('''
            SELECT 
                MIN(voltage) as min_voltage, MAX(voltage) as max_voltage,
                MIN(current) as min_current, MAX(current) as max_current,
                MIN(power) as min_power, MAX(power) as max_power,
                AVG(power) as avg_power
            FROM battery_readings
            WHERE datetime(timestamp) >= datetime(?) AND datetime(timestamp) <= datetime(?)
        ''', (start_str, end_str))
        agg = cursor.fetchone()

    summary.update({
        'readings_count': count,
        'energy_kwh_start': float(min_energy) if isinstance(min_energy, (int, float)) else min_energy,
        'energy_kwh_end': float(max_energy) if isinstance(max_energy, (int, float)) else max_energy,
        'total_energy_kwh': round(float(total_kwh), 3),
        'estimated_revenue_rp': round(float(total_kwh) * 1550, 0),
        'min_voltage': None if agg['min_voltage'] is None else round(agg['min_voltage'], 3),
        'max_voltage': None if agg['max_voltage'] is None else round(agg['max_voltage'], 3),
        'min_current': None if agg['min_current'] is None else round(agg['min_current'], 3),
        'max_current': None if agg['max_current'] is None else round(agg['max_current'], 3),
        'min_power': None if agg['min_power'] is None else round(agg['min_power'], 2),
        'max_power': None if agg['max_power'] is None else round(agg['max_power'], 2),
        'avg_power': None if agg['avg_power'] is None else round(agg['avg_power'], 2),
        'generated_at': datetime.now(JAKARTA_TZ).strftime('%Y-%m-%d %H:%M:%S')
    })

    # Write to JSON
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    return {
        'status': 'created',
        'file': out_path,
        'summary': summary
    }

def _scheduler_loop():
    """Background loop that waits until 05:59 Asia/Jakarta daily and writes summary JSON."""
    while True:
        now = datetime.now(JAKARTA_TZ)
        next_run = now.replace(hour=5, minute=59, second=0, microsecond=0)
        if now >= next_run:
            next_run = next_run + timedelta(days=1)
        sleep_seconds = max(1, int((next_run - now).total_seconds()))
        try:
            time.sleep(sleep_seconds)
            # Run at the scheduled moment
            result = generate_daily_summary_json(next_run)
            print(f"Daily summary result: {result.get('status')} -> {result.get('file')}")
            # Optionally wait a few minutes and send to WhatsApp automatically (~06:05)
            try:
                send_at = next_run + timedelta(minutes=6)
                now2 = datetime.now(JAKARTA_TZ)
                if send_at > now2:
                    time.sleep(int((send_at - now2).total_seconds()))
                wa_result = send_daily_summary_whatsapp(next_run)
                print(f"Daily WhatsApp send: {wa_result}")
            except Exception as e2:
                print(f"WA send error: {e2}")
            # Small buffer sleep to avoid immediate re-trigger in tight loops
            time.sleep(2)
        except Exception as e:
            print(f"Scheduler error: {e}")
            # Backoff on error
            time.sleep(10)

def start_scheduler_if_needed():
    """Start the daily summary scheduler once (avoid reloader duplication)."""
    debug_flag = str(os.environ.get('FLASK_DEBUG', 'false')).lower() == 'true'
    is_reloader = os.environ.get('WERKZEUG_RUN_MAIN') == 'true'
    should_start = (not debug_flag) or is_reloader
    if should_start:
        t = Thread(target=_scheduler_loop, daemon=True)
        t.start()

@app.route('/api/daily-summary/generate', methods=['POST', 'GET'])
def api_generate_daily_summary():
    """Manual generation endpoint for testing/backfill.
    Optional query param: start_date=YYYY-MM-DD (the date of the 06:00 start).
    If not provided, it will generate for yesterday's 06:00..today 05:59.
    """
    try:
        start_date_str = request.args.get('start_date')
        if start_date_str:
            # Build a run_dt such that window_start = start_date 06:00
            sd = datetime.strptime(start_date_str, '%Y-%m-%d')
            run_dt = datetime(sd.year, sd.month, sd.day + 1, 5, 59, 0)  # next day 05:59
            run_dt = JAKARTA_TZ.localize(run_dt)
        else:
            # Default: generate for yesterday's window
            now = datetime.now(JAKARTA_TZ)
            run_dt = now.replace(hour=5, minute=59, second=0, microsecond=0)
            if now.hour < 6:
                # If before 06:00, the run point would be today 05:59; else tomorrow
                pass
            else:
                run_dt = run_dt + timedelta(days=1)
        result = generate_daily_summary_json(run_dt)
        return jsonify({'status': 'success', 'result': result}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/daily-summary/send', methods=['POST', 'GET'])
def api_send_daily_summary():
    """Manually send the daily summary to WhatsApp.
    Optional query param: start_date=YYYY-MM-DD (date of 06:00 start). If omitted, use yesterday.
    """
    try:
        start_date_str = request.args.get('start_date')
        if start_date_str:
            sd = datetime.strptime(start_date_str, '%Y-%m-%d')
            run_dt = datetime(sd.year, sd.month, sd.day + 1, 5, 59, 0)
            run_dt = JAKARTA_TZ.localize(run_dt)
        else:
            now = datetime.now(JAKARTA_TZ)
            run_dt = now.replace(hour=5, minute=59, second=0, microsecond=0)
            if now.hour >= 6:
                # If after 06:00, send for today's earlier window
                pass
            else:
                # Before 06:00 -> yesterday's window (same run point)
                pass
        result = send_daily_summary_whatsapp(run_dt)
        return jsonify({'status': 'success', 'result': result}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# Removed temporary /api/wa/test endpoint after verification

def get_db_connection():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def dashboard():
    """Main dashboard page"""
    # Cache-bust static JS so browser always fetches latest changes
    return render_template('dashboard.html', static_version=int(time.time()))

@app.route('/icon.svg')
def favicon():
    """Serve the favicon"""
    return send_from_directory('templates', 'icon.svg', mimetype='image/svg+xml')

@app.route('/data', methods=['POST'])
def receive_data():
    """Endpoint to receive data from ESP32"""
    try:
        # Get JSON data from request
        data = request.get_json()
        
        if not data:
            return jsonify({'status': 'error', 'message': 'No JSON data received'}), 400
        
        # Validate required fields
        required_fields = ['voltage', 'current', 'power', 'energy_kwh', 'timestamp']
        for field in required_fields:
            if field not in data:
                return jsonify({'status': 'error', 'message': f'Missing field: {field}'}), 400
        
        # Use current Jakarta time instead of ESP32 timestamp for better accuracy
        # ESP32 timestamp might have timezone issues
        current_jakarta_time = datetime.now(JAKARTA_TZ).strftime('%Y-%m-%d %H:%M:%S')
        
        # Insert data into database
        with db_lock:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO battery_readings (voltage, current, power, energy_kwh, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                ''', (
                    float(data['voltage']),
                    float(data['current']),
                    float(data['power']),
                    float(data['energy_kwh']),
                    current_jakarta_time
                ))
                conn.commit()
        
        return jsonify({'status': 'success', 'message': 'Data saved successfully'}), 200
        
    except Exception as e:
        print(f"Error saving data: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/health')
def health_check():
    """Health check endpoint for monitoring"""
    return jsonify({'status': 'healthy', 'timestamp': datetime.now(JAKARTA_TZ).isoformat()}), 200

@app.route('/api/data', methods=['GET'])
def get_data():
    """API endpoint to get battery data for visualization with caching"""
    try:
        # Get parameters
        timeframe = request.args.get('timeframe', 'day')
        from_date = request.args.get('from')
        to_date = request.args.get('to')
        
        # Check cache for non-real-time data (not 'day' timeframe)
        cache_key = get_cache_key(timeframe, from_date, to_date)
        if timeframe != 'day' and cache_key in cache and is_cache_valid(cache[cache_key]):
            return jsonify(cache[cache_key]['data']), 200
        
        # Calculate time range based on parameters
        now = datetime.now(JAKARTA_TZ)
        
        if from_date and to_date:
            # Custom date range
            start_time_str = from_date + ' 00:00:00'
            end_time_str = to_date + ' 23:59:59'
            timeframe = 'custom'
        else:
            # Predefined timeframe
            if timeframe == 'day':
                start_time = now - timedelta(days=1)
            elif timeframe == 'yesterday':
                # Yesterday 06:00 to today 06:00 (24-hour period from 06:00 to 06:00)
                yesterday = now - timedelta(days=1)
                start_time = datetime(yesterday.year, yesterday.month, yesterday.day, 6, 0, 0)
                end_time = datetime(now.year, now.month, now.day, 6, 0, 0)
                start_time_str = start_time.strftime('%Y-%m-%d %H:%M:%S')
                end_time_str = end_time.strftime('%Y-%m-%d %H:%M:%S')
            elif timeframe == 'week':
                start_time = now - timedelta(weeks=1)
            elif timeframe == 'month':
                start_time = now - timedelta(days=30)
            else:
                start_time = now - timedelta(days=1)  # Default to day
            
            if timeframe != 'yesterday':  # Only set these if not yesterday
                start_time_str = start_time.strftime('%Y-%m-%d %H:%M:%S')
                end_time_str = now.strftime('%Y-%m-%d %H:%M:%S')
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Define sampling intervals and limits based on timeframe for better performance
            if timeframe == 'day':
                # For 24 hours: sample every 2 minutes, max 500 points
                sample_interval = 2
                max_points = 500
            elif timeframe == 'yesterday':
                # For yesterday: sample every 2 minutes, max 500 points
                sample_interval = 2
                max_points = 500
            elif timeframe == 'week':
                # For 7 days: sample every 15 minutes, max 400 points
                sample_interval = 15
                max_points = 400
            elif timeframe == 'month':
                # For 30 days: sample every 60 minutes, max 300 points
                sample_interval = 60
                max_points = 300
            else:
                sample_interval = 2
                max_points = 500
            
            # Use SQL-based sampling for better performance with large datasets
            if from_date and to_date:
                # For custom date range, use more aggressive sampling for performance
                days_diff = (datetime.strptime(to_date, '%Y-%m-%d') - datetime.strptime(from_date, '%Y-%m-%d')).days
                if days_diff > 30:
                    # For ranges > 30 days, sample every 2 hours
                    sample_minutes = 120
                    max_points = 200
                elif days_diff > 7:
                    # For ranges > 7 days, sample every hour
                    sample_minutes = 60
                    max_points = 300
                else:
                    sample_minutes = sample_interval
                
                # Use database-level sampling with row_number for better performance
                cursor.execute('''
                    SELECT voltage, current, power, energy_kwh, timestamp, created_at
                    FROM (
                        SELECT voltage, current, power, energy_kwh, timestamp, created_at,
                               ROW_NUMBER() OVER (ORDER BY timestamp) as rn,
                               COUNT(*) OVER () as total_rows
                        FROM battery_readings 
                        WHERE date(timestamp) >= date(?) AND date(timestamp) <= date(?)
                    ) ranked
                    WHERE rn % CAST((total_rows / ?) AS INTEGER) = 1 OR rn = total_rows
                    ORDER BY timestamp ASC
                    LIMIT ?
                ''', (from_date, to_date, max_points, max_points))
            else:
                # For predefined timeframes, use time-based sampling against Jakarta-local 'timestamp'
                cursor.execute('''
                    SELECT voltage, current, power, energy_kwh, timestamp, created_at
                    FROM battery_readings 
                    WHERE datetime(timestamp) >= datetime(?)
                    AND (
                        strftime('%s', timestamp) % (? * 60) = 0
                        OR timestamp = (SELECT MAX(timestamp) FROM battery_readings WHERE datetime(timestamp) >= datetime(?))
                    )
                    ORDER BY timestamp ASC
                    LIMIT ?
                ''', (start_time_str, sample_interval, start_time_str, max_points))
            
            rows = cursor.fetchall()
            
            # Convert to list of dictionaries; always use Jakarta-local 'timestamp' for labels
            data = []
            for row in rows:
                label_ts = row['timestamp']
                data.append({
                    'voltage': row['voltage'],
                    'current': row['current'],
                    'power': row['power'],
                    'energy_kwh': row['energy_kwh'],
                    'timestamp': label_ts,
                    'created_at': row['created_at']
                })
        
        response_data = {
            'status': 'success',
            'data': data,
            'timeframe': timeframe,
            'total_records': len(data)
        }
        
        # Cache non-real-time data for performance
        if timeframe != 'day':
            cache[cache_key] = {
                'data': response_data,
                'timestamp': time.time()
            }
            
            # Clean old cache entries to prevent memory bloat
            current_time = time.time()
            cache_keys_to_delete = [k for k, v in cache.items() 
                                   if current_time - v['timestamp'] > CACHE_TIMEOUT * 2]
            for k in cache_keys_to_delete:
                del cache[k]
        
        return jsonify(response_data), 200
        
    except Exception as e:
        print(f"Error retrieving data: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/connection-status', methods=['GET'])
def get_connection_status():
    """Check ESP32 connection status based on latest data timestamp"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get the latest data timestamp
            cursor.execute('''
                SELECT timestamp, voltage, current, power 
                FROM battery_readings 
                ORDER BY timestamp DESC 
                LIMIT 1
            ''')
            
            latest = cursor.fetchone()
            
            if not latest:
                return jsonify({
                    'status': 'no_data',
                    'connected': False,
                    'message': 'Tidak ada data ditemukan',
                    'last_update': None,
                    'offline_duration': None
                }), 200
            
            # Parse the latest timestamp
            latest_time_str = latest['timestamp']
            latest_time = datetime.strptime(latest_time_str, '%Y-%m-%d %H:%M:%S')
            latest_time = JAKARTA_TZ.localize(latest_time)
            
            # Calculate time difference from now
            now = datetime.now(JAKARTA_TZ)
            time_diff = now - latest_time
            offline_minutes = time_diff.total_seconds() / 60
            
            # Connection status logic
            # ESP32 sends data every 2 seconds, so if more than 5 minutes no data = offline
            OFFLINE_THRESHOLD_MINUTES = 5
            is_connected = offline_minutes <= OFFLINE_THRESHOLD_MINUTES
            
            # Format offline duration
            if offline_minutes < 1:
                offline_duration = f"{int(time_diff.total_seconds())} detik"
            elif offline_minutes < 60:
                offline_duration = f"{int(offline_minutes)} menit"
            else:
                hours = int(offline_minutes / 60)
                remaining_minutes = int(offline_minutes % 60)
                offline_duration = f"{hours} jam {remaining_minutes} menit"
            
            return jsonify({
                'status': 'connected' if is_connected else 'disconnected',
                'connected': is_connected,
                'message': 'ESP32 terhubung' if is_connected else f'ESP32 terputus sejak {offline_duration} yang lalu',
                'last_update': latest_time_str,
                'offline_duration': offline_duration if not is_connected else None,
                'offline_minutes': int(offline_minutes),
                'latest_data': {
                    'voltage': latest['voltage'],
                    'current': latest['current'],
                    'power': latest['power']
                }
            }), 200
            
    except Exception as e:
        print(f"Error checking connection status: {str(e)}")
        return jsonify({
            'status': 'error',
            'connected': False,
            'message': f'Error: {str(e)}',
            'last_update': None,
            'offline_duration': None
        }), 500

@app.route('/api/period-summary', methods=['GET'])
def get_period_summary():
    """Get total energy consumption and revenue for selected timeframe"""
    try:
        timeframe = request.args.get('timeframe', 'day')
        from_date = request.args.get('from')
        to_date = request.args.get('to')
        
        now = datetime.now(JAKARTA_TZ)
        
        # Determine start and end time based on timeframe
        if timeframe == 'day':
            # Same as daily energy logic
            if now.hour >= 6:
                start_time = datetime(now.year, now.month, now.day, 6, 0, 0)
            else:
                yesterday = now - timedelta(days=1)
                start_time = datetime(yesterday.year, yesterday.month, yesterday.day, 6, 0, 0)
            end_time = now
            period_label = "Today"
            
        elif timeframe == 'yesterday':
            # Yesterday 06:00 to today 06:00 (24-hour period from 06:00 to 06:00)
            yesterday = now - timedelta(days=1)
            start_time = datetime(yesterday.year, yesterday.month, yesterday.day, 6, 0, 0)
            end_time = datetime(now.year, now.month, now.day, 6, 0, 0)
            period_label = "Yesterday (06:00-06:00)"
            
        elif timeframe == 'week':
            # Last 7 days
            start_time = now - timedelta(days=7)
            end_time = now
            period_label = "Last 7 Days"
            
        elif timeframe == 'month':
            # Last 30 days
            start_time = now - timedelta(days=30)
            end_time = now
            period_label = "Last 30 Days"
            
        elif timeframe == 'custom' and from_date and to_date:
            # Custom date range
            start_time = datetime.strptime(from_date, '%Y-%m-%d')
            end_time = datetime.strptime(to_date, '%Y-%m-%d') + timedelta(days=1) - timedelta(seconds=1)
            period_label = f"{from_date} to {to_date}"
            
        else:
            # Default to today
            if now.hour >= 6:
                start_time = datetime(now.year, now.month, now.day, 6, 0, 0)
            else:
                yesterday = now - timedelta(days=1)
                start_time = datetime(yesterday.year, yesterday.month, yesterday.day, 6, 0, 0)
            end_time = now
            period_label = "Today"
        
        start_time_str = start_time.strftime('%Y-%m-%d %H:%M:%S')
        end_time_str = end_time.strftime('%Y-%m-%d %H:%M:%S')
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Optimized query - use single query with MIN/MAX for better performance
            cursor.execute('''
                SELECT 
                    MIN(energy_kwh) as first_energy,
                    MAX(energy_kwh) as last_energy,
                    COUNT(*) as total_readings
                FROM battery_readings 
                WHERE datetime(timestamp) >= datetime(?) AND datetime(timestamp) <= datetime(?)
            ''', (start_time_str, end_time_str))
            
            result = cursor.fetchone()
            
            total_consumption_kwh = 0
            if result and result['first_energy'] is not None and result['last_energy'] is not None:
                total_consumption_kwh = result['last_energy'] - result['first_energy']
                total_consumption_kwh = max(0, total_consumption_kwh)  # Ensure non-negative
            
            # Calculate revenue (Rp1550/kWh)
            rate_per_kwh = 1550
            total_revenue = total_consumption_kwh * rate_per_kwh
        
        return jsonify({
            'status': 'success',
            'timeframe': timeframe,
            'period_label': period_label,
            'total_energy_kwh': round(total_consumption_kwh, 3),
            'total_revenue_rp': round(total_revenue, 0),
            'rate_per_kwh': rate_per_kwh,
            'period_start': start_time.strftime('%Y-%m-%d %H:%M:%S'),
            'period_end': end_time.strftime('%Y-%m-%d %H:%M:%S')
        }), 200
        
    except Exception as e:
        print(f"Error calculating period summary: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/daily-energy', methods=['GET'])
def get_daily_energy():
    """Get daily energy consumption with 06:00 reset"""
    try:
        now = datetime.now()
        
        # Calculate today's 06:00 start time
        if now.hour >= 6:
            # Today 06:00
            today_start = datetime(now.year, now.month, now.day, 6, 0, 0)
        else:
            # Yesterday 06:00
            yesterday = now - timedelta(days=1)
            today_start = datetime(yesterday.year, yesterday.month, yesterday.day, 6, 0, 0)
        
        start_time_str = today_start.strftime('%Y-%m-%d %H:%M:%S')
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get first and last energy reading for the period
            cursor.execute('''
                SELECT energy_kwh, timestamp 
                FROM battery_readings 
                WHERE datetime(timestamp) >= datetime(?)
                ORDER BY timestamp ASC
                LIMIT 1
            ''', (start_time_str,))
            
            first_reading = cursor.fetchone()
            
            cursor.execute('''
                SELECT energy_kwh, timestamp 
                FROM battery_readings 
                WHERE datetime(timestamp) >= datetime(?)
                ORDER BY timestamp DESC
                LIMIT 1
            ''', (start_time_str,))
            
            last_reading = cursor.fetchone()
            
            daily_consumption = 0
            if first_reading and last_reading:
                daily_consumption = last_reading['energy_kwh'] - first_reading['energy_kwh']
                daily_consumption = max(0, daily_consumption)  # Ensure non-negative
        
        return jsonify({
            'status': 'success',
            'daily_energy_kwh': round(daily_consumption, 3),
            'period_start': today_start.strftime('%Y-%m-%d %H:%M:%S'),
            'period_end': now.strftime('%Y-%m-%d %H:%M:%S')
        }), 200
        
    except Exception as e:
        print(f"Error calculating daily energy: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get current statistics"""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get latest reading
            cursor.execute('''
                SELECT voltage, current, power, energy_kwh, timestamp, created_at
                FROM battery_readings 
                ORDER BY timestamp DESC
                LIMIT 1
            ''')
            
            latest = cursor.fetchone()
            
            # Get total records count
            cursor.execute('SELECT COUNT(*) as total FROM battery_readings')
            total_records = cursor.fetchone()['total']
        
        if latest:
            return jsonify({
                'status': 'success',
                'latest_reading': {
                    'voltage': latest['voltage'],
                    'current': latest['current'],
                    'power': latest['power'],
                    'energy_kwh': latest['energy_kwh'],
                    'timestamp': latest['timestamp'],
                    'created_at': latest['created_at']
                },
                'total_records': total_records
            }), 200
        else:
            return jsonify({
                'status': 'success',
                'latest_reading': None,
                'total_records': 0
            }), 200
            
    except Exception as e:
        print(f"Error getting stats: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

if __name__ == '__main__':
    # Initialize database
    init_db()
    # Start daily summary scheduler
    start_scheduler_if_needed()
    
    # Run the app
    app.run(host='0.0.0.0', port=5000, debug=True)