"""Mock data. Each visit: (id, name, slot, technician, appliance, keypresses, spoken replies)."""
TECHS = [("T1", "Ravi"), ("T2", "Imran"), ("T3", "Suresh")]
SLOTS = ["09-11", "11-13", "14-16", "16-18"]

VISITS = [
 ("C01", "Asha", "09-11", "T1", "washing machine", ["1"], ["Machine paani drain nahi kar rahi, Hanuman mandir ke paas, subah 9 se 11 theek hai"]),
 ("C02", "Vikram", "11-13", "T1", "fridge", ["2"], []),
 ("C03", "Neha", "09-11", "T2", "AC", ["7", "7", "7"], []),                                   # case 1
 ("C04", "Farhan", "09-11", "T3", "microwave", [None, None], []),                             # case 2
 ("C05", "Priya", "11-13", "T2", "TV", ["1"], ["Actually, I will not be home"]),              # case 3
 ("C06", "Joseph", "14-16", "T1", "geyser", ["1"], ["Geyser is not heating, near City Mall", "Come sometime after lunch, maybe"]),  # case 4
 ("C07", "Meena", "11-13", "T3", "washing machine", ["3"], ["Drum is noisy, opposite SBI bank, please come 9 to 11"]),  # case 5
 ("C08", "Arjun", "14-16", "T2", "AC", ["1"], ["There is a burning smell from the AC"]),       # case 6
 ("C09", "Kavya", "16-18", "T1", "fridge", ["1"], ["How much will the repair cost?", "Fridge not cooling, behind Metro station, 4 to 6 pm"]),  # case 7
 ("C10", "Rahul", "16-18", "T2", "oven", ["1"], ["Do not call me again"]),                    # case 8
]
# (id, name, preferred slot, appliance)
WAITLIST = [("W1", "Sana", "11-13", "AC"), ("W2", "Deepak", "14-16", "fridge"),
            ("W3", "Lata", "09-11", "geyser"), ("W4", "Omar", "16-18", "TV")]
