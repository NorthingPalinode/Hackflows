#include <Wire.h>

// 当前台架：UNO + PCA9685 + 四只SG90，接CH0～CH3。
// UNO A4=SDA、A5=SCL；舵机使用独立5V电源，所有GND共地。
constexpr uint8_t PCA_ADDRESS = 0x40;
constexpr uint8_t SERVO_COUNT = 4;

// 每路都可单独校准。当前1000→2000µs只是首轮90°动作假设，需空载实测。
// 机械起点：舵机线朝上、机身竖直时，舵盘短臂水平向右；断电后按此方向装舵盘。
// 若某路安装方向相反，可交换该路的起始与目标脉宽，但必须先确认不会撞限位。
constexpr uint16_t START_PULSE_US[SERVO_COUNT] = {1000, 1000, 1000, 1000};
constexpr uint16_t TARGET_PULSE_US[SERVO_COUNT] = {2000, 2000, 2000, 2000};
constexpr uint16_t MOVE_TIME_MS = 700;
constexpr uint16_t HOLD_TIME_MS = 2000;

constexpr uint8_t REG_MODE1 = 0x00;
constexpr uint8_t REG_MODE2 = 0x04;
constexpr uint8_t REG_LED0_ON_L = 0x06;
constexpr uint8_t REG_PRESCALE = 0xFE;

bool writeRegister(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(PCA_ADDRESS);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool writePwm(uint8_t channel, uint16_t on, uint16_t off) {
  Wire.beginTransmission(PCA_ADDRESS);
  Wire.write(REG_LED0_ON_L + 4 * channel);
  Wire.write(on & 0xFF);
  Wire.write(on >> 8);
  Wire.write(off & 0xFF);
  Wire.write(off >> 8);
  return Wire.endTransmission() == 0;
}

bool setPulseUs(uint8_t channel, uint16_t pulseUs) {
  // 50Hz周期为20000µs；按12位、4096计数换算脉宽。
  uint16_t ticks = ((uint32_t)pulseUs * 4096UL + 10000UL) / 20000UL;
  return writePwm(channel, 0, ticks);
}

bool setChannelOff(uint8_t channel) {
  // OFF_H的bit4为全关，不依赖OE引脚。
  return writePwm(channel, 0, 4096);
}

bool initialisePca9685() {
  Wire.beginTransmission(PCA_ADDRESS);
  if (Wire.endTransmission() != 0) return false;

  // 休眠后设置约50Hz预分频，再启用自动递增和重启。
  if (!writeRegister(REG_MODE1, 0x10)) return false;
  if (!writeRegister(REG_PRESCALE, 121)) return false;
  if (!writeRegister(REG_MODE1, 0x00)) return false;
  delay(5);
  if (!writeRegister(REG_MODE1, 0xA0)) return false;
  if (!writeRegister(REG_MODE2, 0x04)) return false;

  for (uint8_t channel = 0; channel < SERVO_COUNT; ++channel) {
    if (!setChannelOff(channel)) return false;
  }
  return true;
}

void offAll() {
  for (uint8_t channel = 0; channel < SERVO_COUNT; ++channel) {
    setChannelOff(channel);
  }
  Serial.println(F("OK pwm off all"));
}

void runServo90(uint8_t channel) {
  Serial.print(F("CH"));
  Serial.print(channel);
  Serial.println(F(" move 90deg"));

  if (!setPulseUs(channel, TARGET_PULSE_US[channel])) {
    Serial.println(F("ERR target PWM write failed"));
    return;
  }
  delay(MOVE_TIME_MS);
  delay(HOLD_TIME_MS);

  if (!setPulseUs(channel, START_PULSE_US[channel])) {
    Serial.println(F("ERR return PWM write failed"));
    return;
  }
  delay(MOVE_TIME_MS);
  Serial.print(F("CH"));
  Serial.print(channel);
  Serial.println(F(" returned to start"));
}

void printHelp() {
  Serial.println(F("Commands (send with newline):"));
  Serial.println(F("  1     only CH0 moves 90deg and returns"));
  Serial.println(F("  2     only CH1 moves 90deg and returns"));
  Serial.println(F("  3     only CH2 moves 90deg and returns"));
  Serial.println(F("  4     only CH3 moves 90deg and returns"));
  Serial.println(F("  off   disable all PWM outputs"));
  Serial.println(F("  help  show commands"));
}

void handleCommand(char *line) {
  char *command = strtok(line, " \t");
  if (command == nullptr) return;
  for (char *p = command; *p != '\0'; ++p) {
    if (*p >= 'A' && *p <= 'Z') *p += 'a' - 'A';
  }

  if (strtok(nullptr, " \t") != nullptr) {
    Serial.println(F("ERR send one command only"));
    return;
  }

  if (strlen(command) == 1 && command[0] >= '1' && command[0] <= '4') {
    runServo90(command[0] - '1');
    return;
  }
  if (strcmp(command, "off") == 0) {
    offAll();
    return;
  }
  if (strcmp(command, "help") == 0) {
    printHelp();
    return;
  }

  Serial.println(F("ERR unknown command; use 1, 2, 3, 4, off or help"));
}

void pollSerial() {
  static char line[48];
  static uint8_t length = 0;
  static bool discarding = false;

  while (Serial.available() > 0) {
    char incoming = Serial.read();
    if (incoming == '\r') continue;

    if (incoming == '\n') {
      if (!discarding && length > 0) {
        line[length] = '\0';
        handleCommand(line);
      }
      length = 0;
      discarding = false;
      continue;
    }

    if (discarding) continue;
    if (length < sizeof(line) - 1) {
      line[length++] = incoming;
    } else {
      discarding = true;
      length = 0;
      Serial.println(F("ERR command too long"));
    }
  }
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  Wire.setClock(100000);
  delay(100);

  Serial.println(F("KoumenYouLi UNO + PCA9685, four independent 90deg actions"));
  if (!initialisePca9685()) {
    Serial.println(F("PCA9685 init failed; check address, SDA=A4, SCL=A5 and GND"));
    while (true) delay(1000);
  }

  Serial.println(F("PCA9685 ready at 0x40; PWM outputs are OFF"));
  printHelp();
}

void loop() {
  pollSerial();
}
