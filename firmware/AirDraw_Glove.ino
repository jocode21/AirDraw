/*
 * AirDraw Pro — ESP32 glove firmware skeleton (v2.1)
 * Board: ESP32 DevKit V1. No flex sensors. See firmware/README.md.
 *
 * What this does:
 *   - Reads a BNO055 9-axis IMU over I2C (NDOF fusion, Euler angles)
 *   - Reads 4 tactile buttons (active-low, INPUT_PULLUP, debounced)
 *   - Optionally reads battery voltage via an ADC divider (OFF by default)
 *   - Sends ONE JSON line per sample, 20x per second, over USB Serial
 *     and, when a central is connected, over BLE UART (Nordic UART UUIDs)
 *   - That JSON is exactly what AirDraw Desktop v2 expects
 *     (airdraw/hardware.py -> simulator.update_from_packet).
 *
 * Libraries (Arduino Library Manager):
 *   - Adafruit Unified Sensor, Adafruit BNO055
 *   - ESP32 BLE Arduino (comes with the ESP32 board package)
 * Safety: single-cell 3.7 V only into a protected TP4056. Never connect
 * raw battery voltage to the ESP32 3.3 V pin. Do not wear while charging.
 * Start on USB power, validate the battery circuit separately.
 */

#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BNO055.h>
#include <utility/imumaths.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// ---------- Pins — MUST match airdraw/hardware.py ----------
#define BNO055_SDA 21
#define BNO055_SCL 22
#define BTN_CLICK 13
#define BTN_MODE 14
#define BTN_NEXT 27
#define BTN_PAUSE 26
#define BAT_ADC 34

// Set to 1 ONLY after the 100k/100k divider from BAT+ to GPIO34 is fitted.
// With 0, batt_mv is omitted and the desktop app shows "not measured"
// instead of a floating ADC reading.
#define ENABLE_BATTERY 0

// ---------- BLE UART (Nordic) ----------
#define BLE_NAME "AirDraw"
#define SERVICE_UUID "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define CHAR_TX_UUID "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"  // glove -> PC
#define CHAR_RX_UUID "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"  // PC -> glove (unused)

Adafruit_BNO055 bno = Adafruit_BNO055(55, 0x28, &Wire);
BLECharacteristic *pTxCharacteristic = nullptr;
bool bleConnected = false;

class ServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer *pServer) override { bleConnected = true; }
  void onDisconnect(BLEServer *pServer) override {
    bleConnected = false;
    BLEDevice::startAdvertising();
  }
};

// Buttons in packet order: Click, Mode, Next, Pause.
const int kButtonPins[4] = {BTN_CLICK, BTN_MODE, BTN_NEXT, BTN_PAUSE};
int buttonState[4] = {0, 0, 0, 0};        // debounced, 1 = pressed
int lastRawState[4] = {1, 1, 1, 1};       // raw pin, active-low so idle = HIGH
unsigned long lastDebounceMs[4] = {0, 0, 0, 0};
const unsigned long kDebounceMs = 30;

int modeIndex = 1;  // Start in Drawing (desktop default). 0=Cursor,1=Drawing,2=Presentation,3=Media,4=Shortcuts
int lastModeButton = 0;

void setup() {
  Serial.begin(115200);
  delay(500);
  Wire.begin(BNO055_SDA, BNO055_SCL);

  for (int i = 0; i < 4; i++) {
    pinMode(kButtonPins[i], INPUT_PULLUP);
  }
#if ENABLE_BATTERY
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);
#endif

  if (!bno.begin()) {
    Serial.println("ERROR: BNO055 not found. Check SDA=21, SCL=22, 3.3V, GND, ADR=GND (0x28).");
    while (1) { delay(1000); }  // Stop here on purpose: a wrong sensor must not send fake data.
  }
  bno.setExtCrystalUse(true);
  delay(1000);

  BLEDevice::init(BLE_NAME);
  BLEServer *pServer = BLEDevice::createServer();
  pServer->setCallbacks(new ServerCallbacks());
  BLEService *pService = pServer->createService(SERVICE_UUID);
  pTxCharacteristic = pService->createCharacteristic(
      CHAR_TX_UUID, BLECharacteristic::PROPERTY_NOTIFY);
  pTxCharacteristic->addDescriptor(new BLE2902());
  pService->createCharacteristic(CHAR_RX_UUID, BLECharacteristic::PROPERTY_WRITE);
  pService->start();
  BLEDevice::startAdvertising();
  Serial.println("AirDraw glove ready. Send rate: 20 Hz. BLE name: AirDraw");
}

void readButtons() {
  unsigned long now = millis();
  for (int i = 0; i < 4; i++) {
    int raw = digitalRead(kButtonPins[i]);  // HIGH = released, LOW = pressed
    if (raw != lastRawState[i]) {
      lastDebounceMs[i] = now;
      lastRawState[i] = raw;
    }
    if ((now - lastDebounceMs[i]) > kDebounceMs) {
      buttonState[i] = (raw == LOW) ? 1 : 0;
    }
  }
  // Mode button: rising edge (press, not hold) cycles the mode once.
  if (buttonState[1] == 1 && lastModeButton == 0) {
    modeIndex = (modeIndex + 1) % 5;
  }
  lastModeButton = buttonState[1];
}

int readBatteryMillivolts() {
#if ENABLE_BATTERY
  long sum = 0;
  for (int i = 0; i < 10; i++) { sum += analogRead(BAT_ADC); delay(1); }
  int adc = sum / 10;  // 0..4095, 0..3.3 V at the pin, divider x2 = battery voltage
  return (int)((adc / 4095.0) * 3300.0 * 2.0);
#else
  return -1;  // Omitted from the packet.
#endif
}

void loop() {
  static unsigned long lastSendMs = 0;
  if (millis() - lastSendMs < 50) {  // 20 Hz, matching the desktop simulator rate
    readButtons();
    return;
  }
  lastSendMs = millis();
  readButtons();

  sensors_event_t orientation, accel, gyro;
  bno.getEvent(&orientation, Adafruit_BNO055::VECTOR_EULER);
  bno.getEvent(&accel, Adafruit_BNO055::VECTOR_ACCELEROMETER);
  bno.getEvent(&gyro, Adafruit_BNO055::VECTOR_GYROSCOPE);
  // BNO055 Euler: x = yaw/heading, y = roll, z = pitch on most breakouts.
  // If your hand feed moves on the wrong axis, swap these two lines and
  // re-test — do not change the desktop app to compensate.
  float yaw = orientation.orientation.x;
  float roll = orientation.orientation.y;
  float pitch = orientation.orientation.z;

  char packet[256];
  int batt = readBatteryMillivolts();
  if (batt >= 0) {
    snprintf(packet, sizeof(packet),
             "{\"roll\": %.2f, \"pitch\": %.2f, \"yaw\": %.2f, "
             "\"ax\": %.3f, \"ay\": %.3f, \"az\": %.3f, "
             "\"gx\": %.2f, \"gy\": %.2f, \"gz\": %.2f, "
             "\"btn\": [%d, %d, %d, %d], \"batt_mv\": %d, \"mode\": %d}",
             roll, pitch, yaw,
             accel.acceleration.x, accel.acceleration.y, accel.acceleration.z,
             gyro.gyro.x, gyro.gyro.y, gyro.gyro.z,
             buttonState[0], buttonState[1], buttonState[2], buttonState[3],
             batt, modeIndex);
  } else {
    snprintf(packet, sizeof(packet),
             "{\"roll\": %.2f, \"pitch\": %.2f, \"yaw\": %.2f, "
             "\"ax\": %.3f, \"ay\": %.3f, \"az\": %.3f, "
             "\"gx\": %.2f, \"gy\": %.2f, \"gz\": %.2f, "
             "\"btn\": [%d, %d, %d, %d], \"mode\": %d}",
             roll, pitch, yaw,
             accel.acceleration.x, accel.acceleration.y, accel.acceleration.z,
             gyro.gyro.x, gyro.gyro.y, gyro.gyro.z,
             buttonState[0], buttonState[1], buttonState[2], buttonState[3],
             modeIndex);
  }

  Serial.println(packet);  // USB Serial test path — always on.
  if (bleConnected && pTxCharacteristic) {
    pTxCharacteristic->setValue((uint8_t *)packet, strlen(packet));
    pTxCharacteristic->notify();
    // Note: notify sends the packet without a trailing newline. The
    // desktop BLE receiver buffers bytes and splits on newlines, and
    // also accepts a packet that arrives as one complete notification.
  }
}
