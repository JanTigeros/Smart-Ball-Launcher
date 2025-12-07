#!/usr/bin/env python3
"""
vfd_control.py

Krmiljenje SU-300 inverterja preko RS485 (Modbus RTU) z Raspberry Pi.

Podprto:
- setfreq <Hz>   : nastavi frekvenco
- start          : zažene motor naprej
- stop           : ustavi motor
- status         : prebere frekvenco, tok, napetost, RPM

Predpogoji na inverterju (SU-300):
  F6-00 = 1   (Modbus / Delta M)
  F6-01 = 5   (9600 bps)
  F6-02 = 1   (E,8,1)
  F6-03 = 1   (slave ID = 1)
  P00.06 = 2  (Run command source = RS485)
  P00.07 = 2  (Frequency source = RS485)

Opomba:
  Inverter ima sedaj nastavljeno, da ob izgubi komunikacije NE ustavi motorja
  (tvoj F6-0x timeout / action), zato runloop/keepalive nista več potrebna.
"""

import minimalmodbus
import serial
import time
import argparse

# -------------------------
#  CONFIGURATION
# -------------------------

PORT = "/dev/ttyUSB0"   # prilagodi, če je npr. /dev/ttyUSB1
SLAVE_ID = 1            # F6-03
BAUD = 9600             # F6-01 (min 9600)
PARITY = serial.PARITY_EVEN   # F6-02 = 1 (Even, E 8 1)
STOPBITS = 1
TIMEOUT = 2.0           # daljši timeout zaradi motenj

MAX_HZ = 50.0           # nazivna max. frekvenca inverterja (običajno 50 Hz)

# ⚠️ NASTAVI GLEDE NA TABLICO MOTORJA:
MOTOR_RATED_FREQ_HZ = 50.0    # tipično 50 Hz
MOTOR_RATED_RPM     = 1440.0  # npr. 1400–1500 za 4-polni, 2800–3000 za 2-polni


# Modbus registri (po manualu)
REG_RUN_COMMAND   = 0x2000  # 2000H: Run / Stop
REG_FREQ_SETTING  = 0x2001  # 2001H: Comm frequency (% od max)
REG_SET_FREQ_READ = 0x2102  # 2102H: set frequency (R)
REG_FREQ_READ     = 0x2103  # 2103H: output frequency (R)
REG_CURRENT       = 0x2104  # 2104H: output current
REG_VOLTAGE       = 0x2106  # 2106H: output voltage


# -------------------------
#  INIT INSTRUMENT
# -------------------------

instrument = minimalmodbus.Instrument(PORT, SLAVE_ID)
instrument.serial.baudrate = BAUD
instrument.serial.bytesize = 8
instrument.serial.parity   = PARITY
instrument.serial.stopbits = STOPBITS
instrument.serial.timeout  = TIMEOUT
instrument.mode = minimalmodbus.MODE_RTU

instrument.clear_buffers_before_each_transaction = True
# instrument.debug = True  # odkomentiraj, če želiš videti raw pakete


# -------------------------
#  LOW-LEVEL HELPERS
# -------------------------

def _sleep_short():
    """Mala pavza med Modbus transakcijami, da inverter pride k sebi."""
    time.sleep(0.2)


def safe_read_register(address, decimals=0, functioncode=3, signed=False):
    """Varno branje registra z eno ponovitvijo, če prvič spodleti."""
    for attempt in range(2):
        try:
            val = instrument.read_register(address, decimals, functioncode=functioncode, signed=signed)
            return val
        except Exception as e:
            print(f"[WARN] Napaka pri branju {hex(address)} (poskus {attempt+1}): {e}")
            _sleep_short()
    return None


def safe_write_register(address, value, decimals=0, functioncode=6, signed=False):
    """Varno pisanje registra z eno ponovitvijo."""
    for attempt in range(2):
        try:
            instrument.write_register(address, value, decimals, functioncode=functioncode, signed=signed)
            _sleep_short()
            return True
        except Exception as e:
            print(f"[WARN] Napaka pri pisanju {hex(address)} (poskus {attempt+1}): {e}")
            _sleep_short()
    return False


# -------------------------
#  HIGH-LEVEL FUNCTIONS
# -------------------------

def set_frequency(hz, max_hz=MAX_HZ):
    """Nastavi frekvenco motorja v Hz preko registra 2001H (v % od max)."""
    if hz < 0:
        hz = 0
    if hz > max_hz:
        hz = max_hz

    percent_value = int((hz / max_hz) * 10000)  # 100% = 10000
    print(f"[INFO] Nastavljam frekvenco: {hz:.2f} Hz → {percent_value}/10000")

    ok = safe_write_register(REG_FREQ_SETTING, percent_value, 0, 6, signed=True)
    if not ok:
        print("[ERROR] Nisem uspel nastaviti frekvence!")
    else:
        print("[OK] Frekvenca nastavljena.")


def start_motor():
    """Pošlje RUN forward (2000H = 0002H)."""
    print("[INFO] Pošiljam RUN (Forward)")
    ok = safe_write_register(REG_RUN_COMMAND, 0x0002, 0, 6, signed=False)
    if not ok:
        print("[ERROR] Nisem uspel poslati RUN ukaza!")


def stop_motor():
    """Pošlje STOP (2000H = 0001H)."""
    print("[INFO] Pošiljam STOP")
    ok = safe_write_register(REG_RUN_COMMAND, 0x0001, 0, 6, signed=False)
    if not ok:
        print("[ERROR] Nisem uspel poslati STOP ukaza!")


def compute_rpm(output_freq_hz: float) -> float | None:
    """
    Izračuna približen RPM motorja na podlagi izhodne frekvence.
    Uporablja linearno razmerje:
        RPM = (f_out / f_rated) * RPM_rated
    """
    if MOTOR_RATED_FREQ_HZ <= 0 or MOTOR_RATED_RPM <= 0:
        return None
    return (output_freq_hz / MOTOR_RATED_FREQ_HZ) * MOTOR_RATED_RPM


def read_status():
    """Prebere in izpiše osnovne podatke iz VFD, vključno z RPM."""
    set_freq_val = safe_read_register(REG_SET_FREQ_READ, 2, 3, signed=False)
    out_freq_val = safe_read_register(REG_FREQ_READ,     2, 3, signed=False)
    current_val  = safe_read_register(REG_CURRENT,       1, 3, signed=False)
    voltage_val  = safe_read_register(REG_VOLTAGE,       1, 3, signed=False)

    print("\n------ VFD STATUS ------")
    if set_freq_val is not None:
        set_freq_hz = set_freq_val / 100.0
        print(f"Nastavljena frekvenca (2102H): {set_freq_hz:.2f} Hz")
    else:
        set_freq_hz = None
        print("Nastavljena frekvenca: (ni podatka)")

    if out_freq_val is not None:
        out_freq_hz = out_freq_val / 100.0
        print(f"Izhodna frekvenca (2103H):   {out_freq_hz:.2f} Hz")
    else:
        out_freq_hz = None
        print("Izhodna frekvenca: (ni podatka)")

    if current_val is not None:
        print(f"Tok (2104H):                {current_val/10:.1f} A")
    else:
        print("Tok: (ni podatka)")

    if voltage_val is not None:
        print(f"Napetost (2106H):           {voltage_val/10:.1f} V")
    else:
        print("Napetost: (ni podatka)")

    # RPM izračun (če imamo izhodno frekvenco in nastavljene motor parametre)
    if out_freq_val is not None and MOTOR_RATED_FREQ_HZ > 0 and MOTOR_RATED_RPM > 0:
        rpm = compute_rpm(out_freq_hz)
        if rpm is not None:
            print(f"Ocenjeni RPM motorja:       {rpm:.0f} obr/min")

    print("------------------------\n")


# -------------------------
#  CLI
# -------------------------

def main():
    parser = argparse.ArgumentParser(description="VFD Controller via RS485 Modbus (SU-300)")
    parser.add_argument("cmd", help="Ukaz: start, stop, setfreq, status")
    parser.add_argument("value", nargs="?", type=float, help="Vrednost za setfreq (Hz)")
    args = parser.parse_args()

    if args.cmd == "start":
        start_motor()

    elif args.cmd == "stop":
        stop_motor()

    elif args.cmd == "setfreq":
        if args.value is None:
            print("Manjka frekvenca (Hz). Primer: python vfd_control.py setfreq 20")
        else:
            set_frequency(args.value)

    elif args.cmd == "status":
        read_status()

    else:
        print("Neznan ukaz:", args.cmd)
        print("Dovoljeni ukazi: start, stop, setfreq, status")


if __name__ == "__main__":
    main()