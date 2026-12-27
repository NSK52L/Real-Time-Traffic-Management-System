# Real-Time Traffic Management System

A real-time traffic management project developed as part of the 3GE2 engineering course at ENIT.

## Project overview

The system combines an STM32-based traffic controller with a Python graphical interface. The interface communicates with the embedded system through a serial connection (UART).

## Project contents

- `gui.py` — Python graphical interface.
- `requirements.txt` — Python package requirements.
- `Real-Time Traffic Management System Demo.mp4` — project demonstration video.
- `STM32/` — embedded firmware project developed in C with STM32CubeIDE and FreeRTOS. This folder will be added by the project collaborator.

The STM32 firmware folder and any additional setup instructions may be added or updated by the collaborator.

## Requirements

- Python 3
- `pyserial` (listed in `requirements.txt`)
- Tkinter, used by the graphical interface (usually included with standard Python installations)
- STM32CubeIDE and the STM32 project files to build and flash the embedded firmware
- An STM32 board connected to the computer through a serial/USB connection

## Run the graphical interface

1. Install Python 3.
2. Open a terminal in the project folder.
3. Install the required Python package:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Run the interface:

   ```bash
   python gui.py
   ```

5. Connect the STM32 board and select the correct serial port in the interface, if prompted.

## Notes

- The serial connection must use the baud rate configured in the firmware and the Python interface.
- On some systems, you may need to install a USB-to-serial driver for your STM32 board.
- The firmware setup and build instructions will be completed when the STM32CubeIDE project is added.
