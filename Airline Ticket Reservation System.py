import heapq
import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import datetime


# FILES

RESERVATION_FILE = "reservations.json"
TRANSACTION_FILE = "transactions.txt"



# QUEUE CLASS

class PassengerQueue:
    def __init__(self):
        self.heap = []
        self.name_set = set()

    def add(self, name, seat):
        if name in self.name_set:
            return False
        next_priority = len(self.heap) + 1
        heapq.heappush(self.heap, (next_priority, name, seat))
        self.name_set.add(name)
        return True

    def remove(self, name):
        if name not in self.name_set:
            return False
        for i, (_, n, _) in enumerate(self.heap):
            if n == name:
                del self.heap[i]
                heapq.heapify(self.heap)
                self.name_set.remove(name)
                self.reassign_priorities()
                return True
        return False

    def exists(self, name):
        return name in self.name_set

    def pop_next(self):
        if not self.heap:
            return None
        item = heapq.heappop(self.heap)
        self.name_set.remove(item[1])
        self.reassign_priorities()
        return item

    def reassign_priorities(self):
        self.heap.sort()
        self.heap = [(i + 1, name, seat) for i, (_, name, seat) in enumerate(self.heap)]
        heapq.heapify(self.heap)



# AIRLINE SYSTEM CLASS

class AirlineSystem:
    def __init__(self, total_seats):
        self.total_seats = total_seats
        self.booked = PassengerQueue()
        self.waitlist = PassengerQueue()
        self.reserved_seats = {}
        self.log = []
        self.load_data()

    # FILE HANDLING
    def save_data(self):
        """Asynchronous data saving (faster, non-blocking)."""
        def _save():
            data = {
                "booked": self.booked.heap,
                "waitlist": self.waitlist.heap,
                "reserved_seats": self.reserved_seats
            }
            with open(RESERVATION_FILE, "w") as f:
                json.dump(data, f)
        threading.Thread(target=_save, daemon=True).start()

    def load_data(self):
        try:
            with open(RESERVATION_FILE, "r") as f:
                data = json.load(f)
                self.booked.heap = data.get("booked", [])
                self.waitlist.heap = data.get("waitlist", [])
                self.reserved_seats = data.get("reserved_seats", {})
                self.booked.name_set = {n for _, n, _ in self.booked.heap}
                self.waitlist.name_set = {n for _, n, _ in self.waitlist.heap}
        except FileNotFoundError:
            pass
        try:
            with open(TRANSACTION_FILE, "r") as f:
                self.log = f.read().splitlines()
        except FileNotFoundError:
            self.log = []

    #  LOG
    def record(self, action, details):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{ts}] {action}: {details}"
        self.log.append(entry)
        threading.Thread(target=self._write_log, args=(entry,), daemon=True).start()

    def _write_log(self, entry):
        with open(TRANSACTION_FILE, "a") as f:
            f.write(entry + "\n")

    #  RESERVATION
    def reserve(self, name, seat_num):
        if not name:
            return "❌ Please enter passenger name."

        if self.booked.exists(name) or self.waitlist.exists(name):
            return f"⚠️ Passenger '{name}' already exists. Cannot book twice."

        # Seat taken -> waitlist
        if seat_num in self.reserved_seats:
            self.waitlist.add(name, seat_num)
            msg = f"🕓 Seat {seat_num} already taken. {name} added to waitlist."
            self.record("WAITLIST", msg)
            self.save_data()
            return msg

        # Book seat if available
        if len(self.booked.heap) < self.total_seats:
            self.booked.add(name, seat_num)
            self.reserved_seats[seat_num] = name
            msg = f"✅ {name} booked Seat {seat_num} successfully."
            self.record("BOOKED", msg)
        else:
            self.waitlist.add(name, seat_num)
            msg = f"🕓 Flight full. {name} added to waitlist for Seat {seat_num}."
            self.record("WAITLIST", msg)

        self.save_data()
        return msg

    # CANCEL
    def cancel(self, name):
        seat_to_remove = None
        for seat, passenger in self.reserved_seats.items():
            if passenger == name:
                seat_to_remove = seat
                break

        if self.booked.remove(name):
            if seat_to_remove:
                del self.reserved_seats[seat_to_remove]
            msg = f"❌ {name}'s booking canceled."

            # Promote from waitlist
            if len(self.waitlist.heap) > 0:
                next_priority, next_name, next_seat = self.waitlist.pop_next()
                if next_seat not in self.reserved_seats:
                    self.booked.add(next_name, next_seat)
                    self.reserved_seats[next_seat] = next_name
                    msg += f" ✈ {next_name} promoted to Seat {next_seat}."
                    self.record("PROMOTED", msg)
            self.save_data()
            return msg

        if self.waitlist.remove(name):
            self.save_data()
            return f"❌ {name} removed from waitlist."

        return f"⚠️ Passenger '{name}' not found."

    #  REBOOK
    def rebook(self, old, new, new_seat):
        if not old or not new:
            return "❌ Invalid names."

        seat_to_remove = None
        for seat, passenger in list(self.reserved_seats.items()):
            if passenger == old:
                seat_to_remove = seat
                break
        if not seat_to_remove:
            return f"⚠️ Passenger '{old}' not found."

        if new_seat in self.reserved_seats:
            self.booked.remove(old)
            del self.reserved_seats[seat_to_remove]
            self.waitlist.add(new, new_seat)
            msg = f"🕓 Seat {new_seat} already taken. {new} moved to waitlist."
            self.record("REBOOK-WAITLIST", msg)
        else:
            self.booked.remove(old)
            del self.reserved_seats[seat_to_remove]
            self.booked.add(new, new_seat)
            self.reserved_seats[new_seat] = new
            msg = f"🔁 Rebooked: {old} ➜ {new} (Seat {new_seat})"
            self.record("REBOOK", msg)

        self.save_data()
        return msg

    def show_log(self):
        return "\n".join(reversed(self.log)) if self.log else "No transactions yet."



# GUI APP

class AirlineApp:
    def __init__(self, root):
        self.root = root
        self.root.title("✈ Cebu Pacific Airline Reservation System")
        self.root.geometry("980x780")
        self.root.config(bg="#e6f7ff")
        self.system = None
        self.seat_buttons = []
        self.setup_styles()
        self.ask_seats()

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview.Heading", font=("Arial", 11, "bold"), background="#004c99", foreground="white")
        style.configure("Treeview", background="#f0f8ff", foreground="#002b5c", rowheight=26, fieldbackground="#f0f8ff")
        style.map("Treeview", background=[("selected", "#99ccff")])

    #  ASK SEATS
    def ask_seats(self):
        self.root.withdraw()
        win = tk.Toplevel(self.root)
        win.title("✈ Cebu Pacific Setup")
        win.geometry("400x300")
        win.config(bg="#cce6ff")

        tk.Label(win, text="Enter total number of seats:", bg="#cce6ff", fg="#002b5c",
                 font=("Arial", 12, "bold")).pack(pady=15)
        entry = tk.Entry(win, font=("Arial", 12), justify="center")
        entry.pack(pady=5)

        def set_seats():
            try:
                seats = int(entry.get())
                if seats <= 0:
                    raise ValueError
                self.system = AirlineSystem(seats)
                win.destroy()
                self.root.deiconify()
                self.main_window()
            except ValueError:
                messagebox.showerror("Error", "Please enter a valid number of seats.")

        tk.Button(win, text="Confirm", command=set_seats, bg="#004c99", fg="white",
                  font=("Arial", 11, "bold"), width=12).pack(pady=20)

    #  MAIN WINDOW
    def main_window(self):
        header = tk.Frame(self.root, bg="#004c99", height=70)
        header.pack(fill="x")
        tk.Label(header, text="✈ CEBU PACIFIC AIRLINE RESERVATION SYSTEM ",
                 font=("Arial", 20, "bold"), bg="#004c99", fg="white").pack(pady=15)

        form = tk.Frame(self.root, bg="#f0f8ff", bd=2, relief="ridge")
        form.pack(pady=10, padx=20, fill="x")

        tk.Label(form, text="Passenger Name:", bg="#f0f8ff", fg="#002b5c",
                 font=("Arial", 11, "bold")).grid(row=0, column=0, padx=20, pady=5)
        self.name_entry = tk.Entry(form, width=40, font=("Arial", 11))
        self.name_entry.grid(row=0, column=1, padx=10)

        seat_frame = tk.Frame(self.root, bg="#e6f7ff")
        seat_frame.pack(pady=10)
        self.create_seats(seat_frame)

        btn_frame = tk.Frame(self.root, bg="#e6f7ff")
        btn_frame.pack(pady=5)
        style = {"bg": "#004c99", "fg": "white", "font": ("Arial", 10, "bold"), "width": 12, "bd": 0}
        tk.Button(btn_frame, text="Cancel", command=self.cancel, **style).grid(row=0, column=0, padx=8)
        tk.Button(btn_frame, text="Rebook", command=self.rebook, **style).grid(row=0, column=1, padx=8)
        tk.Button(btn_frame, text="Show Log", command=self.show_log, **style).grid(row=0, column=2, padx=8)

        self.output = tk.Text(self.root, height=5, width=90, wrap="word", font=("Consolas", 11),
                              bg="#f8fcff", fg="#002b5c", relief="ridge", bd=2)
        self.output.pack(pady=10)

        tk.Label(self.root, text="Seat Status Board", bg="#e6f7ff",
                 fg="#002b5c", font=("Arial", 12, "bold")).pack()
        self.table = ttk.Treeview(self.root, columns=("Seat No", "Status", "Passenger", "Priority"),
                                  show="headings", height=12)
        for col in ("Seat No", "Status", "Passenger", "Priority"):
            self.table.heading(col, text=col)
            self.table.column(col, anchor="center", width=150)
        self.table.pack(pady=10, padx=20, fill="x")

        self.update_table()

    #  CREATE SEATS
    def create_seats(self, parent):
        for i in range(self.system.total_seats):
            b = tk.Button(parent, text=f"Seat {i+1}", width=10, height=2, bg="#99ccff",
                          font=("Arial", 10, "bold"),
                          command=lambda n=i+1: self.select_seat(n))
            b.grid(row=i // 6, column=i % 6, padx=5, pady=5)
            self.seat_buttons.append(b)

    def select_seat(self, seat_num):
        name = self.name_entry.get().strip()
        if not name:
            messagebox.showwarning("Missing Name", "Please enter passenger name first.")
            return

        msg = self.system.reserve(name, seat_num)
        self.display(msg)
        self.update_table()
        if "✅" in msg:
            self.seat_buttons[seat_num - 1].config(bg="#6fdc6f")
        elif "waitlist" in msg.lower():
            self.seat_buttons[seat_num - 1].config(bg="#d9d9d9")

    # BUTTON ACTIONS
    def cancel(self):
        name = self.name_entry.get().strip()
        msg = self.system.cancel(name)
        self.display(msg)
        self.update_table()

    def rebook(self):
        old = self.name_entry.get().strip()
        new = simpledialog.askstring("Rebook", f"Replace {old} with:")
        if not new:
            return
        try:
            new_seat = int(simpledialog.askstring("Rebook", f"Enter new seat number for {new}:"))
        except:
            messagebox.showerror("Invalid", "Please enter a valid seat number.")
            return

        msg = self.system.rebook(old, new, new_seat)
        self.display(msg)
        self.update_table()

    def show_log(self):
        self.display(self.system.show_log())

    #  UI UPDATES
    def display(self, msg):
        self.output.delete(1.0, tk.END)
        self.output.insert(tk.END, msg)

    def update_table(self):
        self.table.delete(*self.table.get_children())
        for pr, name, seat in sorted(self.system.booked.heap):
            self.table.insert("", "end", values=(seat, "Booked", name, pr))
        for pr, name, seat in sorted(self.system.waitlist.heap):
            self.table.insert("", "end", values=(seat, "Waitlist", name, pr))


if __name__ == "__main__":
    root = tk.Tk()
    app = AirlineApp(root)
    root.mainloop()
