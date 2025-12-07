
# README – Raspberry Pi RS485 VFD Controller

This document explains how to set up and run the RS485 Modbus RTU motor controller project on Raspberry Pi, including virtual environment usage, USB detection, and Python script execution.

## 1. Requirements
- Raspberry Pi 3/4/Zero2 running Raspberry Pi OS
- USB–RS485 Adapter (CH340, CP2102, FTDI…)
- VFD inverter with Modbus RTU support
- Twisted pair cable for RS485 (recommended: shielded)

## 2. Create and activate virtual environment
```
python3 -m venv venv
source venv/bin/activate
```

## 3. Install required packages
```
pip install minimalmodbus pyserial
```

## 4. Deactivate virtual environment
```
deactivate
```

## 5. Detect USB–RS485 Adapter
List all USB serial devices:
```
ls /dev/ttyUSB*
```

Live monitoring:
```
watch -n 1 ls /dev/ttyUSB*
```

Kernel log:
```
dmesg | grep tty
```

Fix permissions:
```
sudo usermod -a -G dialout $USER
sudo reboot
```

## 6. Configure VFD Inverter
Set the following parameters:

| Parameter | Value | Description |
|----------|--------|-------------|
| F6-00 | 1 | Modbus RTU (Delta M) |
| F6-01 | 5 | 9600 baud |
| F6-02 | 1 | Even parity (E,8,1) + CRC |
| F6-03 | 1 | Slave ID = 1 |
| Run command source | RS485 |
| Frequency source | RS485 |

## 7. Running the Python Script
Activate venv:
```
source venv/bin/activate
```

Run commands:
```
python vfd_control.py start
python vfd_control.py stop
python vfd_control.py setfreq 20
python vfd_control.py status
```

## 8. Debugging Tips
Enable debug:
```python
instrument.debug = True
instrument.clear_buffers_before_each_transaction = True
instrument.serial.timeout = 2.0
```

Handling EMI issues:
- Use shielded twisted pair
- Add 120Ω resistor between A and B
- Keep RS485 cables away from 3-phase motor leads

## 9. Register Map Used
| Register | Hex | Meaning |
|----------|------|---------|
| 2000 | 0x2000 | Run command |
| 2001 | 0x2001 | Frequency setting (%) |
| 2102 | 0x2102 | Set frequency (read) |
| 2103 | 0x2103 | Output frequency |
| 2104 | 0x2104 | Output current |
| 2106 | 0x2106 | Output voltage |


## 10. USB port
Default rs485 - ttyUSB0
Premium rs485 - ttyACM0
