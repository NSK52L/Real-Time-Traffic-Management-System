import math
import os
import queue
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import wave
from tkinter import ttk

import serial
import serial.tools.list_ports

try:
    import winsound                               
except ImportError:
    winsound = None

BAUD = 115200
NO_DATA_TIMEOUT = 1.5                                               
FRAME_MS = 50                               
CW, CH = 620, 520                    

                                                   
ROAD_L, ROAD_R, LANE_MID = 215, 405, 310
TRACK_Y = 260

STATE_NAMES = {
    "G": "GREEN", "O1": "ORANGE (1)", "R": "RED", "O2": "ORANGE (2)",
    "TW": "TRAIN WARNING", "TC": "BARRIERS CLOSING",
    "TP": "TRAIN PASSING", "TO": "BARRIERS OPENING",
}
LIGHT_NAMES = {"G": "green", "O": "orange", "R": "red"}
BARRIER_NAMES = {"O": "open", "M": "moving", "C": "closed"}

THEMES = {
    "D": dict(bg="#f2f2f7", fg="#1c1c1e", grass="#cfe8cf", road="#7a7a80",
              track="#555555", box="#1c1c1e", walk="#a0714a",
              ballast="#b0b0b0", sleeper="#6d4c41"),
    "N": dict(bg="#1c1c1e", fg="#f2f2f7", grass="#10261a", road="#2a2a2e",
              track="#8e8e93", box="#000000", walk="#5a3f2a",
              ballast="#3a3a3c", sleeper="#8d6e63"),
}
LIT = {"R": "#ff3b30", "O": "#ff9f0a", "G": "#30d158"}
DIM = "#3a3a3c"

                                                                             
KNOWN_VIDS = {0x0403, 0x1A86, 0x10C4, 0x067B}
USB_HINTS = ("usbserial", "usbmodem", "ttyUSB", "ttyACM", "SLAB", "wchusb")

class PcBuzzer:

    def __init__(self):
        self.on = False
        self.proc = None
        self.player = None
        self.path = os.path.join(tempfile.gettempdir(), "traffic_buzzer.wav")
        self.make_wav(self.path)
        if winsound is None:                       
            self.player = next((p for p in ("afplay", "paplay", "aplay")
                                if shutil.which(p)), None)
            if self.player is None:
                print("No audio player found: PC buzzer disabled")

    @staticmethod
    def make_wav(path, freq=2000, rate=22050):

        frames = bytearray()
        for i in range(int(rate * 0.5)):
            sample = 0
            if i < int(rate * 0.3):
                sample = 8000 if math.sin(2 * math.pi * freq * i / rate) >= 0 else -8000
            frames += struct.pack("<h", sample)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(frames))

    def set(self, on):

        if winsound is not None:
            if on != self.on:
                if on:
                    winsound.PlaySound(self.path, winsound.SND_FILENAME
                                       | winsound.SND_ASYNC | winsound.SND_LOOP)
                else:
                    winsound.PlaySound(None, 0)
        elif self.player is not None:
            finished = self.proc is None or self.proc.poll() is not None
            if on and finished:
                self.proc = subprocess.Popen([self.player, self.path],
                                             stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL)
            elif not on and not finished:
                self.proc.terminate()
        self.on = on

class SerialLink(threading.Thread):

    def __init__(self, rx_queue, port=None):
        super().__init__(daemon=True)
        self.q = rx_queue
        self.wanted = port                                   
        self.current = None                              
        self.ser = None

    @staticmethod
    def usb_ports():

        found = []
        for p in serial.tools.list_ports.comports():
            desc = (p.description or "").upper()
            looks_usb = (p.vid is not None or "USB" in desc
                         or any(h in p.device for h in USB_HINTS))
            if looks_usb:
                found.append(p)
        found.sort(key=lambda p: (p.vid not in KNOWN_VIDS, p.device))
        return found

    def set_port(self, port):
        self.wanted = port

    def run(self):
        while True:
            port = self.wanted
            if port is None:
                usb = self.usb_ports()
                port = usb[0].device if usb else None
            if port is not None:
                self.read_from(port)
            time.sleep(1)                                                     

    def read_from(self, port):
        try:
            with serial.Serial(port, BAUD, timeout=0.5) as ser:
                self.ser, self.current = ser, port
                while self.wanted in (None, port):
                    line = ser.readline().decode(errors="ignore").strip()
                    if line:
                        self.q.put(line)
        except (serial.SerialException, OSError):
            pass
        finally:
            self.ser = self.current = None

    def send(self, text):
        ser = self.ser
        if ser is None:
            return False
        try:
            ser.write(text.encode())
            return True
        except (serial.SerialException, OSError):
            return False

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Traffic supervision")
        self.resizable(False, False)

        initial = sys.argv[1] if len(sys.argv) > 1 else None

        self.s = dict(mode="D", state="G", cars="G", ped="R", barrier="O",
                      buzzer=0, ir1=0, ir2=0, left=0)
        self.prev = None
        self.connected = False
        self.last_rx = 0.0
        self.barrier_pos = 0.0                                           
        self.barrier_target = 0.0
        self.last_stable = "O"
        self.theme_mode = None
        self.themed = []                                                            
        self.plain = []                                                            
        self.pc_buzzer = PcBuzzer()

        self.canvas = tk.Canvas(self, width=CW, height=CH, highlightthickness=0)
        self.canvas.grid(row=0, column=0, padx=10, pady=10)
        self.build_panel(initial)

        self.q = queue.Queue()
        self.link = SerialLink(self.q, initial)
        self.link.start()
        self.refresh_ports()
        self.tick()

                                                                        
    def label(self, parent, text="", font=("Helvetica", 12), special=False):
        w = tk.Label(parent, text=text, font=font, anchor="w")
        self.themed.append(w)
        if not special:
            self.plain.append(w)
        return w

    def build_panel(self, initial):
        panel = tk.Frame(self)
        panel.grid(row=0, column=1, sticky="n", padx=(0, 10), pady=10)
        self.themed.append(panel)

        self.conn_lbl = self.label(panel, "NO DATA", ("Helvetica", 13, "bold"), special=True)
        self.conn_lbl.pack(anchor="w")

        prow = tk.Frame(panel)
        prow.pack(anchor="w", pady=(4, 0))
        self.themed.append(prow)
        self.label(prow, "Port:").pack(side="left")
        self.port_var = tk.StringVar(value=initial or "Auto")
        self.port_box = ttk.Combobox(prow, textvariable=self.port_var, width=22,
                                     state="readonly", values=["Auto"])
        self.port_box.pack(side="left", padx=6)
        self.port_box.bind("<<ComboboxSelected>>", self.on_port_selected)

        row = tk.Frame(panel)
        row.pack(anchor="w", pady=6)
        self.themed.append(row)
        self.label(row, "Mode:", ("Helvetica", 12, "bold")).pack(side="left")
        self.mode_lbl = self.label(row, "-", ("Helvetica", 12, "bold"))
        self.mode_lbl.pack(side="left", padx=6)
        ttk.Button(row, text="Day", width=6,
                   command=lambda: self.send_mode("D")).pack(side="left", padx=2)
        ttk.Button(row, text="Night", width=6,
                   command=lambda: self.send_mode("N")).pack(side="left", padx=2)

        self.state_lbl = self.label(panel, "-", ("Helvetica", 18, "bold"))
        self.state_lbl.pack(anchor="w", pady=(6, 0))
        self.timer_lbl = self.label(panel, "", ("Helvetica", 14))
        self.timer_lbl.pack(anchor="w")

        grid = tk.Frame(panel)
        grid.pack(anchor="w", pady=8)
        self.themed.append(grid)
        self.vals = {}
        for r, name in enumerate(["Cars", "Pedestrians", "Barrier", "Buzzer", "IR 1", "IR 2"]):
            self.label(grid, name + ":").grid(row=r, column=0, sticky="w", pady=1)
            v = self.label(grid, "-", ("Helvetica", 12, "bold"), special=True)
            v.grid(row=r, column=1, sticky="w", padx=10)
            self.vals[name] = v

        self.log_text = tk.Text(panel, width=38, height=13, font=("Menlo", 10),
                                state="disabled", wrap="word", relief="flat")
        self.log_text.pack(anchor="w")

    def apply_theme(self, mode):
        th = THEMES[mode]
        self.configure(bg=th["bg"])
        for w in self.themed:
            w.config(bg=th["bg"])
        for w in self.plain:
            w.config(fg=th["fg"])
        self.log_text.config(bg=th["bg"], fg=th["fg"])
        self.theme_mode = mode

    def log(self, msg):
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

                                                                                  
    def refresh_ports(self):
        values = ["Auto"] + [p.device for p in SerialLink.usb_ports()]
        current = self.port_var.get()
        if current not in values:                                                
            values.append(current)
        self.port_box["values"] = values
        self.after(2000, self.refresh_ports)

    def on_port_selected(self, _event=None):
        sel = self.port_var.get()
        self.link.set_port(None if sel == "Auto" else sel)
        self.log(f"Port: {sel}")

    def send_mode(self, m):
        name = "Day" if m == "D" else "Night"
        if self.link.send(f"M,{m}\n"):
            self.log(f"Command sent: {name} mode")
        else:
            self.log("Cannot send: board not connected")

                                                                       
    def handle_line(self, line):
        p = line.split(",")
        if len(p) != 10 or p[0] != "S":
            return                                               
        try:
            new = dict(mode=p[1], state=p[2], cars=p[3], ped=p[4], barrier=p[5],
                       buzzer=int(p[6]), ir1=int(p[7]), ir2=int(p[8]), left=int(p[9]))
        except ValueError:
            return
        self.last_rx = time.time()

        old, self.prev, self.s = self.prev, new, new
        self.detect_events(old, new)

        b = new["barrier"]
        if b in ("O", "C"):
            self.last_stable = b
            self.barrier_target = 0.0 if b == "O" else 1.0
        else:                                                                
            self.barrier_target = 1.0 if self.last_stable == "O" else 0.0

    def detect_events(self, old, new):

        if old is None:
            return
        if new["mode"] != old["mode"]:
            self.log("Mode changed to " + ("Day" if new["mode"] == "D" else "Night"))
        if new["ir1"] != old["ir1"]:
            self.log("IR 1 " + ("detects something" if new["ir1"] else "clear"))
        if new["ir2"] != old["ir2"]:
            self.log("IR 2 " + ("detects something" if new["ir2"] else "clear"))

        if new["state"] != old["state"]:
            st = new["state"]
            if st == "TW":
                self.log("Train detected: buzzer on, cars orange")
            elif st == "TC":
                self.log("Cars red, barriers closing")
            elif st == "TP":
                self.log("Barriers closed, train passing")
            elif st == "TO":
                self.log("Train gone: barriers opening")
            elif st == "G" and old["state"] == "TO":
                self.log("Normal cycle resumed")
            elif st == "O1" and new["mode"] == "N":
                self.log("Pedestrian request (Night mode)")
            elif st == "R":
                self.log("Pedestrians may cross")

                                                                            
    def tick(self):
        while True:
            try:
                line = self.q.get_nowait()
            except queue.Empty:
                break
            self.handle_line(line)

        alive = (time.time() - self.last_rx) < NO_DATA_TIMEOUT
        if alive != self.connected:
            self.connected = alive
            self.log("Connected to the board" if alive else "Connection lost")

                                                                               
        self.pc_buzzer.set(self.connected and bool(self.s["buzzer"]))

        if self.s["mode"] != self.theme_mode:
            self.apply_theme(self.s["mode"])

        step = 0.025                                                                 
        diff = self.barrier_target - self.barrier_pos
        self.barrier_pos += max(-step, min(step, diff))

        self.draw_scene()
        self.update_panel()
        self.after(FRAME_MS, self.tick)

    def update_panel(self):
        s, th = self.s, THEMES[self.s["mode"]]
        port = (self.link.current or "").replace("/dev/", "")
        if self.connected:
            self.conn_lbl.config(text=f"CONNECTED  {port}", fg=LIT["G"])
        else:
            self.conn_lbl.config(text="NO DATA", fg=LIT["R"])
        self.mode_lbl.config(text="DAY" if s["mode"] == "D" else "NIGHT")
        self.state_lbl.config(text=STATE_NAMES.get(s["state"], s["state"]))
        self.timer_lbl.config(text=f"{s['left']} s left" if s["left"] else "")

        blink = int(time.time() * 4) % 2 == 0
        v = self.vals
        v["Cars"].config(text=LIGHT_NAMES.get(s["cars"], "?"), fg=LIT.get(s["cars"], th["fg"]))
        v["Pedestrians"].config(text=LIGHT_NAMES.get(s["ped"], "?"), fg=LIT.get(s["ped"], th["fg"]))
        v["Barrier"].config(text=BARRIER_NAMES.get(s["barrier"], "?"), fg=th["fg"])
        v["Buzzer"].config(text="ON" if s["buzzer"] else "off",
                           fg=LIT["R"] if (s["buzzer"] and blink) else th["fg"])
        v["IR 1"].config(text="DETECTED" if s["ir1"] else "clear",
                         fg=LIT["R"] if s["ir1"] else th["fg"])
        v["IR 2"].config(text="DETECTED" if s["ir2"] else "clear",
                         fg=LIT["R"] if s["ir2"] else th["fg"])

                                                                          
    def draw_scene(self):
        c, s = self.canvas, self.s
        th = THEMES[s["mode"]]
        c.delete("all")
        c.configure(bg=th["grass"])

                                  
        c.create_rectangle(ROAD_L, 0, ROAD_R, CH, fill=th["road"], outline="")
        c.create_line(LANE_MID, 0, LANE_MID, 236, fill="white", dash=(14, 10), width=2)
        c.create_line(LANE_MID, 284, LANE_MID, CH, fill="white", dash=(14, 10), width=2)

                                                                                  
        for x in (185, 410):
            c.create_rectangle(x, 0, x + 25, 236, fill=th["walk"], outline="")
            c.create_rectangle(x, 284, x + 25, CH, fill=th["walk"], outline="")
            
                                                                      
                                                          
                                       
                                                                            

                                                                                    
        c.create_rectangle(0, 236, ROAD_L, 284, fill=th["ballast"], outline="")
        c.create_rectangle(ROAD_R, 236, CW, 284, fill=th["ballast"], outline="")
        for x in range(6, CW, 16):
            if x < ROAD_L or x > ROAD_R:
                c.create_line(x, 240, x, 280, fill=th["sleeper"], width=3)
        c.create_line(0, TRACK_Y - 12, CW, TRACK_Y - 12, fill=th["track"], width=3)
        c.create_line(0, TRACK_Y + 12, CW, TRACK_Y + 12, fill=th["track"], width=3)

                                                                     
        self.draw_light(448, 60, "ROG", s["cars"])                       
        self.draw_light(148, 400, "ROG", s["cars"])                        

                                                                 
                                      
        for x, y in ((186, 176), (411, 176), (186, 296), (411, 296)):
            self.draw_light(x, y, "RG", s["ped"])

                                              
        for x, y, key, name in ((90, 222, "ir1", "IR 1"), (530, 298, "ir2", "IR 2")):
            c.create_oval(x - 9, y - 9, x + 9, y + 9,
                          fill=LIT["R"] if s[key] else "#8e8e93", outline="")
            dy = -18 if y < TRACK_Y else 18
            c.create_text(x, y + dy, text=name, fill=th["fg"], font=("Helvetica", 10, "bold"))

                                                                              
        tx = None
        if s["ir1"]:
            tx = 90
        elif s["ir2"]:
            tx = 530
        elif s["state"] in ("TC", "TP"):
            tx = LANE_MID                                                         
        if tx is not None:
            c.create_rectangle(tx - 50, TRACK_Y - 16, tx + 50, TRACK_Y + 16,
                               fill="#5856d6", outline="white", width=2)
            c.create_text(tx, TRACK_Y, text="TRAIN", fill="white",
                          font=("Helvetica", 10, "bold"))

                                                                             
        self.draw_barrier(ROAD_R, 205, 270, -90, self.barrier_pos)
        self.draw_barrier(ROAD_L, 315, 90, -90, self.barrier_pos)

    def draw_light(self, x, y, codes, active):
        c = self.canvas
        th = THEMES[self.s["mode"]]
        c.create_rectangle(x, y, x + 24, y + 20 * len(codes) + 4,
                           fill=th["box"], outline="#666666")
        for i, code in enumerate(codes):
            cy = y + 12 + 20 * i
            c.create_oval(x + 4, cy - 8, x + 20, cy + 8,
                          fill=LIT[code] if active == code else DIM, outline="")

    def draw_barrier(self, px, py, open_angle, sweep, pos):

        c = self.canvas
        a = math.radians(open_angle + sweep * pos)
        ex, ey = px + 92 * math.cos(a), py + 92 * math.sin(a)
        c.create_line(px, py, ex, ey, width=8, fill="#e53935", capstyle="round")
        c.create_line(px, py, ex, ey, width=3, fill="white", dash=(6, 6))
        c.create_oval(px - 6, py - 6, px + 6, py + 6, fill="#333333", outline="")

if __name__ == "__main__":
    App().mainloop()
