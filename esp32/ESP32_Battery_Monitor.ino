/*
 * ESP32 Battery Monitor with PZEM-017 - Flask Server Client
 * 
 * This code reads data from PZEM-017 power monitor via RS485 (Modbus)
 * and sends the data to a Flask server via HTTP POST requests
 * 
 * Hardware connections:
 * - PZEM-017 A -> GPIO 16 (RX2)  
 * - PZEM-017 B -> GPIO 17 (TX2)
 * - DE/RE Pin -> GPIO 4
 * - ESP32 3.3V -> PZEM-017 VCC
 * - ESP32 GND -> PZEM-017 GND
 * 
 * Server endpoint: http://20.20.200.3:5000/data
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <ModbusMaster.h>
#include <time.h>

// WiFi credentials - gunakan yang sudah bekerja
const char* ssid = "Yes";           
const char* password = "sukoharjo"; 

// Server configuration - IP PC Anda dengan port Docker
const char* serverURL = "http://20.20.200.3:5000/data";

// RS485 Configuration - sama seperti yang sudah bekerja
#define RS485_RX_PIN 16
#define RS485_TX_PIN 17
#define RS485_DE_RE_PIN 4
#define MODBUS_BAUD 9600
#define MODBUS_SLAVE_ID 1

// Modbus dan timing
ModbusMaster modbus;

// Timing configuration
unsigned long lastSensorRead = 0;
unsigned long lastDataSend = 0;
unsigned long lastNTPSync = 0;  // NEW: Track last NTP sync time
const unsigned long SENSOR_INTERVAL = 2000;     // Read sensor every 2 seconds
const unsigned long SEND_INTERVAL = 5000;       // Send data every 5 seconds
const unsigned long NTP_SYNC_INTERVAL = 3600000; // Sync NTP every 1 hour (1 * 60 * 60 * 1000)
unsigned long startTime = 0;

// Data storage
struct BatteryData {
  bool valid = false;
  float voltage = 0.0;
  float current = 0.0;
  float power = 0.0;
  float energy_kWh = 0.0;
  String error = "";
};

BatteryData currentData;
BatteryData accumulatedData;
int readingCount = 0;

// Time configuration - menggunakan NTP server Indonesia yang lebih reliable
const char* ntpServer1 = "id.pool.ntp.org";      // NTP server Indonesia
const char* ntpServer2 = "time.google.com";       // Google NTP sebagai backup
const char* ntpServer3 = "pool.ntp.org";          // NTP pool global
const long gmtOffset_sec = 25200;  // GMT+7 (Indonesia)
const int daylightOffset_sec = 0;

// Utility functions untuk RS485
void preTransmission() {
  digitalWrite(RS485_DE_RE_PIN, HIGH); 
}

void postTransmission() {
  digitalWrite(RS485_DE_RE_PIN, LOW);  
}

void setup() {
  Serial.begin(115200);
  delay(2000);
  Serial.println("ESP32 Battery Monitor Starting...");
  
  startTime = millis();
  
  // Setup RS485
  setupModbus();
  
  // Connect to WiFi
  connectToWiFi();
  
  // Initialize NTP time dengan multiple servers untuk reliability
  performNTPSync();
  lastNTPSync = millis();  // Record initial sync time
  
  Serial.println("Setup completed. Starting main loop...");
  Serial.printf("NTP will re-sync every 1 hour (%lu ms)\n", NTP_SYNC_INTERVAL);
  Serial.println("Will send data to: " + String(serverURL));
}

void loop() {
  unsigned long currentTime = millis();
  
  // Read sensor data at regular intervals
  if (currentTime - lastSensorRead >= SENSOR_INTERVAL) {
    readSensorData();
    lastSensorRead = currentTime;
  }
  
  // Send accumulated data at regular intervals
  if (currentTime - lastDataSend >= SEND_INTERVAL) {
    if (readingCount > 0) {
      sendDataToServer();
    }
    lastDataSend = currentTime;
  }
  
  // NEW: Periodic NTP synchronization every 1 hour
  if (currentTime - lastNTPSync >= NTP_SYNC_INTERVAL) {
    Serial.println("=== Scheduled NTP Re-synchronization (1 hour interval) ===");
    performNTPSync();
    lastNTPSync = currentTime;
  }
  
  // Small delay to prevent watchdog reset
  delay(100);
}

void connectToWiFi() {
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println();
    Serial.println("WiFi connected successfully!");
    Serial.print("IP address: ");
    Serial.println(WiFi.localIP());
    Serial.print("RSSI: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");
  } else {
    Serial.println();
    Serial.println("Failed to connect to WiFi. Restarting...");
    ESP.restart();
  }
}

void setupTimeSync() {
  Serial.println("Setting up time synchronization...");
  
  // Configure NTP dengan multiple servers
  configTime(gmtOffset_sec, daylightOffset_sec, ntpServer1, ntpServer2, ntpServer3);
  
  Serial.print("Waiting for NTP time sync");
  int attempts = 0;
  const int maxAttempts = 30; // Wait max 30 seconds
  
  while (!time(nullptr) && attempts < maxAttempts) {
    Serial.print(".");
    delay(1000);
    attempts++;
  }
  
  if (time(nullptr)) {
    Serial.println("\n✓ Time synchronized successfully!");
    
    // Print current time
    time_t now = time(nullptr);
    struct tm timeinfo;
    localtime_r(&now, &timeinfo);
    
    char timeStr[64];
    strftime(timeStr, sizeof(timeStr), "%Y-%m-%d %H:%M:%S %Z", &timeinfo);
    Serial.printf("Current time: %s\n", timeStr);
  } else {
    Serial.println("\n✗ Failed to synchronize time with NTP servers");
    Serial.println("Will use system time (may be inaccurate)");
  }
}

// NEW: Enhanced NTP sync function with better logging and retry logic
void performNTPSync() {
  Serial.println("Setting up time synchronization...");
  
  // Record time before sync for drift calculation
  time_t timeBefore = time(nullptr);
  
  // Configure NTP dengan multiple servers
  configTime(gmtOffset_sec, daylightOffset_sec, ntpServer1, ntpServer2, ntpServer3);
  
  Serial.print("Waiting for NTP time sync");
  int attempts = 0;
  const int maxAttempts = 30; // Wait max 30 seconds
  
  while (!time(nullptr) && attempts < maxAttempts) {
    Serial.print(".");
    delay(1000);
    attempts++;
  }
  
  time_t timeAfter = time(nullptr);
  
  if (timeAfter > 1600000000) { // Valid time (after 2020)
    Serial.println("\n✓ Time synchronized successfully!");
    
    // Show time correction if this was a re-sync
    if (timeBefore > 1600000000) {
      long timeDrift = timeAfter - timeBefore;
      Serial.printf("Time drift corrected: %ld seconds\n", timeDrift);
      if (abs(timeDrift) > 60) {
        Serial.printf("WARNING: Large time drift detected (%ld seconds)\n", timeDrift);
      }
    }
    
    // Print current time
    struct tm timeinfo;
    localtime_r(&timeAfter, &timeinfo);
    
    char timeStr[64];
    strftime(timeStr, sizeof(timeStr), "%Y-%m-%d %H:%M:%S %Z", &timeinfo);
    Serial.printf("Current time: %s\n", timeStr);
    
    // Calculate next sync time
    unsigned long nextSyncIn = NTP_SYNC_INTERVAL / 60000; // minutes
    Serial.printf("Next NTP sync in: %lu minutes (1 hour)\n", nextSyncIn);
    
  } else {
    Serial.println("\n✗ Failed to synchronize time with NTP servers");
    Serial.println("Will retry in 5 minutes...");
    
    // Schedule retry in 5 minutes instead of waiting 1 hour
    lastNTPSync = millis() - (NTP_SYNC_INTERVAL - 300000); // Retry in 5 min
  }
}

void setupModbus() {
  pinMode(RS485_DE_RE_PIN, OUTPUT);
  digitalWrite(RS485_DE_RE_PIN, LOW);
  
  Serial2.begin(MODBUS_BAUD, SERIAL_8N2, RS485_RX_PIN, RS485_TX_PIN);
  modbus.begin(MODBUS_SLAVE_ID, Serial2);
  modbus.preTransmission(preTransmission);
  modbus.postTransmission(postTransmission);
  
  Serial.println("Modbus initialized (9600 baud, 8N2)");
}

void readSensorData() {
  Serial.println("Reading PZEM data...");
  
  BatteryData data;
  uint8_t result = modbus.readInputRegisters(0x0000, 6);
  
  if (result == modbus.ku8MBSuccess) {
    uint16_t voltage_raw = modbus.getResponseBuffer(0x0000);
    uint16_t current_raw = modbus.getResponseBuffer(0x0001);
    
    uint32_t power_raw = ((uint32_t)modbus.getResponseBuffer(0x0003) << 16) + modbus.getResponseBuffer(0x0002);
    uint32_t energy_raw = ((uint32_t)modbus.getResponseBuffer(0x0005) << 16) + modbus.getResponseBuffer(0x0004);
    
    data.voltage = voltage_raw / 100.0;
    data.current = current_raw / 100.0;
    data.power = power_raw / 10.0;
    data.energy_kWh = energy_raw / 1000.0;
    data.valid = true;
    data.error = "";
    
    // Store current reading
    currentData = data;
    
    // Accumulate data for averaging
    if (readingCount == 0) {
      // First reading
      accumulatedData = data;
    } else {
      // Average with previous readings
      accumulatedData.voltage = (accumulatedData.voltage * readingCount + data.voltage) / (readingCount + 1);
      accumulatedData.current = (accumulatedData.current * readingCount + data.current) / (readingCount + 1);
      accumulatedData.power = (accumulatedData.power * readingCount + data.power) / (readingCount + 1);
      accumulatedData.energy_kWh = data.energy_kWh; // Energy is cumulative, use latest
      accumulatedData.valid = true;
    }
    
    readingCount++;
    
    // Print current readings
    Serial.printf("PZEM OK - V:%.2fV I:%.2fA P:%.1fW E:%.3fkWh (readings: %d)\n", 
                  data.voltage, data.current, data.power, data.energy_kWh, readingCount);
    
  } else {
    currentData.valid = false;
    switch(result) {
      case 0xE0: currentData.error = "INVALID_SLAVE_ID"; break;
      case 0xE1: currentData.error = "INVALID_FUNCTION"; break;
      case 0xE2: currentData.error = "RESPONSE_TIMED_OUT"; break;
      case 0xE3: currentData.error = "INVALID_CRC"; break;
      default: currentData.error = "UNKNOWN_ERROR_0x" + String(result, HEX); break;
    }
    
    Serial.printf("PZEM ERROR: %s (0x%02X)\n", currentData.error.c_str(), result);
  }
}

void sendDataToServer() {
  if (!accumulatedData.valid) {
    Serial.println("No valid data to send");
    return;
  }
  
  // Check WiFi connection
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi not connected. Attempting to reconnect...");
    connectToWiFi();
    return;
  }
  
  HTTPClient http;
  http.begin(serverURL);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(10000); // 10 second timeout
  
  // Create JSON payload
  DynamicJsonDocument doc(1024);
  doc["voltage"] = round(accumulatedData.voltage * 100) / 100.0;
  doc["current"] = round(accumulatedData.current * 1000) / 1000.0;
  doc["power"] = round(accumulatedData.power * 100) / 100.0;
  doc["energy_kwh"] = round(accumulatedData.energy_kWh * 1000) / 1000.0;
  doc["timestamp"] = getTimestamp();
  
  String jsonString;
  serializeJson(doc, jsonString);
  
  Serial.println("Sending data to server:");
  Serial.println(jsonString);
  
  // Send POST request
  int httpResponseCode = http.POST(jsonString);
  
  if (httpResponseCode > 0) {
    String response = http.getString();
    Serial.printf("HTTP Response Code: %d\n", httpResponseCode);
    Serial.println("Server Response: " + response);
    
    if (httpResponseCode == 200) {
      Serial.println("✓ Data sent successfully!");
      
      // Reset accumulated data
      readingCount = 0;
      accumulatedData.valid = false;
    } else {
      Serial.printf("✗ Server error: %d\n", httpResponseCode);
    }
  } else {
    Serial.printf("✗ HTTP Error: %d\n", httpResponseCode);
    Serial.println("Failed to send data to server");
  }
  
  http.end();
}

String getTimestamp() {
  time_t now;
  struct tm timeinfo;
  time(&now);
  localtime_r(&now, &timeinfo);
  
  // Enhanced time validation with automatic NTP retry
  if (now < 1600000000) {
    Serial.println("Warning: Time not synchronized, scheduling immediate NTP sync");
    // Force immediate NTP sync on next loop iteration
    lastNTPSync = 0;
    return "2025-09-14T12:00:00+07:00"; // Fallback timestamp
  }
  
  char timestamp[35];
  // Format: 2025-09-14T11:30:45+07:00 (ISO 8601 with timezone)
  strftime(timestamp, sizeof(timestamp), "%Y-%m-%dT%H:%M:%S+07:00", &timeinfo);
  
  return String(timestamp);
}

void printSystemInfo() {
  Serial.println("=== System Information ===");
  Serial.printf("Free heap: %d bytes\n", ESP.getFreeHeap());
  Serial.printf("WiFi RSSI: %d dBm\n", WiFi.RSSI());
  Serial.printf("Uptime: %lu seconds\n", (millis() - startTime) / 1000);
  Serial.printf("Current time: %s\n", getTimestamp().c_str());
  
  // NTP status info
  unsigned long timeSinceLastNTP = millis() - lastNTPSync;
  unsigned long minutesToNextNTP = (NTP_SYNC_INTERVAL - timeSinceLastNTP) / 60000;
  Serial.printf("Last NTP sync: %lu minutes ago\n", timeSinceLastNTP / 60000);
  Serial.printf("Next NTP sync: in %lu minutes\n", minutesToNextNTP);
  
  Serial.printf("Total readings: %d\n", readingCount);
  Serial.printf("Server URL: %s\n", serverURL);
  if (currentData.valid) {
    Serial.printf("Latest: V:%.2f I:%.3f P:%.1f E:%.3f\n", 
                  currentData.voltage, currentData.current, currentData.power, currentData.energy_kWh);
  } else {
    Serial.printf("Latest: ERROR - %s\n", currentData.error.c_str());
  }
  Serial.println("===========================");
}

// Optional: Call this function periodically to monitor system health
void systemHealthCheck() {
  static unsigned long lastHealthCheck = 0;
  unsigned long currentTime = millis();
  
  if (currentTime - lastHealthCheck >= 300000) { // Every 5 minutes
    printSystemInfo();
    lastHealthCheck = currentTime;
    
    // Check if heap is getting low
    if (ESP.getFreeHeap() < 50000) {
      Serial.println("Warning: Low heap memory!");
    }
    
    // Check WiFi signal strength
    if (WiFi.RSSI() < -80) {
      Serial.println("Warning: Weak WiFi signal!");
    }
    
    // Check if data is still valid
    if (!currentData.valid) {
      Serial.println("Warning: No valid sensor data!");
    }
  }
}