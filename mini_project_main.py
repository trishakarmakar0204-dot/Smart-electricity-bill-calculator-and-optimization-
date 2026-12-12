import math
import calendar

SLOTS = 96
SANCTIONED_LOAD = 1200

# APPLIANCES AND POWER RATINGS
APPLIANCES = {
    "LED Bulb": 10, "LED Tube Light": 30,
    "Ceiling Fan": 50, "AC": 1200,
    "Geyser": 2000, "Washing Machine": 550,
    "Table Fan": 30, "Computer": 100,
    "Laptop": 65, "Mobile Charger": 10,
    "Television": 80, "Refrigerator": 200,
    "Water Pump": 750, "Kitchen Chimney": 150,
    "Induction Cooktop": 2000, "Mixer Grinder": 500,
    "Electric Heater": 1500
}


# INPUT VALIDATION
def read_number(message, minimum, maximum):
    while True:
        try:
            value = float(input(message))
            if math.isfinite(value) and minimum <= value <= maximum:
                return value
            print(f"Enter a value between {minimum} and {maximum}.")
        except ValueError:
            print("Invalid input. Try again.")


# CUSTOM BILLING MONTH
def get_billing_month():
    while True:
        try:
            month = int(input("Enter month (1-12): "))
            year = int(input("Enter year: "))

            if 1 <= month <= 12 and 1 <= year <= 9999:
                return (calendar.month_name[month], year,
                        calendar.monthrange(year, month)[1])

            print("Invalid month or year.")
        except ValueError:
            print("Enter valid numbers.")


# TIME FUNCTIONS
def read_time(message):
    while True:
        try:
            h, m = map(int, input(message).split(":"))
            if 0 <= h <= 23 and m in (0, 15, 30, 45):
                return h * 4 + m // 15
            print("Use HH:MM in 15-minute intervals.")
        except ValueError:
            print("Example: 08:30")


def time_text(slot):
    slot %= SLOTS
    return f"{slot // 4:02d}:{(slot % 4) * 15:02d}"


# OPERATING TIME
def get_operating_time():
    print("\n1. Hours per day")
    print("2. Minutes per day")

    choice = int(read_number("Choose unit: ", 1, 2))

    if choice == 1:
        hours = read_number("Enter hours per day: ", 0, 24)
    else:
        minutes = read_number("Enter minutes per day: ", 0, 1440)
        hours = minutes / 60

    print(f"Operating time: {hours:.2f} hours/day")
    return hours


# ENERGY AND BILL CALCULATIONS
def calculate_energy(appliances, days):
    daily = sum(a[2] * a[3] / 1000 for a in appliances)
    return daily, daily * days


def calculate_bill(units):
    # Illustrative electricity slab rates
    slabs = [(102, 5.00), (78, 5.70),
             (120, 6.34), (float("inf"), 7.12)]

    bill = 0
    for limit, rate in slabs:
        used = min(units, limit)
        bill += used * rate
        units -= used
        if units <= 0:
            break

    return bill + 36


# LOAD CALCULATIONS
def duration_slots(appliance):
    return math.ceil(appliance[3] * 4)


def change_load(load, appliance, start, direction=1):
    for j in range(duration_slots(appliance)):
        load[(start + j) % SLOTS] += direction * appliance[2]


def calculate_score(load):
    peak = max(load)
    return (max(0, peak - SANCTIONED_LOAD),
            peak, sum(x * x for x in load))


# OPTIMIZATION ALGORITHM WITH SHIFTING LIMIT
def optimize_schedule(appliances, shift_slots, passes=3):
    load = [0.0] * SLOTS
    schedule = {}

    # Essential appliances remain fixed
    for i, a in enumerate(appliances):
        if a[1] == "3":
            schedule[i] = a[4]
            change_load(load, a, a[4])

    # Flexible appliances
    flexible = [(i, a) for i, a in enumerate(appliances)
                if a[1] in ("1", "2")]

    flexible.sort(key=lambda x: x[1][2] * x[1][3],
                  reverse=True)

    # Allowed starting times for each appliance
    candidates = {
        i: sorted({(a[4] + offset) % SLOTS
                   for offset in range(-shift_slots, shift_slots + 1)})
        for i, a in flexible
    }

    # Initial scheduling
    for i, a in flexible:
        best_start, best_score = a[4], None

        for start in candidates[i]:
            trial = load.copy()
            change_load(trial, a, start)
            score = calculate_score(trial)

            if best_score is None or score < best_score:
                best_start, best_score = start, score

        schedule[i] = best_start
        change_load(load, a, best_start)

    # Refinement passes
    for _ in range(passes):
        changed = False

        for i, a in flexible:
            old_start = schedule[i]
            change_load(load, a, old_start, -1)
            best_start, best_score = old_start, None

            for start in candidates[i]:
                trial = load.copy()
                change_load(trial, a, start)
                score = calculate_score(trial)

                if best_score is None or score < best_score:
                    best_start, best_score = start, score

            schedule[i] = best_start
            change_load(load, a, best_start)

            if old_start != best_start:
                changed = True

        if not changed:
            break

    return load, schedule


# LOAD PROFILE DISPLAY
def display_load(load):
    print("\nTIME          LOAD (W)")
    print("-" * 28)

    for slot in range(0, SLOTS, 4):
        print(f"{time_text(slot):<14}{load[slot]:.2f} W")


# OPTIMIZED TIMETABLE
def display_optimized_timetable(appliances, schedule, shift_slots):
    print("\n" + "=" * 105)
    print("                  OPTIMIZED APPLIANCE TIMETABLE")
    print("=" * 105)

    print(f"{'ORIGINAL':<11}{'NEW START':<12}{'APPLIANCE':<21}"
          f"{'END':<9}{'HOURS':<9}{'POWER':<9}{'STATUS'}")
    print("-" * 105)

    for i, a in sorted(enumerate(appliances),
                       key=lambda x: schedule[x[0]]):

        original = a[4]
        start = schedule[i]
        end = start + duration_slots(a)

        status = "Unchanged" if start == original else "Rescheduled"

        print(f"{time_text(original):<11}{time_text(start):<12}"
              f"{a[0]:<21}{time_text(end):<9}"
              f"{a[3]:<9.2f}{a[2]:<9}{status}")

    print("-" * 105)
    print(f"Maximum shifting limit: +/- {shift_slots / 4:.2f} hours")
    print("=" * 105)


# MAIN PROGRAM
def main():
    appliances = []
    names = list(APPLIANCES)

    print("\n" + "=" * 48)
    print(" SMART HOUSEHOLD ELECTRICITY OPTIMIZATION")
    print("=" * 48)

    # CUSTOM BILLING MONTH
    month, year, days = get_billing_month()

    print(f"\nBilling Month : {month}")
    print(f"Billing Year  : {year}")
    print(f"Days in Month : {days}")

    # RESCHEDULING LIMIT
    print("\n========== RESCHEDULING LIMIT ==========")
    print("Enter maximum shifting time in hours.")
    print("Example: 2 means +/- 2 hours from original time.")

    shift_hours = read_number(
        "Maximum shifting time (0-12 hours): ", 0, 12
    )
    shift_slots = math.ceil(shift_hours * 4)

    print(f"Allowed shifting: +/- {shift_slots / 4:.2f} hours")

    # APPLIANCE SELECTION
    count = int(read_number(
        "\nHow many appliances do you want to add? ",
        1, len(names)))

    for i in range(count):
        print(f"\n========== SELECT APPLIANCE {i + 1} ==========")

        for j, name in enumerate(names, 1):
            print(f"{j:2}. {name:<22} - {APPLIANCES[name]} W")

        choice = int(read_number(
            "\nEnter appliance number: ", 1, len(names)))

        name = names[choice - 1]
        power = APPLIANCES[name]

        print(f"\nSelected: {name}")
        print(f"Power: {power} W")

        print("\nAppliance type:")
        print("1. Adjustable-duration")
        print("2. Cycle-based")
        print("3. Essential / Fixed")

        kind = str(int(read_number("Enter type: ", 1, 3)))
        hours = get_operating_time()
        original_start = read_time(
            "\nOriginal starting time (HH:MM): "
        )

        appliances.append(
            (name, kind, power, hours, original_start)
        )

    # ENERGY AND BILL
    daily_units, monthly_units = calculate_energy(appliances, days)
    bill = calculate_bill(monthly_units)

    # ORIGINAL LOAD
    original_load = [0.0] * SLOTS

    for a in appliances:
        change_load(original_load, a, a[4])

    original_peak = max(original_load)

    # OPTIMIZED LOAD
    optimized_load, schedule = optimize_schedule(
        appliances, shift_slots
    )
    optimized_peak = max(optimized_load)

    # FINAL REPORT
    print("\n" + "=" * 48)
    print("             ELECTRICITY REPORT")
    print("=" * 48)

    print(f"Billing Month              : {month} {year}")
    print(f"Days in Month              : {days}")
    print(f"Daily Energy Consumption  : {daily_units:.2f} kWh")
    print(f"Monthly Energy Consumption: {monthly_units:.2f} kWh")
    print(f"Estimated Monthly Bill     : Rs. {bill:.2f}")
    print(f"Rescheduling Limit         : +/- {shift_slots / 4:.2f} hours")

    print("\n========== PEAK LOAD REPORT ==========")
    print(f"Original Peak Load : {original_peak:.2f} W")
    print(f"Optimized Peak Load: {optimized_peak:.2f} W")
    print(f"Peak Load Reduction: {original_peak - optimized_peak:.2f} W")

    if optimized_peak <= SANCTIONED_LOAD:
        print("Status: Within sanctioned load.")
    else:
        print("Warning: Optimized peak exceeds sanctioned load.")

    # LOAD PROFILES
    print("\n========== ORIGINAL LOAD PROFILE ==========")
    display_load(original_load)

    print("\n========== OPTIMIZED LOAD PROFILE ==========")
    display_load(optimized_load)

    # OPTIMIZED TIMETABLE
    display_optimized_timetable(
        appliances, schedule, shift_slots
    )

    print("\nOptimization completed successfully.")


if __name__ == "__main__":
    main()
