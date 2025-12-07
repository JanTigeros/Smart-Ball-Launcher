#!/usr/bin/env python3
"""
Motor_Controls.py – 3x motor Modbus krmiljenje (SU-300 + RS485 USB)

Podprto:
GLOBAL:
    start               → zažene vse 3 motorje
    stop                → ustavi vse 3 motorje
    status              → status vseh 3 motorjev
    usbstatus           → preveri vse 3 USB porte

INDIVIDUALNI UKAZI:
    start <id>          → zažene določen motor (1,2,3)
    stop <id>           → ustavi določen motor
    setfreq <id> <Hz>   → nastavi frekvenco motorju
    status <id>         → status izbranega motorja

"""

import minimalmodbus
import serial
import time
import argparse
import os

# -------------------------
#  CONFIG – USB porti 3 motorjev
# -------------------------

MOTOR_PORTS = {
    1: "/dev/ttyUSB0",
    2: "/dev/ttyUSB1",
    3: "/dev/ttyUSB2"
}

SLAVE_ID = 1
BAUD = 9600
PARITY = serial.PARITY_EVEN
STOPBITS = 1
TIMEOUT = 2.0

MAX_HZ = 50.0

MOTOR_RATED_FREQ_HZ = 50.0
MOTOR_RATED_RPM     = 1440.0  # prilagodi tablici motorja


# Modbus registri
REG_RUN_COMMAND   = 0x2000
REG_FREQ_SETTING  = 0x2001
REG_SET_FREQ_READ = 0x2102
REG_FREQ_READ     = 0x2103
REG_CURRENT       = 0x2104
REG_VOLTAGE       = 0x2106


# -------------------------
#  ustvari objekt za vsak motor
# -------------------------

def create_instrument(port):
    inst = minimalmodbus.Instrument(port, SLAVE_ID)
    inst.serial.baudrate = BAUD
    inst.serial.bytesize = 8
    inst.serial.parity   = PARITY
    inst.serial.stopbits = STOPBITS
    inst.serial.timeout  = TIMEOUT
    inst.mode = minimalmodbus.MODE_RTU
    inst.clear_buffers_before_each_transaction = True
    return inst

# objekti za 3 motorje
INSTRUMENTS = {
    m_id: create_instrument(port)
    for m_id, port in MOTOR_PORTS.items()
}


# -------------------------
#  LOW LEVEL helper funkcije
# -------------------------

def safe_read(inst, address, decimals=0, functioncode=3, signed=False):
    for _ in range(2):
        try:
            return inst.read_register(address, decimals, functioncode=functioncode, signed=signed)
        except Exception:
            time.sleep(0.1)
    return None

def safe_write(inst, address, value, decimals=0, functioncode=6, signed=False):
    for _ in range(2):
        try:
            inst.write_register(address, value, decimals, functioncode=functioncode, signed=signed)
            time.sleep(0.1)
            return True
        except Exception:
            time.sleep(0.1)
    return False


# -------------------------
#  HIGH LEVEL funkcije
# -------------------------

def compute_rpm(output_freq_hz):
    if MOTOR_RATED_FREQ_HZ <= 0:
        return None
    return (output_freq_hz / MOTOR_RATED_FREQ_HZ) * MOTOR_RATED_RPM


def set_frequency(m_id, hz):
    inst = INSTRUMENTS[m_id]

    if hz < 0:
        hz = 0
    if hz > MAX_HZ:
        hz = MAX_HZ

    percent_value = int((hz / MAX_HZ) * 10000)

    print(f"[Motor {m_id}] Nastavljam frekvenco na {hz} Hz ({percent_value}/10000)")

    if not safe_write(inst, REG_FREQ_SETTING, percent_value, 0, 6):
        print(f"[Motor {m_id}] ERROR pri nastavljanju frekvence")


def start_motor(m_id):
    inst = INSTRUMENTS[m_id]
    print(f"[Motor {m_id}] START")
    safe_write(inst, REG_RUN_COMMAND, 0x0002, 0, 6)


def stop_motor(m_id):
    inst = INSTRUMENTS[m_id]
    print(f"[Motor {m_id}] STOP")
    safe_write(inst, REG_RUN_COMMAND, 0x0001, 0, 6)


def read_status(m_id):
    inst = INSTRUMENTS[m_id]

    print(f"\n------ STATUS Motor {m_id} ------")

    set_freq_val = safe_read(inst, REG_SET_FREQ_READ, 2)
    out_freq_val = safe_read(inst, REG_FREQ_READ, 2)
    current_val  = safe_read(inst, REG_CURRENT, 1)
    voltage_val  = safe_read(inst, REG_VOLTAGE, 1)

    if set_freq_val is not None:
        print(f"Set freq: {set_freq_val/100:.2f} Hz")
    if out_freq_val is not None:
        out_hz = out_freq_val/100
        print(f"Output freq: {out_hz:.2f} Hz")

        rpm = compute_rpm(out_hz)
        if rpm is not None:
            print(f"RPM: {rpm:.0f} obr/min")

    if current_val is not None:
        print(f"Current: {current_val/10:.1f} A")

    if voltage_val is not None:
        print(f"Voltage: {voltage_val/10:.1f} V")

    print("-------------------------------\n")


# -------------------------
#  USB status check
# -------------------------

def usb_status_check():
    print("\n--- USB STATUS ---")
    for m_id, port in MOTOR_PORTS.items():
        if os.path.exists(port):
            print(f"[Motor {m_id}] {port} → OK")
        else:
            print(f"[Motor {m_id}] {port} → NOT FOUND")
    print("------------------\n")


# -------------------------
#  MAIN CLI parser
# -------------------------

def main():
    parser = argparse.ArgumentParser(description="3x Motor RS485 Controller (SU-300)")

    parser.add_argument("cmd", help="Ukaz: start, stop, setfreq, status, usbstatus")
    parser.add_argument("arg1", nargs="?", help="Motor ID (1,2,3) ali Hz")
    parser.add_argument("arg2", nargs="?", help="Hz za setfreq")

    args = parser.parse_args()

    # ---- USB STATUS ----
    if args.cmd == "usbstatus":
        usb_status_check()
        return

    # ---- GLOBAL START ----
    if args.cmd == "start" and args.arg1 is None:
        for i in (1,2,3):
            start_motor(i)
        return

    # ---- GLOBAL STOP ----
    if args.cmd == "stop" and args.arg1 is None:
        for i in (1,2,3):
            stop_motor(i)
        return

    # ---- GLOBAL STATUS ----
    if args.cmd == "status" and args.arg1 is None:
        for i in (1,2,3):
            read_status(i)
        return

    # ---- INDIVIDUAL COMMANDS ----
    if args.arg1 is not None:
        try:
            m_id = int(args.arg1)
            if m_id not in (1,2,3):
                print("Motor ID mora biti 1, 2 ali 3")
                return
        except:
            print("Motor ID mora biti številka 1,2,3")
            return

        # start 1 / stop 1
        if args.cmd == "start":
            start_motor(m_id)
            return

        if args.cmd == "stop":
            stop_motor(m_id)
            return

        # status 1
        if args.cmd == "status":
            read_status(m_id)
            return

        # setfreq 1 20
        if args.cmd == "setfreq":
            if args.arg2 is None:
                print("Manjka vrednost Hz, primer: setfreq 1 20")
                return
            try:
                hz = float(args.arg2)
            except:
                print("Hz mora biti številka")
                return

            set_frequency(m_id, hz)
            return

    print("Neveljaven ukaz.")


if __name__ == "__main__":
    main()