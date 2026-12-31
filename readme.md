# 🚦 Real-Time Traffic Management System

A real-time traffic and railway level-crossing management project developed as part of the **3GE2 (3AGE2)** engineering course at the **École Nationale d'Ingénieurs de Tunis (ENIT)** — Université de Tunis El Manar.

> **Authors:** Nerimen SAHLI & Nour KHEMIRI  
> **Academic Year:** 2026–2027  
> **Course:** 3GE2 — Real-Time Systems (ENIT)

---

## 📸 Preview

> *Drag and drop your main project photo (showing the physical prototype alongside the Python GUI) here:*
> `<!-- DRAG AND DROP: Full Prototype & Supervision Setup -->`

---

## Project Overview

The system combines an **STM32F411-based traffic controller** running **FreeRTOS** with a **Python graphical interface (Tkinter)**. The interface communicates with the embedded system through a serial connection (**UART / USART1**).

It manages:
- **Vehicle and pedestrian traffic lights** with two operating modes (**Day** and **Night**).
- **Pedestrian crossing requests** via push buttons.
- **Railway level-crossing priority**, triggered by two **KY-032 infrared (IR) sensors** that detect an approaching and departing train.
- **Automated crossing barriers**, driven by two **SG90 servo motors**.
- **Real-time PC supervision**, displaying live system state, countdown timers, sensor status, an event log, buzzer alerts, and remote Day/Night mode switching.

---

## Project Contents

- `gui.py` — Python graphical interface (Tkinter + PySerial).
- `requirements.txt` — Python package requirements.
- `Real-Time Traffic Management System Demo.mp4` — project demonstration video.
- `STM32/` — embedded firmware project developed in C with **STM32CubeIDE** and **FreeRTOS**. This folder will be added by the project collaborator.

*Note: The STM32 firmware folder and any additional setup instructions may be added or updated by the collaborator.*

---

## Hardware Architecture

| Category | Component | Role |
| :--- | :--- | :--- |
| **Microcontroller** | STM32F411 (`STM32F411VETX`) | Main real-time controller running FreeRTOS |
| **Sensors** | 2 × KY-032 IR Sensors (`IR1`, `IR2`) | Detect train arrival and departure |
| **Inputs** | Pedestrian Push Buttons | Request safe pedestrian crossing |
| **Actuators** | 2 × SG90 Servo Motors | Open and close railway crossing barriers |
| **Indicators** | Vehicle & Pedestrian LEDs (RGB/Traffic Light modules) | Visual signaling for cars and pedestrians |
| **Communication** | USB-to-Serial (USART1) | Bidirectional link between STM32 and PC |

### System Block Diagram

```mermaid
flowchart LR
    subgraph Inputs["Inputs & Sensors"]
        BTN["Pedestrian Push Buttons"]
        IR1["KY-032 IR Sensor 1\n(Train Arrival)"]
        IR2["KY-032 IR Sensor 2\n(Train Departure)"]
    end

    subgraph MCU["Processing (STM32F411)"]
        EXTI["EXTI Interrupts"]
        RTOS["FreeRTOS Kernel\n(1 kHz Tick, Preemptive)"]
        FSM["Finite State Machine\n(TrafficFSM)"]
    end

    subgraph Outputs["Outputs & Actuators"]
        LEDS["Vehicle & Pedestrian\nTraffic Lights"]
        SERVO["2 × SG90 Servo Motors\n(Barriers)"]
    end

    subgraph PC["PC Supervision"]
        GUI["Python Tkinter GUI\n(gui.py)"]
    end

    BTN --> EXTI
    IR1 --> EXTI
    IR2 --> EXTI
    EXTI --> RTOS --> FSM
    FSM --> LEDS
    FSM --> SERVO
    MCU <-->|"UART (USART1)\n115200 baud, 8N1"| GUI
```

> *Drag and drop a close-up photo of your physical hardware prototype here:*
> `<!-- DRAG AND DROP: Hardware Prototype Close-Up -->`

---

## Functional Logic: Finite State Machine (FSM)

The traffic controller is built as a **Finite State Machine (FSM)**. This centralizes all state transitions, timing, and priority rules instead of scattering them across multiple routines.

### Operating Modes
- **Day Mode:** Continuous automatic cycle:
  - `GREEN` (**30 s**) → Cars move, pedestrians wait.
  - `ORANGE` (**5 s**) → Cars prepare to stop.
  - `RED` (**20 s**) → Cars stop, pedestrians cross.
  - `ORANGE` (**5 s**) → End of crossing, return to `GREEN`.
- **Night Mode:** Cars stay on continuous `GREEN`. A pedestrian button press triggers the crossing sequence:
  - `GREEN` (continuous) → *[Pedestrian button]* → `ORANGE` (**5 s**) → `RED` (**20 s**) → `ORANGE` (**5 s**) → `GREEN` (continuous).
- **Mode Switching:** A mode change command (`Day` / `Night`) received over UART is stored and applied at the next return to `ST_GREEN` so the current phase is never abruptly cut off.
- **Train Priority (Highest Priority):** Whenever `IR1` detects a train, the current road cycle is **immediately interrupted** to run the railway crossing sequence (`ORANGE` warning → `RED` + barriers closing → `TRAIN PASSING` → `IR2` detects train cleared → barriers opening → resume selected mode).

```mermaid
stateDiagram-v2
    [*] --> ST_GREEN

    state "Normal Traffic Cycle" as Normal {
        ST_GREEN --> ST_ORANGE_TO_RED : Day (30s) or\nNight + Pedestrian Button
        ST_ORANGE_TO_RED --> ST_RED : 5s
        ST_RED --> ST_ORANGE_TO_GREEN : 20s
        ST_ORANGE_TO_GREEN --> ST_GREEN : 5s
    }

    state "Train Priority Sequence" as Train {
        TRAIN_WARNING : Buzzer ON / Cars ORANGE
        BARRIERS_CLOSING : Cars RED / Close Servos
        TRAIN_PASSING : Barriers Closed / Wait for IR2
        BARRIERS_OPENING : Open Servos

        TRAIN_WARNING --> BARRIERS_CLOSING
        BARRIERS_CLOSING --> TRAIN_PASSING
        TRAIN_PASSING --> BARRIERS_OPENING : IR2 Triggered
    }

    Normal --> TRAIN_WARNING : IR1 Triggered (EXTI)
    BARRIERS_OPENING --> ST_GREEN : Resume Cycle
```

---

## FreeRTOS Implementation

The embedded firmware uses **FreeRTOS** with preemptive scheduling (`configUSE_PREEMPTION = 1`) and a **1 kHz** system tick.

### Tasks & Priorities
| Task | Priority | Responsibility |
| :--- | :--- | :--- |
| **`TrafficFSM`** | **Higher** | Runs the finite state machine, handles phase timers and the train priority sequence, and drives traffic lights and SG90 servo barriers. |
| **`UartTx`** | **Lower** | Reads the current FSM state and phase timer safely, formats a structured status frame, and transmits it periodically to the PC every **200 ms**. |

When a task waits on a delay or a semaphore, it enters the *Blocked* state, allowing the scheduler to run other ready tasks without busy-waiting.

### Interrupts (EXTI) & Binary Semaphores
External hardware events (falling edges from the IR sensors and pedestrian push buttons) are captured using **EXTI interrupts**. Instead of executing heavy logic inside the Interrupt Service Routine (ISR), each ISR signals `TrafficFSM` using `xSemaphoreGiveFromISR()`.

| Binary Semaphore | Purpose |
| :--- | :--- |
| `xPedestrianSemaphore` | Latches a pedestrian crossing button request. |
| `xTrainSemaphore` | Signals train arrival detected by `IR1` to trigger priority preemption. |
| `xTrainPassedSemaphore` | Signals train departure detected by `IR2` to reopen the barriers. |

### Shared State Protection (Mutex)
The shared structure `fsmStatus` holds the current FSM state and remaining phase time:
- **`TrafficFSM`** updates `fsmStatus`.
- **`UartTx`** reads `fsmStatus`.

Access to `fsmStatus` is guarded by the mutex **`xStatusMutex`**, ensuring only one task enters the critical section at a time and preventing inconsistent reads during a state transition.

```mermaid
sequenceDiagram
    participant HW as IR1 Sensor / Button
    participant ISR as EXTI ISR
    participant Sem as Binary Semaphore
    participant FSM as TrafficFSM Task (High)
    participant Mtx as xStatusMutex
    participant TX as UartTx Task (Low)
    participant PC as Python GUI

    HW->>ISR: Falling Edge Trigger
    ISR->>Sem: xSemaphoreGiveFromISR()
    Sem-->>FSM: Unblocks TrafficFSM
    FSM->>Mtx: Take Mutex
    Note over FSM: Update fsmStatus & actuators
    FSM->>Mtx: Give Mutex
    TX->>Mtx: Take Mutex (every 200 ms)
    Note over TX: Read fsmStatus
    TX->>Mtx: Give Mutex
    TX->>PC: Send UART Status Frame
```

---

## UART Communication Protocol

The STM32 communicates with the PC over **`USART1`**:
- **Baud rate:** `115200`
- **Format:** `8` data bits, No parity, `1` stop bit (`8N1`)
- **STM32 → PC Transmission Rate:** Periodic, every **200 ms**
- **Status Frame Contents:** Operating mode (`DAY`/`NIGHT`), current FSM state, vehicle light state, pedestrian light state, barrier state (`open`/`moving`/`closed`), buzzer alert indicator, `IR1`/`IR2` states (`clear`/`detected`), and remaining phase time.
- **PC → STM32 Commands:** `Day` / `Night` mode selection commands sent from the Tkinter GUI.

---

## Python Graphical Interface (`gui.py`)

Built with **Tkinter** and **pyserial**, the PC interface receives UART status lines and refreshes the display every **50 ms**. It provides:
- **Serial Connection Controls:** Auto-detect or manually select the COM port.
- **Live Visualization:** Animated road/railway intersection with real-time vehicle lights, pedestrian lights, moving crossing barriers, train indicator, and IR sensors.
- **Control Panel:** Mode display (`DAY` / `NIGHT`) with switch buttons, current state banner, and remaining countdown timer.
- **Status Readouts & Buzzer:** Text indicators for cars, pedestrians, barriers, buzzer alert (with PC audio alert), `IR 1`, and `IR 2`.
- **Timestamped Event Log:** Live log of system transitions, sensor triggers, and mode commands.

> *Drag and drop screenshots of your GUI in Day/Green mode and Train Passing mode here:*
> `<!-- DRAG AND DROP: GUI Green Phase Screenshot -->`
> `<!-- DRAG AND DROP: GUI Train Passing Screenshot -->`

---

## Requirements

- **Python 3**
- **`pyserial`** (listed in `requirements.txt`)
- **Tkinter**, used by the graphical interface (usually included with standard Python installations)
- **STM32CubeIDE** and the STM32 project files to build and flash the embedded firmware
- An **STM32 board** (`STM32F411`) connected to the computer through a serial/USB connection

---

## Run the Graphical Interface

1. Install **Python 3**.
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

---

## Notes

- The serial connection must use the baud rate configured in the firmware and the Python interface (**115200 baud**).
- On some systems, you may need to install a USB-to-serial driver for your STM32 board.
- The firmware setup and build instructions will be completed when the STM32CubeIDE project is added.