"""The seeded demo world: CBU Robotics' Arsenal sensor co-processor (Arsenal V2, the Ars2 firmware) and ARC
(the ESP-IDF rewrite for Arsenal 3). Documents summarise the real code; files are copied from the repositories
and from benjaminelmore.dev. The L0-L3 clearance labels and who-can-see-what are invented for the demo.

Sources:
  ARS  github.com/Benjamin-Elmore/Ars2Fork (fork of github.com/AndrewWillis7/Ars2), commit 2387361
  ARC  github.com/Benjamin-Elmore/ARC, commit 9e892c8
  Photos and ARC_Architecture.pdf: benjaminelmore.dev
"""

from pathlib import Path

from core.models import Clearance, DocStatus, DocType, Role, Team

FILES_DIR = Path(__file__).resolve().parent / "demo_files"

SW, EE, ME = Team.Discipline.SOFTWARE, Team.Discipline.ELECTRICAL, Team.Discipline.MECHANICAL

# username: (password, role, clearance, projects read into, teams as "CODE-DISCIPLINE")
USERS = {
    "officer": ("Demo-Officer-1", Role.SECURITY_OFFICER, Clearance.L2, [], []),
    # The private officer: not a shared test login, so it alone sees Stats and the audit log. Own password live.
    "chief": ("Demo-Chief-1", Role.SECURITY_OFFICER, Clearance.L3, [], []),
    "lead_ars": ("Demo-Lead-1", Role.LEAD, Clearance.L3, ["ARS"], []),
    "lead_arc": ("Demo-Lead-2", Role.LEAD, Clearance.L3, ["ARC"], []),
    "lead_all": ("Demo-Lead-3", Role.LEAD, Clearance.L3, ["ARS", "ARC"], []),
    "eng_sw": ("Demo-Eng-2", Role.ENGINEER, Clearance.L2, ["ARS"], ["ARS-SW", "ARC-SW"]),
    "eng_ee": ("Demo-Eng-1", Role.ENGINEER, Clearance.L1, ["ARS", "ARC"], ["ARS-EE", "ARC-EE"]),
    "newhire": ("Demo-New-0", Role.ENGINEER, Clearance.L0, [], []),
}

# Demo passwords work locally and on the live site, except chief's on the live site (it uses CHIEF_PASSWORD).
DEMO_PASSWORDS = {password for password, *_ in USERS.values()}

# (user, project, requested by): open requests for the Security Officer to act on.
PENDING_READ_INS = [("eng_sw", "ARC", "lead_arc"), ("newhire", "ARS", "lead_ars")]

# code: (name, description, {section: granted disciplines})
PROJECTS = {
    "ARS": (
        "Arsenal V2",
        "Ars2: sensor co-processor firmware for the CBU Robotics VEX U robots. Seeed XIAO ESP32-S3, Arduino "
        "framework, TCA9548A I2C mux, color and optical-odometry sensors, RS485 telemetry to the V5 Brain.",
        {"Firmware": [SW], "Sensors & Wiring": [EE], "Mechanical": [ME], "Integration": [SW, EE, ME]},
    ),
    "ARC": (
        "ARC",
        "Embedded software for ARC, the Arsenal 3 board: a custom ESP32-S3 board running ESP-IDF in C++, with "
        "a binary RS485 packet protocol, an I2CBus with two muxes, and TMP117 temperature sensors.",
        {"Firmware": [SW], "Board & Bench": [EE], "Mounting": [ME], "Integration": [SW, EE, ME]},
    ),
}

L0, L1, L2, L3 = Clearance.L0, Clearance.L1, Clearance.L2, Clearance.L3
SPEC, ICD, TR, DR = DocType.SPEC, DocType.ICD, DocType.TEST_REPORT, DocType.DESIGN_REVIEW
DRAFT, REVIEW, RELEASED = DocStatus.DRAFT, DocStatus.REVIEW, DocStatus.RELEASED

ARS_SRC = "Source: `Ars2Fork` (fork of `AndrewWillis7/Ars2`), commit `2387361`."
ARC_SRC = "Source: `Benjamin-Elmore/ARC`, commit `9e892c8`."

# (project, section, title, type, classification, status, author, [(heading, markdown)], [files])
# Files are paths under demo_files/. Earlier revisions hold the first sections only, so History shows growth.
DOCUMENTS = [
    # ---------------- ARS Arsenal V2 ----------------
    ("ARS", "Firmware", "Sensor Framework Overview", SPEC, L1, RELEASED, "eng_sw", [
        ("Purpose", "Ars2 is a modular sensor framework for real-time robotics on the ESP32-S3. Every sensor is a "
         "`SensorBase` subclass with a name, a TCA9548A mux channel, a blocking `readRaw()` and its own FreeRTOS "
         f"task. {ARS_SRC}"),
        ("Core rules", "- All I2C access goes through `I2CUtils` and is mutex-protected\n"
         "- `readRaw()` only runs while the sensor's mux channel is selected\n"
         "- The `Scheduler` sets each sensor's interval from mutex pressure\n"
         "- Sensors send a periodic heartbeat (every 5000 ms in `main.cpp`)"),
        ("Start-up", "`bringUpCore()` opens serial at the configured baud rate, brings up I2C and RS485, then "
         "registers the color and optical sensors before the telemetry transceiver starts."),
    ], ["ars/README.txt", "ars/main.cpp", "ars/sensor_base.h"]),
    ("ARS", "Firmware", "Scheduler and Mutex Pressure Review", DR, L2, REVIEW, "eng_sw", [
        ("Question", f"Does the per-sensor interval back off fast enough when the I2C mutex is contended? {ARS_SRC}"),
        ("Design", "`SensorBase` starts every task at a 50 ms interval and registers with "
         "`Scheduler::instance()`. The scheduler is a friend class so it can retune `_taskIntervalMs` per sensor."),
        ("Review notes", "- Interval floor and ceiling should be documented next to the defaults\n"
         "- Heartbeat timing is fixed in `main.cpp`; consider moving it into the scheduler"),
    ], ["ars/scheduler.h"]),
    ("ARS", "Firmware", "I2C Bus Recovery Spec", SPEC, L3, DRAFT, "lead_ars", [
        ("Requirement", "A stuck I2C bus must recover without a power cycle. Ars2 lists automatic bus recovery "
         f"as a framework feature so a single bad read can't lock every sensor. {ARS_SRC}"),
        ("Current code", "`I2CUtils` owns mux selection behind one global `I2C_Mutex` and counts locks, unlocks "
         "and wait time. Recovery itself is still a `TODO` at the end of `I2CUtils.cpp`."),
        ("Open items", "- Implement recovery inside the mutex so no task touches the bus mid-recovery\n"
         "- Count recoveries in telemetry and decide when repeats mark a sensor offline"),
    ], ["ars/I2CUtils.h", "ars/I2CUtils.cpp"]),
    ("ARS", "Sensors & Wiring", "Hardware Config Pipeline Spec", SPEC, L1, RELEASED, "eng_ee", [
        ("Pipeline", "Pins and constants live in `lib/hardware_cf.json`. A PlatformIO pre-build script, "
         "`scripts/gen_hw_config.py`, turns it into `include/hw_config.h` (marked AUTO-GENERATED, do not edit). "
         f"{ARS_SRC}"),
        ("Current map", "| Signal | Value |\n|---|---|\n| I2C SDA / SCL | GPIO 5 / 6 |\n| Mux address | 0x70 |\n"
         "| Color sensors | mux 1, 2 |\n| Optical sensors | mux 3, 4 |\n| Encoders | 7, 8, 44 |\n"
         "| RS485 EN / RX / TX | 4 / 3 / 2 |\n| Baud | 115200 |"),
        ("Rule", "Change the JSON, never the header: the next build overwrites `hw_config.h`."),
    ], ["ars/hardware_cf.json", "ars/gen_hw_config.py", "ars/hw_config.h", "ars/platformio.ini"]),
    ("ARS", "Sensors & Wiring", "Mux Channel Bench Test Report", TR, L2, RELEASED, "lead_ars", [
        ("Setup", "Seeed XIAO ESP32-S3 with the TCA9548A at 0x70, one sensor per channel as mapped in "
         f"`hw_config.h`. {ARS_SRC}"),
        ("What to check", "- Each channel answers only while selected\n- Two sensor tasks never hold the bus at "
         "once\n- `ScanI2C` debugging output (fixed in the January 29 commit) lists the expected devices"),
        ("Result", "No bench log is kept in the repository. Firmware history marks the build competition-ready "
         "on December 9, 2025 and again January 15, 2026."),
    ], []),
    ("ARS", "Sensors & Wiring", "Sensor Power Budget Review", DR, L3, REVIEW, "lead_ars", [
        ("Scope", "Two color sensors (Adafruit TCS34725), two SparkFun OTOS optical sensors and three encoders "
         f"hang off the XIAO ESP32-S3. {ARS_SRC}"),
        ("Notes", "- Color sensor gain was adjusted on April 18, 2026\n- Open: measure worst-case current with both "
         "color sensor LEDs on"),
    ], ["ars/color_sensor.h"]),
    ("ARS", "Mechanical", "Tracking Wheel Calibration Report", TR, L1, RELEASED, "lead_ars", [
        ("Constants", f"Physical constants from `hardware_cf.json`. {ARS_SRC}\n\n| Constant | Value |\n|---|---|\n"
         "| Wheel to center | 3.056 in |\n| Horizontal wheel to center | 0.832 in |\n| Ticks per inch | "
         "162.9746617 |"),
        ("Re-measuring", "Push the robot a measured distance and divide encoder ticks by inches; update "
         "`t_p_in` in the JSON, never the generated header."),
    ], []),
    ("ARS", "Mechanical", "Optical Odometry Offsets Spec", SPEC, L2, DRAFT, "lead_ars", [
        ("Offsets", f"Mounting offsets for the two OTOS sensors, from robot center. {ARS_SRC}\n\n"
         "| Sensor | X (in) | Y (in) | Heading |\n|---|---|---|---|\n| OP1 | 3.875 | 4.955 | 0° |\n"
         "| OP2 | -3.875 | 4.955 | 180° |"),
        ("Rule", "OP2 is mirrored and faces backwards, so its heading offset is 180°. Offsets were added for OTOS "
         "on December 9, 2025."),
    ], ["ars/optical_sensor.h"]),
    ("ARS", "Mechanical", "Worlds Robot Build Review", DR, L0, RELEASED, "lead_ars", [
        ("Summary", "CBU Robotics at VEX Worlds with the two competition robots, Chet and Turbo."),
        ("Gallery", "Team photo and club photo are attached under Files."),
    ], ["photos/cbu-team.jpg", "photos/cbu-club-2026.jpg"]),
    ("ARS", "Integration", "Arsenal Public Overview", SPEC, L0, RELEASED, "lead_ars", [
        ("What it is", "Arsenal is the sensor co-processor on the CBU Robotics VEX U robots. It reads color, "
         "optical-odometry and encoder sensors and streams them to the V5 Brain over RS485."),
        ("Versions", "| Version | Code | Firmware |\n|---|---|---|\n| Arsenal V2 | ARS | Ars2, Arduino framework "
         "on ESP32-S3 |\n| Arsenal 3 | ARC | ESP-IDF rewrite on a custom ESP32-S3 board |"),
    ], ["photos/cbu-team.jpg"]),
    ("ARS", "Integration", "RS485 Telemetry ICD", ICD, L2, RELEASED, "eng_sw", [
        ("Link", f"Half-duplex RS485, 115200 baud, driver enable on GPIO 4. {ARS_SRC}"),
        ("Packets", "Each sensor posts a `TelemetryPacket` (name, three int32 values, millisecond timestamp) to "
         "the `TelemetryBus`. `TelemetrySnapshot` keeps the newest packet per sensor (up to 16) and can send all "
         "of them or one by name, e.g. `DATA(Color1)`."),
        ("Locking", "`RS485comm::Scoped485` holds the bus mutex for a whole send; lock and wait counts are kept "
         "for `printStats()`."),
    ], ["ars/RS485comm.h", "ars/RS485comm.cpp", "ars/TelemetryPacket.h", "ars/TelemetrySnapshot.h"]),
    ("ARS", "Integration", "V5 Brain Integration ICD", ICD, L1, REVIEW, "eng_ee", [
        ("Interface", f"Arsenal talks to the V5 Brain over its RS485 smart port. {ARS_SRC}"),
        ("History", "RX/TX swap fixed February 11, 2026; comms integration on V5 February 18; name-driven "
         "sensors (no tags) February 21."),
    ], []),
    # ---------------- ARC ----------------
    ("ARC", "Firmware", "RS485 Packet Parser Spec", SPEC, L2, RELEASED, "lead_arc", [
        ("Frame", f"Binary frames on UART1 at 115200 baud. {ARC_SRC}\n\n| Bytes | Field |\n|---|---|\n"
         "| 0 | Header (packet type) |\n| 1-2 | Length |\n| 3-6 | Time since last receive (us) |\n"
         "| 7-10 | Time sent (us) |\n| 11-18 | Sensor IDs |\n| 19+ | Sensor data |\n"
         "| end | Checksum, then `DEADBEEF` escape sequence |"),
        ("Headers", "| Type | Binary |\n|---|---|\n| Read | 100000 |\n| Reset start | 111111 |\n"
         "| Reset continue | 111110 |\n| Reset end | 101010 |\n| Reboot | 010101 |\n| Failure | 000000 |"),
        ("Parser", "A state machine: `WAITING_FOR_HEADER`, `LENGTH`, `BODY`, `CHECKSUM`, then two escape-sequence "
         "states. Lengths outside 16-113 bytes are rejected."),
    ], ["arc/RS485Utils.h", "arc/RS485CommParser.h", "arc/RS485PacketComp.h"]),
    ("ARC", "Firmware", "Packet Parser Test Cases Report", TR, L1, RELEASED, "lead_arc", [
        ("Scope", f"ARC test cases were added October 17, 2026. {ARC_SRC}"),
        ("Results", "- Comm protocol worked over RS485 for multiple packet formats (October 28)\n"
         "- Failure packets built for every packet type (November 12)"),
    ], []),
    ("ARC", "Firmware", "Sensor Reboot Flow Review", DR, L3, DRAFT, "lead_arc", [
        ("Flow", f"A Reboot header from the V5 restarts sensors; reset start/continue/end packets resend offsets. "
         f"{ARC_SRC}"),
        ("Status", "Reboot from the comm protocol completed November 6, 2026."),
    ], ["arc/SensorOffsetConfig.h"]),
    ("ARC", "Board & Bench", "I2CBus and Mux Driver Spec", SPEC, L2, REVIEW, "lead_arc", [
        ("Bus", "ESP-IDF `i2c_master` bus with device handles. `I2CBus` owns the bus, a `SensorRegistry`, and "
         f"mux channel selection; muxes sit at 0x70 and 0x71. {ARC_SRC}"),
        ("Locking", "`LockGuard` takes the FreeRTOS mutex in its constructor and gives it back in its destructor, "
         "only if that instance took it. It cannot be copied."),
        ("Status", "I2CBus tested with correct readings from the built-in temperature sensors (November 9, 2026)."),
    ], ["arc/I2CBus.h", "arc/LockGuard.h", "photos/arc-lockguard-code.jpg"]),
    ("ARC", "Board & Bench", "Three-Temperature Bus Test Report", TR, L3, RELEASED, "lead_arc", [
        ("Setup", "ARC board on the bench, RS485 to a V5 Brain (CBU 3) running V5PacketSender on port 21 at "
         f"115200 baud. Three TMP117 sensors at 0x48: IDs 2, 3, 4 on mux channels 3, 4 and 11. {ARC_SRC}"),
        ("Results", "| Capture | temp1 | temp2 | temp3 | Bad packets |\n|---|---|---|---|---|\n"
         "| 1 | 27.3984 °C | 28.0234 °C | 26.2969 °C | 0 |\n| 2 | 27.5000 °C | 28.0781 °C | 26.3750 °C | 0 |\n\n"
         "Turnaround 17 us in both captures; markers and checksum OK. Raw values times 0.0078125 °C give the "
         "readings exactly."),
        ("Data", "Readings are transcribed from the two screen photos into the attached CSV."),
    ], ["photos/arc-rs485-bench.jpg", "photos/arc-rs485-v5-screen.jpg", "arc/three-temperature-bus-test.csv"]),
    ("ARC", "Board & Bench", "UART Pinout Review", DR, L1, DRAFT, "eng_ee", [
        ("Pins", f"UART1 to IC10 (ST3485EBDR), Brain connector J2. {ARC_SRC}\n\n| Signal | GPIO | IC10 pin |\n"
         "|---|---|---|\n| TX (DI) | 17 | 4 |\n| RX (RO) | 18 | 1 |\n| RTS (/RE, DE) | 14 | 2, 3 |"),
        ("Note", "Pinout needed validation before RS485Comm could be trusted on hardware (November 9 commit)."),
    ], []),
    ("ARC", "Mounting", "Temperature Sensor Placement Spec", SPEC, L1, RELEASED, "lead_arc", [
        ("Placement", f"Three TMP117s, one per mux channel, from `main.cpp`. {ARC_SRC}\n\n| Name | ID | Mux |\n"
         "|---|---|---|\n| temp1 | 2 | 0x70 ch 3 |\n| temp2 | 3 | 0x70 ch 4 |\n| temp3 | 4 | 0x71 ch 3 (11) |"),
    ], ["arc/main.cpp"]),
    ("ARC", "Mounting", "SD Logging Wiring Notes", TR, L2, RELEASED, "lead_arc", [
        ("State", "SD logging is compiled out until the board's SD wiring is verified: enable it with "
         f"`-DARC_ENABLE_SD_LOGGING` and the four `ARC_SD_*_GPIO` pins in `platformio.ini`. {ARC_SRC}"),
    ], ["arc/SdLogger.h", "arc/platformio.ini"]),
    ("ARC", "Mounting", "Optical Sensor Preconfig Review", DR, L2, REVIEW, "lead_arc", [
        ("Topic", f"`OpticalPreconfig` holds helpers for the SparkFun OTOS at I2C 0x17. {ARC_SRC}\n\n"
         "| Register | Contents |\n|---|---|\n| 0x10 | Offsets X, Y, H (6 bytes) |\n| 0x20 | Position |\n"
         "| 0x26 | Velocity |\n| 0x2C | Acceleration |"),
    ], ["arc/OpticalPreconfig.h", "photos/arc-sensor-example-code.jpg"]),
    ("ARC", "Integration", "ARC Public Overview", SPEC, L0, RELEASED, "lead_arc", [
        ("What it is", "ARC is the embedded software for Arsenal 3: a custom ESP32-S3 board running ESP-IDF in "
         "C++. It reads I2C sensors through two muxes and answers the V5 Brain over a binary RS485 protocol."),
        ("Architecture", "The system architecture PDF and the software diagram are attached under Files."),
    ], ["arc/ARC_Architecture.pdf", "arc/ARC-Software-Architecture.png"]),
    ("ARC", "Integration", "ARC to V5 Brain RS485 ICD", ICD, L2, RELEASED, "lead_arc", [
        ("Link", f"UART1, 115200 baud, 8N1, no flow control; RS485 driver enable on GPIO 14. {ARC_SRC}"),
        ("Exchange", "The V5 sends a Read packet; ARC replies with time since last receive, time sent, eight "
         "bytes of sensor IDs, the sensor data, a checksum and the `DEADBEEF` marker."),
    ], ["arc/ARC-Software-Architecture.puml"]),
    ("ARC", "Integration", "Sensor Offset Packet ICD", ICD, L3, REVIEW, "lead_arc", [
        ("Offsets", "The first packet from the V5 can set sensor offsets (October 19, 2026). Offsets are always "
         f"appendable: up to three Vec3 offsets per sensor, written in custom register formats. {ARC_SRC}"),
    ], ["arc/SensorUtils.h"]),
    # ---------------- Added: one more document per level for each project, each quoting real code ----------------
    ("ARS", "Integration", "Building and Flashing Ars2", SPEC, L0, RELEASED, "lead_ars", [
        ("Purpose", "How to build Ars2 and flash a Seeed XIAO ESP32-S3 with PlatformIO. Anyone on the team can "
         f"follow it; nothing here is restricted. {ARS_SRC}"),
        ("Build environment", "The only environment is `tasks_prod`. The pre-build script regenerates "
         "`hw_config.h` from the JSON pin map on every build:\n\n"
         "```ini\n[env:tasks_prod]\nplatform = espressif32@6.9.0\nboard = seeed_xiao_esp32s3\nframework = arduino\n"
         "monitor_speed = 9600\nupload_protocol = esptool\nupload_speed = 115200\nextra_scripts = \n"
         "\tpre:scripts/gen_hw_config.py\n```"),
        ("Libraries", "```ini\nlib_deps =   \n\tadafruit/Adafruit TCS34725@^1.4.4\n"
         "\tsparkfun/SparkFun Qwiic OTOS Arduino Library@^1.1.0\n```\n\n"
         "Run `pio run -t upload`, then `pio device monitor` at 9600 baud."),
    ], ["ars/platformio.ini"]),
    ("ARS", "Firmware", "Color Sensor Driver Notes", SPEC, L1, RELEASED, "eng_sw", [
        ("Driver", "`ColorSensor` wraps the Adafruit TCS34725 at 2.4 ms integration and 60x gain. Setup "
         f"selects the sensor's mux channel under the I2C lock before talking to it. {ARS_SRC}"),
        ("Setup", "```cpp\nvoid setup() override {\n    I2CUtils::i2cLock();\n"
         "    bool muxOK = I2CUtils::selectChannel(_muxChannel);\n    I2CUtils::i2cUnlock();\n\n"
         "    if (!muxOK) {\n        Serial.printf(\"[%s] MUX select failed\\n\", _name);\n        return;\n    }\n"
         "```"),
        ("Publishing a reading", "Each read packs red, green and blue into a `TelemetryPacket` and publishes it "
         "to the bus:\n\n```cpp\ntcs.getRawData(&red, &green, &blue, &clear);\n\nTelemetryPacket p{};\n"
         "p.name = _name;\np.a = red;\np.b = green;\np.c = blue;\np.ms = millis();\nTelemetryBus::publish(p);\n```\n\n"
         "Note: the lock and channel select inside `readRaw()` are commented out in this commit."),
    ], ["ars/color_sensor.h"]),
    ("ARS", "Firmware", "RS485 Transceiver Driver Spec", SPEC, L2, REVIEW, "eng_sw", [
        ("Scope", "`RS485comm` owns the half-duplex RS485 link to the V5 Brain: the driver-enable pin, one "
         f"mutex for the port, and counters for locks, waits, bytes and packets. {ARS_SRC}"),
        ("Direction control", "```cpp\nvoid enableTX() {\n    // DE/RE high → transmit mode\n"
         "    digitalWrite(enablePin, HIGH);\n}\n\nvoid enableRX() {\n    // DE/RE low → receive mode\n"
         "    digitalWrite(enablePin, LOW);\n}\n```"),
        ("Review notes", "- `begin()` prints a leftover `Ping` before setting the pin mode; remove it\n"
         "- The port idles in receive mode, so every send must switch back to RX when it finishes"),
    ], ["ars/RS485comm.cpp", "ars/RS485comm.h"]),
    ("ARS", "Integration", "Telemetry Snapshot Cache Review", DR, L3, DRAFT, "lead_ars", [
        ("Question", "What happens when more than 16 sensors publish? The snapshot keeps the newest packet per "
         f"sensor name for the V5 to request. {ARS_SRC}"),
        ("Current behaviour", "```cpp\n// 2) Otherwise add new entry (if space)\nif (_count < MAX_SENSORS) {\n"
         "    _entries[_count].pkt = p;\n    _entries[_count].valid = true;\n    _count++;\n}\n\n"
         "//TODO: 3) If full, you can either drop or overwrite (currently drop).\n```"),
        ("Decision needed", "- Dropping silently hides a 17th sensor; log it or raise `MAX_SENSORS`\n"
         "- `ingestFromBus()` drains at most 32 packets per call; confirm that keeps up at the 50 ms interval"),
    ], ["ars/TelemetrySnapshot.h"]),
    ("ARC", "Integration", "Building and Flashing ARC", SPEC, L0, RELEASED, "lead_arc", [
        ("Purpose", f"How to build ARC (ESP-IDF, C++20) for the Arsenal 3 board with PlatformIO. {ARC_SRC}"),
        ("Build environment", "```ini\n[env:seeed_xiao_esp32s3]\nplatform = espressif32\n"
         "board = seeed_xiao_esp32s3\nframework = espidf\nmonitor_speed = 115200\nmonitor_dtr = 0\n"
         "monitor_rts = 0\nbuild_flags =\n    -std=gnu++20\n```"),
        ("SD logging", "SD logging is off by default. Turn it on only after the wiring is checked, by adding "
         "`-DARC_ENABLE_SD_LOGGING` and the four `ARC_SD_*_GPIO` pins to `build_flags`."),
    ], ["arc/platformio.ini"]),
    ("ARC", "Firmware", "LockGuard Usage Guide", SPEC, L1, RELEASED, "eng_sw", [
        ("Why", "Every shared bus in ARC is guarded by a FreeRTOS mutex. `LockGuard` takes it in its "
         f"constructor and gives it back in its destructor, so an early return can't leave the bus locked. {ARC_SRC}"),
        ("The class", "```cpp\nexplicit LockGuard(SemaphoreHandle_t& mutex): _mutexReference(mutex) {\n"
         "    if (this->_mutexReference != nullptr && "
         "xSemaphoreTake(this->_mutexReference, portMAX_DELAY) != pdFALSE) {\n"
         "        // This specific instance locked the mutex, and so this sensor has the actual access to the mutex\n"
         "        this->_isLockedByLockGuard = true;\n    }\n}\n\n~LockGuard() noexcept {\n"
         "    if (this->_isLockedByLockGuard) {\n        xSemaphoreGive(this->_mutexReference);\n    }\n}\n```"),
        ("Rules", "- Declare it at the top of the block that touches the bus\n"
         "- It can't be copied (copy constructor and assignment are deleted)\n"
         "- Check `isMutexLocked()` before using the bus if the mutex might be null"),
    ], ["arc/LockGuard.h"]),
    ("ARC", "Firmware", "Sensor Status Codes Spec", SPEC, L2, RELEASED, "eng_sw", [
        ("Purpose", "Every sensor call in ARC returns a `sensor_status_t`. The same codes go into logs (as "
         f"short strings) and into replies to the V5. {ARC_SRC}"),
        ("Codes", "```cpp\ntypedef enum {\n    SENSOR_OK = 0,            // Operation completed successfully.\n"
         "    SENSOR_ERR_NOT_READY,     // No usable reading/state exists yet.\n"
         "    SENSOR_ERR_IO,            // Hardware or bus transaction failed.\n"
         "    SENSOR_ERR_TIMEOUT,       // Operation exceeded its allowed time.\n"
         "    SENSOR_ERR_RANGE,         // Reading fell outside configured bounds.\n"
         "    SENSOR_ERR_NO_READER,     // update() has no hardware reader callback.\n"
         "    SENSOR_ERR_DISABLED,      // Operation refused because sensor is disabled.\n"
         "    SENSOR_ERR_FAULT,         // Sensor is latched in its fault state.\n```\n\n"
         "The full list (13 codes) is in the attached header."),
        ("Logging", "`sensor_status_str()` maps each code to a short name such as `io` or `timeout` for "
         "`ESP_LOGE` lines."),
    ], ["arc/SensorUtils.h"]),
    ("ARC", "Firmware", "Start-up Sequence Review", DR, L3, REVIEW, "lead_arc", [
        ("Question", "Is it safe for `app_main()` to skip a sensor whose setup fails and still start RS485? "
         f"{ARC_SRC}"),
        ("Current code", "```cpp\nfor (auto* sensor : {&temp1, &temp2, &temp3}) {\n"
         "    const auto status = sensor->setup();\n    if (status != SensorUtils::SENSOR_OK) {\n"
         "        ESP_LOGE(TAG, \"%s setup failed: %s\", sensor->getName().data(),\n"
         "                 SensorUtils::sensor_status_str(status));\n        continue;\n    }\n"
         "    ESP_LOGI(TAG, \"%s registered as RS485 sensor ID %u\", sensor->getName().data(),\n"
         "             static_cast<unsigned>(sensor->getID()));\n}\n\n"
         "ESP_ERROR_CHECK(RS485ARSENAL::startRS485ARSENAL());\n```"),
        ("Review notes", "- A skipped sensor should still answer the V5 with an error code, not silence\n"
         "- temp3 is on the second mux (0x71, channel 3, logical 11); confirm that numbering in the ICD"),
    ], ["arc/main.cpp"]),
    # ---------------- Added: a second set, one per level per project, in the sections the first set skipped -------
    ("ARS", "Mechanical", "Optical Sensor Mounting Positions", SPEC, L0, RELEASED, "lead_ars", [
        ("Purpose", "Where the two optical-odometry (OTOS) sensors sit on the robot, measured from the tracking "
         f"centre in inches, with heading in degrees. {ARS_SRC}"),
        ("Offsets", "From the pin map `hardware_cf.json`:\n\n"
         "```json\n\"s_op\": {\n    \"opc1\": 3,\n    \"opc2\": 4,\n\n"
         "    \"op1_off_x\": 3.875,\n    \"op1_off_y\": 4.955,\n    \"op1_off_h\": 0,\n\n"
         "    \"op2_off_x\": -3.875,\n    \"op2_off_y\": 4.955,\n    \"op2_off_h\": 180\n},\n```"),
        ("Reading it", "The sensors are mirrored left and right of centre, 4.955 in forward, and the second one "
         "faces backwards (180°). `opc1` and `opc2` are their mux channels."),
    ], ["ars/hardware_cf.json"]),
    ("ARS", "Integration", "Telemetry Packet Format", ICD, L1, RELEASED, "eng_sw", [
        ("Packet", "Every sensor reading travels as one `TelemetryPacket`: the sensor's name, three signed "
         f"values and a millisecond timestamp. {ARS_SRC}\n\n```cpp\nstruct TelemetryPacket\n{{\n"
         "    const char* name;   // sensor instance name from INIT, e.g. \"CS1\"\n    int32_t a;\n    int32_t b;\n"
         "    int32_t c;\n    uint32_t ms;        // timestamp\n}};\n```"),
        ("Field meaning", "| Sensor | a | b | c |\n|---|---|---|---|\n| Color | red | green | blue |\n"
         "| Optical | x × 100 | y × 100 | heading |"),
    ], ["ars/TelemetryPacket.h"]),
    ("ARS", "Mechanical", "Optical Sensor Setup Procedure", SPEC, L2, REVIEW, "lead_ars", [
        ("Order", "At start-up each OTOS gets its mounting offset, then calibrates its IMU, then zeroes "
         f"tracking. The robot must be still while this runs. {ARS_SRC}"),
        ("Code", "```cpp\noffset.x = off_x;\noffset.y = off_y;\noffset.h = off_h;\n\notos.setOffset(offset);\n"
         "otos.calibrateImu();\notos.resetTracking();\n\ninitialized = true;\nI2CUtils::i2cUnlock();\n```"),
        ("Review notes", "- Setup holds the I2C lock for the whole calibration, so other sensors wait\n"
         "- Positions are sent as `x * 100` and `y * 100`; the V5 side must divide back"),
    ], ["ars/optical_sensor.h"]),
    ("ARS", "Sensors & Wiring", "Robot Geometry Constants Review", DR, L3, DRAFT, "lead_ars", [
        ("Question", "Are the tracking-wheel geometry and ticks-per-inch constants measured or copied from an "
         f"older robot? Odometry is only as good as these numbers. {ARS_SRC}"),
        ("Constants", "```json\n\"phy\": {\n    \"wh_dist_center\": 3.056,\n    \"hor_dist_center\": 0.832,\n"
         "    \"t_p_in\": 162.9746617\n},\n```"),
        ("Decision needed", "- Re-measure `wh_dist_center` and `hor_dist_center` on the Worlds robot\n"
         "- Record how `t_p_in` was found (wheel diameter and encoder counts)"),
    ], ["ars/hardware_cf.json", "ars/gen_hw_config.py"]),
    ("ARC", "Board & Bench", "Bench Temperature Readings Summary", TR, L0, RELEASED, "lead_arc", [
        ("Result", "All three TMP117 sensors answered over RS485 in two captures, with no bad packets and a "
         f"17 µs turnaround. {ARC_SRC}"),
        ("Data", "```csv\nsensor,rs485_id,temp_c,raw_hex\ntemp1,2,27.3984,0DB3\ntemp2,3,28.0234,0E03\n"
         "temp3,4,26.2969,0D26\n```\n\nThe full capture (packet counts, timestamps, checksums) is attached."),
    ], ["arc/three-temperature-bus-test.csv"]),
    ("ARC", "Mounting", "Optical Sensor Register Map", SPEC, L1, RELEASED, "eng_ee", [
        ("Device", f"The OTOS sits at I2C address `0x17`. Each value is three 16-bit words: X, Y, heading. {ARC_SRC}"),
        ("Registers", "```cpp\n#define OTOS_I2C_ADDRESS 0x17\n\n"
         "#define OTOS_REG_OFFSETS        0x10  // 6 bytes (Off_X, Off_Y, Off_H)\n"
         "#define OTOS_REG_POS            0x20  // 6 bytes (Pos_X, Pos_Y, Pos_H)\n"
         "#define OTOS_REG_VEL            0x26  // 6 bytes (Vel_X, Vel_Y, Vel_H)\n"
         "#define OTOS_REG_ACC            0x2C  // 6 bytes (Acc_X, Acc_Y, Acc_H)\n```"),
    ], ["arc/OpticalPreconfig.h"]),
    ("ARC", "Board & Bench", "TMP117 Temperature Read Spec", SPEC, L2, RELEASED, "lead_arc", [
        ("Read", "Temperature is register `0x00`, two bytes, high byte first. A failed read leaves the last "
         f"reading in place. {ARC_SRC}"),
        ("Code", "```cpp\nconstexpr uint8_t temperatureRegister = 0x00;\nuint8_t temperatureBytes[2]{};\n"
         "const esp_err_t readStatus = sensor.readDeviceRegister(\n"
         "    temperatureRegister, temperatureBytes, sizeof(temperatureBytes), lock);\n\n"
         "if (readStatus != ESP_OK) {\n    return;\n}\n\nconst uint16_t highByte = temperatureBytes[0];\n"
         "const uint16_t lowByte = temperatureBytes[1];\nconst uint16_t rawTemperature = (highByte << 8) | lowByte;\n"
         "sensor.setReadings({rawTemperature, 0, 0});\n```"),
        ("Conversion", "The raw value is sent as-is; the receiver multiplies by 0.0078125 °C. For example "
         "`0DB3` is 3507, which is 27.3984 °C, matching the bench capture."),
    ], ["arc/SensorOffsetConfig.h"]),
    ("ARC", "Mounting", "Optical Offset Write Review", DR, L3, REVIEW, "lead_arc", [
        ("Question", "Two code paths write OTOS offsets. Do they agree on byte order and registers? "
         f"{ARC_SRC}"),
        ("Path 1: direct write", "```cpp\nuint8_t offsetWrite[6] = {\n    (uint8_t)offX, (uint8_t)(offX >> 8),\n"
         "    (uint8_t)offY, (uint8_t)(offY >> 8),\n    (uint8_t)offH, (uint8_t)(offH >> 8)\n};\n\n"
         "//Write, return the success\nreturn commBus.writeArrayRegister<6>(OTOS_REG_OFFSETS, offsetWrite);\n```"),
        ("Path 2: appended offsets", "```cpp\n// OTOS position offset registers for X, Y, and heading.\n"
         "sensor.appendOffset(\"offsetX\", 0, 0x10, positionSection, 0, layout);\n"
         "sensor.appendOffset(\"offsetY\", 0, 0x12, positionSection, 1, layout);\n"
         "sensor.appendOffset(\"offsetH\", 0, 0x14, positionSection, 2, layout);\n```\n\n"
         "Both are low byte first from `0x10`, so they agree. Keep one path and delete the other."),
    ], ["arc/OpticalPreconfig.h", "arc/SensorOffsetConfig.h"]),
]

CHANGE_NOTES = ["Initial draft", "Incorporated review comments", "Updated from latest commits"]


def body_for(title, sections, revision, revisions):
    """Markdown for one revision. Earlier revisions carry the first sections only."""
    keep = max(1, round(len(sections) * revision / revisions))
    parts = [f"# {title}"] + [f"## {heading}\n\n{text}" for heading, text in sections[:keep]]
    if revision < revisions:
        parts.append(f"_Draft r{revision}: more sections follow in later revisions._")
    return "\n\n".join(parts) + "\n"
