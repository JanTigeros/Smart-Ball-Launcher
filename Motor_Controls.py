#!/usr/bin/env python3
"""
Motor_Controls.py – 3x motor Modbus krmiljenje (SU-300 + RS485 USB)

GLOBAL:
    start               → zažene vse 3 motorje
    stop                → ustavi vse 3 motorje
    status              → status vseh 3 motorjev
    usbstatus           → preveri vse 3 USB porte

INDIVIDUALNI UKAZI:
    start <id>          → zažene določen motor (1,2,3)
    stop <id>           → ustavi vse motorje (zaščita: če en stop, stop ALL)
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
    3: "/dev/ttyUSB2",
}

SLAVE_ID = 1
BAUD = 9600
PARITY = serial.PARITY_EVEN
STOPBITS = 1
TIMEOUT = 2.0

MAX_HZ = 50.0

# ⚠️ prilagodi po tablici motorja
MOTOR_RATED_FREQ_HZ = 50.0
MOTOR_RATED_RPM     = 1440.0  # npr. ~1440 za 4-polni motor


# Modbus registri
REG_RUN_COMMAND   = 0x2000
REG_FREQ_SETTING  = 0x2001
REG_SET_FREQ_READ = 0x2102
REG_FREQ_READ     = 0x2103
REG_CURRENT       = 0x2104
REG_VOLTAGE       = 0x2106


# -------------------------
#  LAZY INIT instrumentov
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

# Najprej noben instrument ni inicializiran
INSTRUMENTS = {m_id: None for m_id in MOTOR_PORTS.keys()}


def get_instrument(m_id):
    """
    Vrne instrument za dani motor ali None, če:
      - USB port ne obstaja
      - inicializacija spodleti
    Ne meče exceptionov – zato Web UI ne pade.
    """
    if m_id not in MOTOR_PORTS:
        return None

    inst = INSTRUMENTS.get(m_id)
    if inst is not None:
        return inst

    port = MOTOR_PORTS[m_id]
    if not os.path.exists(port):
        print(f"[WARN] Motor {m_id}: port {port} ne obstaja.")
        return None

    try:
        inst = create_instrument(port)
        INSTRUMENTS[m_id] = inst
        return inst
    except Exception as e:
        print(f"[ERROR] Motor {m_id}: napaka pri ustvarjanju instrumenta: {e}")
        return None


# -------------------------
#  LOW LEVEL helper funkcije
# -------------------------

def safe_read(inst, address, decimals=0, functioncode=3, signed=False):
    if inst is None:
        return None
    for _ in range(2):
        try:
            return inst.read_register(address, decimals, functioncode=functioncode, signed=signed)
        except Exception as e:
            print(f"[WARN] read {hex(address)}: {e}")
            time.sleep(0.1)
    return None


def safe_write(inst, address, value, decimals=0, functioncode=6, signed=False):
    if inst is None:
        print("[WARN] safe_write: instrument je None (USB verjetno ni povezan).")
        return False
    for _ in range(2):
        try:
            inst.write_register(address, value, decimals, functioncode=functioncode, signed=signed)
            time.sleep(0.1)
            return True
        except Exception as e:
            print(f"[WARN] write {hex(address)}: {e}")
            time.sleep(0.1)
    return False


# -------------------------
#  HIGH LEVEL funkcije (za 1 motor)
# -------------------------

def compute_rpm(output_freq_hz):
    if MOTOR_RATED_FREQ_HZ <= 0 or MOTOR_RATED_RPM <= 0:
        return None
    return (output_freq_hz / MOTOR_RATED_FREQ_HZ) * MOTOR_RATED_RPM


def set_frequency(m_id, hz):
    inst = get_instrument(m_id)

    if hz < 0:
        hz = 0
    if hz > MAX_HZ:
        hz = MAX_HZ

    percent_value = int((hz / MAX_HZ) * 10000)
    print(f"[Motor {m_id}] Nastavljam frekvenco na {hz} Hz ({percent_value}/10000)")

    if not safe_write(inst, REG_FREQ_SETTING, percent_value, 0, 6):
        print(f"[Motor {m_id}] ERROR pri nastavljanju frekvence")


def start_motor(m_id):
    inst = get_instrument(m_id)
    print(f"[Motor {m_id}] START")
    safe_write(inst, REG_RUN_COMMAND, 0x0002, 0, 6)


def stop_motor_raw(m_id):
    """Low-level STOP samo za 1 motor (interno)."""
    inst = get_instrument(m_id)
    print(f"[Motor {m_id}] STOP")
    safe_write(inst, REG_RUN_COMMAND, 0x0001, 0, 6)


def stop_all_motors():
    """Zaščita: ustavi VSE motorje."""
    print("[GLOBAL] STOP ALL (zaščita)")
    for mid in (1, 2, 3):
        stop_motor_raw(mid)


def get_status_dict(m_id):
    """Vrne status motorja kot dict (za CLI in web UI)."""
    inst = get_instrument(m_id)

    set_freq_val = safe_read(inst, REG_SET_FREQ_READ, 2)
    out_freq_val = safe_read(inst, REG_FREQ_READ,     2)
    current_val  = safe_read(inst, REG_CURRENT,       1)
    voltage_val  = safe_read(inst, REG_VOLTAGE,       1)

    data = {
        "set_freq_hz": None,
        "out_freq_hz": None,
        "current_a": None,
        "voltage_v": None,
        "rpm": None,
    }

    if set_freq_val is not None:
        data["set_freq_hz"] = set_freq_val / 100.0
    if out_freq_val is not None:
        out_hz = out_freq_val / 100.0
        data["out_freq_hz"] = out_hz
        rpm = compute_rpm(out_hz)
        if rpm is not None:
            data["rpm"] = rpm
    if current_val is not None:
        data["current_a"] = current_val / 10.0
    if voltage_val is not None:
        data["voltage_v"] = voltage_val / 10.0

    return data


def print_status(m_id):
    d = get_status_dict(m_id)
    print(f"\n------ STATUS Motor {m_id} ------")
    if d["set_freq_hz"] is not None:
        print(f"Set freq:     {d['set_freq_hz']:.2f} Hz")
    if d["out_freq_hz"] is not None:
        print(f"Output freq:  {d['out_freq_hz']:.2f} Hz")
    if d["rpm"] is not None:
        print(f"RPM:          {d['rpm']:.0f} obr/min")
    if d["current_a"] is not None:
        print(f"Current:      {d['current_a']:.1f} A")
    if d["voltage_v"] is not None:
        print(f"Voltage:      {d['voltage_v']:.1f} V")
    print("-------------------------------\n")


def usb_status_dict():
    """Vrne dict {m_id: True/False} glede na prisotnost /dev/ttyUSBx."""
    return {m_id: os.path.exists(port) for m_id, port in MOTOR_PORTS.items()}


def usb_status_print():
    print("\n--- USB STATUS ---")
    for m_id, ok in usb_status_dict().items():
        print(f"[Motor {m_id}] {MOTOR_PORTS[m_id]} → {'OK' if ok else 'NOT FOUND'}")
    print("------------------\n")


# -------------------------
#  CLI
# -------------------------

def main():
    parser = argparse.ArgumentParser(description="3x Motor RS485 Controller (SU-300)")
    parser.add_argument("cmd", help="Ukaz: start, stop, setfreq, status, usbstatus")
    parser.add_argument("arg1", nargs="?", help="Motor ID (1,2,3)")
    parser.add_argument("arg2", nargs="?", help="Hz za setfreq")
    args = parser.parse_args()

    # USB status
    if args.cmd == "usbstatus":
        usb_status_print()
        return

    # GLOBAL START
    if args.cmd == "start" and args.arg1 is None:
        for i in (1, 2, 3):
            start_motor(i)
        return

    # GLOBAL STOP
    if args.cmd == "stop" and args.arg1 is None:
        stop_all_motors()
        return

    # GLOBAL STATUS
    if args.cmd == "status" and args.arg1 is None:
        for i in (1, 2, 3):
            print_status(i)
        return

    # INDIVIDUAL
    if args.arg1 is not None:
        try:
            m_id = int(args.arg1)
            if m_id not in (1, 2, 3):
                print("Motor ID mora biti 1, 2 ali 3")
                return
        except:
            print("Motor ID mora biti številka 1,2,3")
            return

        if args.cmd == "start":
            start_motor(m_id)
            return

        if args.cmd == "stop":
            # ZAŠČITA: ustavi vse motorje
            stop_all_motors()
            return

        if args.cmd == "status":
            print_status(m_id)
            return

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